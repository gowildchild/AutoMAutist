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
# tasks/admin.py
from django.contrib import admin
from django.utils import timezone
from core.tasks.models import Task, TaskRun


@admin.action(description="Lock selected tasks")
def make_locked(modeladmin, request, queryset):
    queryset.update(is_locked=True, locked_by=request.user.username or "admin", locked_at=timezone.now())


@admin.action(description="Unlock selected tasks")
def make_unlocked(modeladmin, request, queryset):
    queryset.update(is_locked=False, locked_by="", locked_at=None)


@admin.action(description="Soft-erase unlocked tasks (reset stats & runs)")
def soft_erase_unlocked(modeladmin, request, queryset):
    for task in queryset.filter(is_locked=False):
        task.runs.all().delete()
        task.is_active = False
        task.amount = 0
        task.last_queried = None
        task.json_queries = []
        task.json_meta = {}
        task.save()


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("slug", "friendly_name", "is_active", "is_locked", "locked_by", "amount", "last_queried", "updated_at")
    list_filter = ("is_active", "is_locked")
    search_fields = ("slug", "friendly_name", "description")
    readonly_fields = ("endpoint_uuid", "updated_at", "last_queried")
    actions = [make_locked, make_unlocked, soft_erase_unlocked]

    def has_delete_permission(self, request, obj=None):
        if obj and obj.is_locked:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(TaskRun)
class TaskRunAdmin(admin.ModelAdmin):
    list_display = ("run_uuid", "task", "state", "snooze_count", "nag_count", "open_duration_seconds", "started_at", "ended_at")
    list_filter = ("state", "task")
    search_fields = ("run_uuid", "snooze_token", "task__slug")
    readonly_fields = ("run_uuid", "snooze_token", "started_at")
