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
# actions/registry.py
from typing import Callable, Dict, Any
from core.actions.models import ActionProvider, ActionExecutionLog

_HANDLERS: Dict[str, Callable[[ActionProvider, dict, dict], dict]] = {}


def register_provider(provider_type: str):
    def decorator(func: Callable[[ActionProvider, dict, dict], dict]):
        _HANDLERS[provider_type] = func
        return func
    return decorator


def dispatch_action_list(action_specs: list[dict], context: dict) -> list[dict]:
    """
    Executes a list of provider-agnostic action dicts from Task.trigger_actions or Task.trigger_dst.
    Example action_spec:
      {
        "provider": "pushover-coach",
        "template": {"title": "AutoMAutist - HEALTH", "message": "Take {friendly_name}", "sound": "updown", "priority": 1}
      }
      {
        "provider": "audio-intraweb",
        "template": {"media_url": "http://intraweb.example.com/sounds/end-of-task-notification.mp3", "target": "kitchen"}
      }
      {
        "provider": "mqtt-main",
        "template": {"topic": "zigbee2mqtt/Kitchen Light/set", "payload": {"state": "ON", "color": {"rgb": "{bulb_rgb}"}}}
      }
    """
    results = []
    for spec in action_specs:
        provider_slug = spec.get("provider")
        provider = ActionProvider.objects.filter(slug=provider_slug, is_enabled=True).first()
        if not provider:
            results.append({"provider": provider_slug, "success": False, "error": "Provider not found or disabled"})
            continue

        handler = _HANDLERS.get(provider.provider_type)
        if not handler:
            results.append({"provider": provider_slug, "success": False, "error": f"No handler for {provider.provider_type}"})
            continue

        try:
            resp = handler(provider, spec.get("template", {}), context)
            ok = bool(resp.get("success", True))
        except Exception as exc:
            resp = {"success": False, "error": str(exc)}
            ok = False

        ActionExecutionLog.objects.create(
            provider=provider,
            task_slug=context.get("slug", ""),
            token=context.get("token", ""),
            stage=context.get("stage", "alarm"),
            payload=spec,
            success=ok,
            response_meta=resp,
        )
        results.append({"provider": provider_slug, "success": ok, "response": resp})
    return results
