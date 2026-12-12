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
from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.db.utils import OperationalError


def seed_default_action_providers(sender, **kwargs):
    from core.actions.models import ActionProvider

    try:
        ActionProvider.objects.get_or_create(
            slug="hass-main",
            defaults={
                "friendly_name": "Home Assistant Main (Supervisor)",
                "description": "Built-in Home Assistant REST service bridge (uses SUPERVISOR_TOKEN automatically when API key is blank).",
                "driver": "hass_service",
                "is_enabled": True,
                "base_url": "http://supervisor/core",
                "auth_type": ActionProvider.AUTH_BEARER,
                "extra_config": {},
            },
        )
    except OperationalError:
        pass


class ActionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core.actions"
    label = "actions"

    def ready(self):
        post_migrate.connect(seed_default_action_providers, sender=self)
