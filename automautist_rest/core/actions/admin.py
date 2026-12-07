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
# actions/admin.py
from django.contrib import admin
from django.utils import timezone
from core.actions.models import ActionProvider, ActionExecutionLog, EndpointAccessPolicy


@admin.action(description="Lock selected providers")
def lock_providers(modeladmin, request, queryset):
    queryset.update(is_locked=True, locked_by=request.user.username or "admin", locked_at=timezone.now())


@admin.action(description="Unlock selected providers")
def unlock_providers(modeladmin, request, queryset):
    queryset.update(is_locked=False, locked_by="", locked_at=None)


@admin.register(ActionProvider)
class ActionProviderAdmin(admin.ModelAdmin):
    list_display = ("slug", "friendly_name", "driver", "auth_type", "is_enabled", "is_locked", "locked_by", "updated_at")
    list_filter = ("driver", "auth_type", "is_enabled", "is_locked")
    search_fields = ("slug", "friendly_name", "base_url", "host")
    readonly_fields = ("endpoint_uuid", "updated_at")
    actions = [lock_providers, unlock_providers]

    def has_delete_permission(self, request, obj=None):
        if obj and obj.is_locked:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(EndpointAccessPolicy)
class EndpointAccessPolicyAdmin(admin.ModelAdmin):
    list_display = ("name", "endpoint_uuid", "is_active", "expires_at", "allowed_asns", "allowed_cidrs")
    list_filter = ("is_active",)
    search_fields = ("name", "endpoint_uuid")


@admin.register(ActionExecutionLog)
class ActionExecutionLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "task_slug", "provider", "stage", "success", "token")
    list_filter = ("success", "stage", "provider")
    search_fields = ("task_slug", "token")
    readonly_fields = ("created_at",)
