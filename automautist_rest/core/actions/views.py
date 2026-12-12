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
# actions/views.py
import json
import secrets
from datetime import timedelta
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from core.actions.auth import authorize_endpoint, is_trusted_browser_or_ingress
from core.actions.models import ActionProvider, ActionExecutionLog, EndpointAccessPolicy
from core.actions.providers import execute_action_list, refresh_oauth2_if_needed

SECRET_FIELDS = ("api_key", "user_key", "access_token", "refresh_token")
MASK = "••••••••"


def _serialize_provider(p: ActionProvider) -> dict:
    return {
        "slug": p.slug,
        "friendly_name": p.friendly_name,
        "description": p.description,
        "driver": p.driver,
        "endpoint_uuid": str(p.endpoint_uuid),
        "is_enabled": p.is_enabled,
        "is_locked": p.is_locked,
        "locked_by": p.locked_by,
        "locked_at": p.locked_at.isoformat() if p.locked_at else None,
        "base_url": p.base_url,
        "host": p.host,
        "port": p.port,
        "auth_type": p.auth_type,
        "api_key": MASK if p.api_key else "",
        "user_key": MASK if p.user_key else "",
        "access_token": MASK if p.access_token else "",
        "refresh_token": MASK if p.refresh_token else "",
        "token_url": p.token_url,
        "token_expires_at": p.token_expires_at.isoformat() if p.token_expires_at else None,
        "extra_config": p.extra_config,
        "updated_at": p.updated_at.isoformat(),
    }


@csrf_exempt
@require_http_methods(["GET", "POST"])
def action_provider_collection(request):
    if not is_trusted_browser_or_ingress(request):
        return JsonResponse({"error": "Trusted UI/Ingress session required"}, status=403)

    if request.method == "GET":
        providers = ActionProvider.objects.all().order_by("slug")
        return JsonResponse({"providers": [_serialize_provider(p) for p in providers]})

    body = json.loads(request.body or "{}")
    if ActionProvider.objects.filter(slug=body.get("slug")).exists():
        return JsonResponse({"error": "Provider slug already exists"}, status=409)

    p = ActionProvider.objects.create(
        slug=body["slug"],
        friendly_name=body.get("friendly_name", body["slug"]),
        description=body.get("description", ""),
        driver=body["driver"],
        is_enabled=body.get("is_enabled", True),
        base_url=body.get("base_url", ""),
        host=body.get("host", ""),
        port=body.get("port"),
        auth_type=body.get("auth_type", ActionProvider.AUTH_NONE),
        api_key=body.get("api_key", ""),
        user_key=body.get("user_key", ""),
        access_token=body.get("access_token", ""),
        refresh_token=body.get("refresh_token", ""),
        token_url=body.get("token_url", ""),
        extra_config=body.get("extra_config", {}),
    )
    return JsonResponse(_serialize_provider(p), status=201)

@csrf_exempt
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def action_provider_crud(request, slug: str):
    p = get_object_or_404(ActionProvider, slug=slug)
    ok, msg = authorize_endpoint(request, p.endpoint_uuid, "actions:crud")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    if request.method == "GET":
        return JsonResponse(_serialize_provider(p))

    if p.is_locked:
        return JsonResponse({"error": f"Provider '{slug}' is locked by {p.locked_by or 'system'}"}, status=423)

    if request.method == "DELETE":
        p.delete()
        return JsonResponse({"deleted": slug})

    body = json.loads(request.body or "{}")
    for field in ("friendly_name", "description", "driver", "is_enabled", "base_url", "host", "port", "auth_type", "token_url", "extra_config"):
        if field in body:
            setattr(p, field, body[field])
    for secret in SECRET_FIELDS:
        if secret in body and body[secret] != MASK:
            setattr(p, secret, body[secret])
    p.save()
    return JsonResponse(_serialize_provider(p))

@csrf_exempt
@require_http_methods(["POST"])
def action_provider_lock(request, slug: str):
    p = get_object_or_404(ActionProvider, slug=slug)
    ok, msg = authorize_endpoint(request, p.endpoint_uuid, "actions:lock")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    body = json.loads(request.body or "{}")
    locked = bool(body.get("locked", not p.is_locked))
    p.is_locked = locked
    p.locked_by = body.get("by", "") if locked else ""
    p.locked_at = timezone.now() if locked else None
    p.save(update_fields=["is_locked", "locked_by", "locked_at", "updated_at"])
    return JsonResponse({"slug": p.slug, "is_locked": p.is_locked, "locked_by": p.locked_by})



