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
import ipaddress
from django.conf import settings
from core.actions.models import EndpointAccessPolicy


def is_trusted_browser_or_ingress(request) -> bool:
    """Allows authenticated Django/OIDC sessions, Home Assistant Ingress, or configured trusted LANs when no API token is sent."""
    if getattr(request, "user", None) and request.user.is_authenticated:
        return True

    raw_remote = request.META.get("REMOTE_ADDR", "")
    if getattr(request, "ingress_prefix", "") or request.headers.get("X-Ingress-Path"):
        try:
            if ipaddress.ip_address(raw_remote) in ipaddress.ip_network("172.30.32.0/23"):
                return True
        except ValueError:
            pass

    client_ip = request.META.get("HTTP_X_FORWARDED_FOR", raw_remote).split(",")[0].strip()
    try:
        ip_obj = ipaddress.ip_address(client_ip)
        for cidr in getattr(settings, "TRUSTED_NETWORKS", []):
            if ip_obj in ipaddress.ip_network(cidr, strict=False):
                return True
    except ValueError:
        pass

    return False


def authorize_endpoint(request, endpoint_uuid, scope: str) -> tuple[bool, str]:
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "").strip() if auth.startswith("Bearer ") else request.headers.get("X-AMA-Token", "")

    if token:
        client_ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()
        client_asn = request.headers.get("X-Client-ASN")
        return EndpointAccessPolicy.verify_stateless_token(
            token=token,
            target_endpoint_uuid=str(endpoint_uuid),
            client_ip=client_ip,
            client_asn=int(client_asn) if client_asn and client_asn.isdigit() else None,
            required_scope=scope,
        )

    if is_trusted_browser_or_ingress(request):
        return True, "OK (Trusted UI/Ingress)"

    return False, "Missing API token"
