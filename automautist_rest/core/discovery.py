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
import atexit
import os
import socket
import threading
from django.conf import settings

_lock = threading.Lock()
_zc_instance = None
_zc_info = None

def _get_current_version() -> str:
    return str(getattr(settings, "APP_VERSION", "") or os.environ.get("AUTOMAUTIST_VERSION", "standalone"))


def _detect_lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    finally:
        s.close()


def get_discovery_payload(request=None) -> dict:
    """Canonical server capability & endpoint map returned by GET /api/discovery/."""
    port = int(os.environ.get("INGRESS_PORT", 19761))
    host_ip = _detect_lan_ip()
    if request is not None:
        raw_host = request.get_host().split(":")[0]
        if raw_host and raw_host not in ("127.0.0.1", "localhost"):
            host_ip = raw_host

    return {
        "service": "automautist",
        "name": "AutoMAutist REST Server",
        "version": _get_current_version(),
        "runtime_mode": getattr(settings, "RUNTIME_MODE", "STANDALONE"),
        "addon_slug": os.environ.get("AUTOMAUTIST_ADDON_SLUG", "standalone"),
        "host": host_ip,
        "port": port,
        "mdns_type": "_automautist._tcp.local.",
        "endpoints": {
            "discovery": "/api/discovery/",
            "tasks_list": "/api/tasks/",
            "tasks_active": "/api/tasks/active/",
            "tasks_ui": "/ui/tasks/",
            "actions_list": "/api/actions/",
            "actions_policies": "/api/actions/policies/",
            "mood_log": "/api/mood/log/",
            "mood_tags": "/api/mood/tags/",
            "mood_monitor": "/mood/monitor/",
            "assist_card": "/assist/card/",
            "assist_card_export": "/assist/card/export/",
            "domotica_trigger": "/api/trigger/",
            "domotica_ui": "/domotica/",
        },
    }


def stop_mdns_advertiser() -> None:
    global _zc_instance, _zc_info
    with _lock:
        if _zc_instance is not None:
            try:
                if _zc_info is not None:
                    _zc_instance.unregister_service(_zc_info)
                _zc_instance.close()
            except Exception:
                pass
            _zc_instance = None
            _zc_info = None


def start_mdns_advertiser(port: int | None = None) -> None:
    """Registers _automautist._tcp.local. in a background thread (safe under gunicorn --preload)."""
    global _zc_instance, _zc_info
    with _lock:
        if _zc_instance is not None:
            return
        try:
            from zeroconf import ServiceInfo, Zeroconf

            listen_port = int(port or os.environ.get("INGRESS_PORT", 19761))
            hostname = socket.gethostname()
            local_ip = _detect_lan_ip()
            service_type = "_automautist._tcp.local."
            service_name = f"AutoMAutist REST ({hostname}).{service_type}"

            props = {
                b"version": _get_current_version().encode("utf-8"),
                b"mode": str(getattr(settings, "RUNTIME_MODE", "STANDALONE")).encode("utf-8"),
                b"discovery": b"/api/discovery/",
                b"assist_card": b"/assist/card/",
            }

            _zc_info = ServiceInfo(
                service_type,
                service_name,
                addresses=[socket.inet_aton(local_ip)],
                port=listen_port,
                properties=props,
                server=f"{hostname}.local.",
            )
            _zc_instance = Zeroconf()
            _zc_instance.register_service(_zc_info)
            atexit.register(stop_mdns_advertiser)
            print(f"[AutoMAutist:DISCOVERY] mDNS broadcasting {service_name} at {local_ip}:{listen_port}")
        except Exception as exc:
            _zc_instance = None
            _zc_info = None
            print(f"[AutoMAutist:DISCOVERY] mDNS advertiser skipped: {exc}")
