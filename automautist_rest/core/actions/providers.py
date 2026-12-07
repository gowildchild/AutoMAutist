#################### ########### ######## ####### ####### ###### ## * ..
####### AutoMAutist - Digital Autism Assistant, Coach and Caretaker       d..
######       .                                                        *  d8..
##### e            d8 *            e    e  .   e        +   8   ,e  d8   d8 *
#### d8b   88__88_d88__ e88~-_    d8b  d8b    d8b__ 88 ____d8____"_d88 __d8__
### /Y88b  88  88 888  d888   i  d888bdY88b  /Y8b   88  88 88   88 C8    88 .
## /  Y88b 88  88 888  8888   | / Y88Y Y888b/  Y8b  88  88 88   88 Y8b   88 *
# /____Y88b88  88 888  Y888   '/   YY   Y8b/____Y8b 88  88 88   88  88D  88 .
#/      Y88"8_-88 "88_/ "88_-~/      *   Y/8b    \Yb"8_-88 "8_/ 8\_8P   "8_/
#        \        +          /           /.......
#
#        +                       https://github.com/gowildchild/AutoMAutist
#               Copyright (c)2009-2026 by Gunther Voet, All Rights Reserved
############################################################## #  #   #  *  .
# Released under strict Non-Commercial Open-Source License Terms.
import json
import requests
from django.utils import timezone
from datetime import timedelta
from core.actions.models import ActionProvider

_DRIVERS = {}


def register_driver(name: str):
    def wrapper(fn):
        _DRIVERS[name] = fn
        return fn
    return wrapper


def refresh_oauth2_if_needed(provider: ActionProvider) -> None:
    if provider.auth_type != ActionProvider.AUTH_OAUTH2 or not provider.token_url:
        return
    if provider.token_expires_at and provider.token_expires_at > timezone.now() + timedelta(seconds=60):
        return
    resp = requests.post(
        provider.token_url,
        data={
            "grant_type": "refresh_token",
            "refresh_token": provider.refresh_token,
            "client_id": provider.api_key,
            "client_secret": provider.user_key,
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    provider.access_token = data["access_token"]
    if "refresh_token" in data:
        provider.refresh_token = data["refresh_token"]
    expires_in = int(data.get("expires_in", 3600))
    provider.token_expires_at = timezone.now() + timedelta(seconds=expires_in)
    provider.save(update_fields=["access_token", "refresh_token", "token_expires_at", "updated_at"])


def _render_obj(obj, context: dict):
    if isinstance(obj, str):
        try:
            return obj.format(**context)
        except KeyError:
            return obj
    if isinstance(obj, list):
        return [_render_obj(v, context) for v in obj]
    if isinstance(obj, dict):
        return {k: _render_obj(v, context) for k, v in obj.items()}
    return obj


def _build_auth_headers(provider: ActionProvider) -> dict:
    headers = dict(provider.extra_config.get("headers", {}))
    if provider.auth_type == ActionProvider.AUTH_BEARER:
        headers["Authorization"] = f"Bearer {provider.access_token or provider.api_key}"
    elif provider.auth_type == ActionProvider.AUTH_OAUTH2:
        refresh_oauth2_if_needed(provider)
        headers["Authorization"] = f"Bearer {provider.access_token}"
    elif provider.auth_type == ActionProvider.AUTH_API_KEY:
        header_name = provider.extra_config.get("api_key_header", "X-API-Key")
        headers[header_name] = provider.api_key
    return headers


@register_driver("http_form_push")
def driver_http_form_push(provider: ActionProvider, template: dict, context: dict) -> dict:
    """Handles Pushover-style form-encoded APIs without hardcoding Pushover."""
    payload = _render_obj(template, context)
    fmap = provider.extra_config.get("field_map", {"api_key": "token", "user_key": "user"})
    if provider.api_key and "api_key" in fmap:
        payload.setdefault(fmap["api_key"], provider.api_key)
    if provider.user_key and "user_key" in fmap:
        payload.setdefault(fmap["user_key"], provider.user_key)
    for k, v in provider.extra_config.get("defaults", {}).items():
        payload.setdefault(k, v)

    resp = requests.post(provider.base_url, data=payload, headers=_build_auth_headers(provider), timeout=10)
    return {"success": resp.ok, "status_code": resp.status_code, "body": resp.text[:500]}


@register_driver("http_json_push")
def driver_http_json_push(provider: ActionProvider, template: dict, context: dict) -> dict:
    """Handles generic JSON webhooks, ntfy, Gotify, Telegram, Slack, etc."""
    payload = _render_obj(template, context)
    for k, v in provider.extra_config.get("defaults", {}).items():
        payload.setdefault(k, v)
    resp = requests.post(provider.base_url, json=payload, headers=_build_auth_headers(provider), timeout=10)
    return {"success": resp.ok, "status_code": resp.status_code, "body": resp.text[:500]}


@register_driver("hass_service")
def driver_hass_service(provider: ActionProvider, template: dict, context: dict) -> dict:
    """Calls Home Assistant REST /api/services/<domain>/<service>."""
    rendered = _render_obj(template, context)
    domain = rendered["domain"]
    service = rendered["service"]
    service_data = rendered.get("service_data", {})
    url = f"{provider.base_url.rstrip('/')}/api/services/{domain}/{service}"
    headers = _build_auth_headers(provider)
    headers.setdefault("Content-Type", "application/json")
    resp = requests.post(url, json=service_data, headers=headers, timeout=10)
    return {"success": resp.ok, "status_code": resp.status_code, "service": f"{domain}.{service}"}


@register_driver("mqtt_publish")
def driver_mqtt_publish(provider: ActionProvider, template: dict, context: dict) -> dict:
    """Publishes directly to MQTT / Zigbee2MQTT for standalone execution."""
    import paho.mqtt.publish as publish

    rendered = _render_obj(template, context)
    topic = rendered["topic"]
    raw_payload = rendered.get("payload", "")
    payload_str = json.dumps(raw_payload) if isinstance(raw_payload, (dict, list)) else str(raw_payload)
    auth = {"username": provider.api_key, "password": provider.user_key} if provider.api_key else None

    publish.single(
        topic=topic,
        payload=payload_str,
        qos=int(rendered.get("qos", 0)),
        retain=bool(rendered.get("retain", False)),
        hostname=provider.host,
        port=provider.port or 1883,
        auth=auth,
    )
    return {"success": True, "topic": topic}


def execute_action_list(specs: list[dict], context: dict) -> list[dict]:
    results = []
    for spec in specs:
        slug = spec.get("provider")
        provider = ActionProvider.objects.filter(slug=slug, is_enabled=True).first()
        if not provider:
            results.append({"provider": slug, "success": False, "error": "Provider missing or disabled"})
            continue
        driver_fn = _DRIVERS.get(provider.driver)
        if not driver_fn:
            results.append({"provider": slug, "success": False, "error": f"Unknown driver {provider.driver}"})
            continue
        try:
            res = driver_fn(provider, spec.get("template", {}), context)
            results.append({"provider": slug, **res})
        except Exception as exc:
            results.append({"provider": slug, "success": False, "error": str(exc)})
    return results
