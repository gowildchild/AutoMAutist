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
from django.urls import path
from core.tasks import views

urlpatterns = [
    path("ui/tasks/", views.manager_ui, name="tasks-manager-ui"),
    path("tasks/confirm/<uuid:run_uuid>/", views.public_confirm_2fa_view, name="tasks-public-confirm-2fa"),
    path("api/tasks/", views.task_collection, name="api-tasks-list"),
    path("api/tasks/active/", views.task_active_alerts, name="api-tasks-active"),
    path("api/tasks/audit-logs/", views.task_audit_logs, name="api-tasks-audit-logs"),
    path("api/tasks/presets/export/", views.task_presets_export, name="api-tasks-presets-export"),
    path("api/tasks/presets/import/", views.task_presets_import, name="api-tasks-presets-import"),
    path("api/tasks/<slug:slug>/", views.task_crud, name="api-tasks-crud"),
    path("api/tasks/<slug:slug>/lock/", views.task_lock, name="api-tasks-lock"),
    path("api/tasks/<slug:slug>/erase/", views.task_erase, name="api-tasks-erase"),
    path("api/tasks/<slug:slug>/start/", views.task_start, name="api-tasks-start"),
    path("api/tasks/monitor/<uuid:run_uuid>/", views.task_monitor, name="api-tasks-monitor"),
    path("api/tasks/snooze/<uuid:run_uuid>/", views.task_snooze, name="api-tasks-snooze"),
    path("api/tasks/supersnooze/<uuid:run_uuid>/", views.task_supersnooze, name="api-tasks-supersnooze"),
    path("api/tasks/ack/<uuid:run_uuid>/", views.task_ack, name="api-tasks-ack"),
    path("api/tasks/2fack/<uuid:run_uuid>/", views.task_2fack, name="api-tasks-2fack"),
]
