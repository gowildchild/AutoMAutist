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
import hashlib
import hmac
import json
import base64
import uuid
import ipaddress
from django.db import models
from django.utils import timezone


class ActionProvider(models.Model):
    AUTH_NONE = "none"
    AUTH_API_KEY = "api_key"
    AUTH_USER_KEY = "user_key"
    AUTH_BEARER = "bearer"
    AUTH_BASIC = "basic"
    AUTH_OAUTH2 = "oauth2"
    AUTH_MQTT = "mqtt"
    AUTH_CHOICES = [
        (AUTH_NONE, "None"),
        (AUTH_API_KEY, "API Key"),
        (AUTH_USER_KEY, "API Token + User Key"),
        (AUTH_BEARER, "Bearer Token"),
        (AUTH_BASIC, "Basic Auth"),
        (AUTH_OAUTH2, "OAuth2 (Client + Refresh)"),
        (AUTH_MQTT, "MQTT Broker Credentials"),
    ]

    slug = models.SlugField(max_length=64, unique=True, db_index=True)
    friendly_name = models.CharField(max_length=128)
    driver = models.CharField(max_length=64, db_index=True)  # e.g. "http_push", "mqtt_publish", "hass_service", "webhook"
    endpoint_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_enabled = models.BooleanField(default=True)

    # Universal connection & credential fields
    base_url = models.CharField(max_length=512, blank=True)          # e.g. "https://api.pushover.net" or "http://homeassistant.local:8123"
    host = models.CharField(max_length=255, blank=True)              # For MQTT/TCP brokers
    port = models.PositiveIntegerField(null=True, blank=True)
    auth_type = models.CharField(max_length=24, choices=AUTH_CHOICES, default=AUTH_NONE)

    api_key = models.CharField(max_length=512, blank=True)           # App token / API key / Client ID
    user_key = models.CharField(max_length=512, blank=True)          # User key / Client secret / Password
    access_token = models.TextField(blank=True)                      # Bearer / OAuth2 access token
    refresh_token = models.TextField(blank=True)                     # OAuth2 refresh token
    token_url = models.CharField(max_length=512, blank=True)         # OAuth2 handshake/refresh URL
    token_expires_at = models.DateTimeField(null=True, blank=True)

    # Extra protocol headers, field mappings, TLS flags, or defaults
    extra_config = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    description = models.TextField(blank=True)
    is_locked = models.BooleanField(default=False, db_index=True)
    locked_by = models.CharField(max_length=128, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.slug} ({self.driver})"


class EndpointAccessPolicy(models.Model):
    """Binds a stateless signed API token to a specific endpoint_uuid, expiry, ASN list, and CIDR list."""
    name = models.CharField(max_length=128)
    endpoint_uuid = models.UUIDField(db_index=True)
    signing_secret = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    allowed_asns = models.JSONField(default=list, blank=True)        # e.g. [6848, 12322]
    allowed_cidrs = models.JSONField(default=list, blank=True)       # e.g. ["192.168.17.0/24", "10.0.0.0/8"]
    allowed_scopes = models.JSONField(default=list, blank=True)      # e.g. ["tasks:start", "tasks:ack", "actions:trigger"]
    created_at = models.DateTimeField(auto_now_add=True)

    def issue_stateless_token(self) -> str:
        payload = {
            "pid": self.id,
            "ep": str(self.endpoint_uuid),
            "exp": int(self.expires_at.timestamp()) if self.expires_at else 0,
            "asns": self.allowed_asns,
            "cidrs": self.allowed_cidrs,
            "scopes": self.allowed_scopes,
        }
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        sig = hmac.new(self.signing_secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        return f"ama_{b64}.{sig}"

    @classmethod
    def verify_stateless_token(cls, token: str, target_endpoint_uuid: str, client_ip: str = "", client_asn: int | None = None, required_scope: str = "") -> tuple[bool, str]:
        if not token.startswith("ama_") or "." not in token:
            return False, "Malformed API token"
        b64, sig = token[4:].split(".", 1)
        padded = b64 + "=" * (-len(b64) % 4)
        try:
            payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        except Exception:
            return False, "Invalid token encoding"

        if str(payload.get("ep")) != str(target_endpoint_uuid):
            return False, "Token not valid for this endpoint UUID"

        policy = cls.objects.filter(id=payload.get("pid"), endpoint_uuid=target_endpoint_uuid, is_active=True).first()
        if not policy:
            return False, "Policy inactive or revoked"

        expected_sig = hmac.new(policy.signing_secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, sig):
            return False, "Invalid token signature"

        exp = payload.get("exp", 0)
        if exp and timezone.now().timestamp() > exp:
            return False, "Token expired"

        scopes = payload.get("scopes") or []
        if required_scope and scopes and required_scope not in scopes:
            return False, f"Missing required scope: {required_scope}"

        asns = payload.get("asns") or []
        if asns and client_asn is not None and int(client_asn) not in [int(a) for a in asns]:
            return False, f"ASN {client_asn} not allowed"

        cidrs = payload.get("cidrs") or []
        if cidrs and client_ip:
            ip_obj = ipaddress.ip_address(client_ip)
            if not any(ip_obj in ipaddress.ip_network(c, strict=False) for c in cidrs):
                return False, f"IP {client_ip} not in allowed CIDRs"

        return True, "OK"

class ActionExecutionLog(models.Model):
    provider = models.ForeignKey(ActionProvider, on_delete=models.SET_NULL, null=True, blank=True)
    task_slug = models.CharField(max_length=64, db_index=True)
    token = models.CharField(max_length=96, blank=True, db_index=True)
    stage = models.CharField(max_length=32)
    payload = models.JSONField(default=dict, blank=True)
    success = models.BooleanField(default=False)
    response_meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
