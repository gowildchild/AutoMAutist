import os
import sys
from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    label = "core"

    def ready(self):
        # Skip during management commands like makemigrations / migrate / collectstatic
        skip_cmds = {"makemigrations", "migrate", "collectstatic", "shell", "check", "test"}
        if any(cmd in sys.argv for cmd in skip_cmds):
            return
        # Under gunicorn --preload or Django runserver main process, start once
        if os.environ.get("RUN_MAIN") == "true" or "gunicorn" in sys.argv[0]:
            from core.discovery import start_mdns_advertiser
            start_mdns_advertiser()