@csrf_exempt
@require_http_methods(["POST"])
def action_provider_erase(request, slug: str):
    p = get_object_or_404(ActionProvider, slug=slug)
    ok, msg = authorize_endpoint(request, p.endpoint_uuid, "actions:erase")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    if p.is_locked:
        return JsonResponse({"error": f"Provider '{slug}' is locked"}, status=423)
    p.access_token = ""
    p.refresh_token = ""
    p.token_expires_at = None
    p.save(update_fields=["access_token", "refresh_token", "token_expires_at", "updated_at"])
    deleted_logs, _ = ActionExecutionLog.objects.filter(provider=p).delete()
    return JsonResponse({"erased": slug, "cleared_logs": deleted_logs})


@csrf_exempt
@require_http_methods(["POST"])
def action_trigger(request, slug: str):
    p = get_object_or_404(ActionProvider, slug=slug)
    ok, msg = authorize_endpoint(request, p.endpoint_uuid, "actions:trigger")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    body = json.loads(request.body or "{}")
    results = execute_action_list(
        [{"provider": p.slug, "template": body.get("template", {})}],
        body.get("context", {}),
    )
    return JsonResponse({"results": results})


@csrf_exempt
@require_http_methods(["POST"])
def action_oauth_handshake(request, slug: str):
    p = get_object_or_404(ActionProvider, slug=slug)
    ok, msg = authorize_endpoint(request, p.endpoint_uuid, "actions:oauth")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    refresh_oauth2_if_needed(p)
    return JsonResponse({"slug": p.slug, "token_expires_at": p.token_expires_at.isoformat() if p.token_expires_at else None})

@csrf_exempt
@require_http_methods(["GET", "POST"])
def endpoint_policy_collection(request):
    """Lists active EndpointAccessPolicies or mints a new signed stateless ama_... M2M token."""
    if not is_trusted_browser_or_ingress(request):
        return JsonResponse({"error": "Trusted UI/Ingress session required"}, status=403)

    if request.method == "GET":
        policies = EndpointAccessPolicy.objects.all().order_by("-created_at")
        return JsonResponse({
            "policies": [
                {
                    "id": pol.id,
                    "name": pol.name,
                    "endpoint_uuid": str(pol.endpoint_uuid),
                    "is_active": pol.is_active,
                    "expires_at": pol.expires_at.isoformat() if pol.expires_at else None,
                    "allowed_asns": pol.allowed_asns,
                    "allowed_cidrs": pol.allowed_cidrs,
                    "allowed_scopes": pol.allowed_scopes,
                }
                for pol in policies
            ]
        })

    body = json.loads(request.body or "{}")
    name = str(body.get("name", "")).strip()
    endpoint_uuid = str(body.get("endpoint_uuid", "")).strip()
    if not name or not endpoint_uuid:
        return JsonResponse({"error": "Both 'name' and 'endpoint_uuid' are required"}, status=400)

    days = int(body.get("expires_days") or body.get("expiration_days") or 0)
    expires_at = timezone.now() + timedelta(days=days) if days > 0 else None

    def _split_list(val):
        if isinstance(val, str):
            return [x.strip() for x in val.split(",") if x.strip()]
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        return []

    try:
        pol = EndpointAccessPolicy.objects.create(
            name=name,
            endpoint_uuid=endpoint_uuid,
            signing_secret=secrets.token_urlsafe(36),
            is_active=True,
            expires_at=expires_at,
            allowed_asns=[int(a) for a in _split_list(body.get("allowed_asns")) if a.isdigit()],
            allowed_cidrs=_split_list(body.get("allowed_cidrs")),
            allowed_scopes=_split_list(body.get("allowed_scopes")),
        )
    except Exception as exc:
        return JsonResponse({"error": f"Invalid policy parameters: {exc}"}, status=400)

    return JsonResponse({
        "id": pol.id,
        "name": pol.name,
        "endpoint_uuid": str(pol.endpoint_uuid),
        "token": pol.issue_stateless_token(),
    }, status=201)
