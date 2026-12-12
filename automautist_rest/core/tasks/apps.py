from django.apps import AppConfig
from django.db.models.signals import post_migrate


def seed_task_presets(sender, **kwargs):
    from django.db import connection
    from django.db.utils import OperationalError
    from core.tasks.models import TaskRun, TaskParameterPreset

    # Ensure new columns & TaskParameterPreset table exist in existing SQLite DBs
    existing_tables = connection.introspection.table_names()
    with connection.schema_editor() as schema_editor:
        if TaskParameterPreset._meta.db_table not in existing_tables:
            schema_editor.create_model(TaskParameterPreset)

        if TaskRun._meta.db_table in existing_tables:
            run_cols = {
                col.name for col in connection.introspection.get_table_description(
                    connection.cursor(), TaskRun._meta.db_table
                )
            }
            for field_name in ("super_snooze_count", "alert_acked", "clear_confirm_pending", "escalation_step"):
                if field_name not in run_cols:
                    schema_editor.add_field(TaskRun, TaskRun._meta.get_field(field_name))

    presets = [
        # --- Theme & Signaling Colors ---
        ("color.dark.foreground", "Dark Theme Foreground", "color", "#f8f9fa", "theme", "Primary text color in dark mode"),
        ("color.dark.background", "Dark Theme Background", "color", "#121417", "theme", "Background surface color in dark mode"),
        ("color.light.foreground", "Light Theme Foreground", "color", "#212529", "theme", "Primary text color in light mode"),
        ("color.light.background", "Light Theme Background", "color", "#ffffff", "theme", "Background surface color in light mode"),
        ("color.night.foreground", "Night Theme Foreground", "color", "#ff6b6b", "theme", "Low-glare red/amber foreground for night"),
        ("color.night.background", "Night Theme Background", "color", "#08090a", "theme", "Ultra-dark background for night"),
        ("color.hmiled.foreground", "HMI LED Foreground", "color", "#00e5ff", "theme", "Accent color for wall displays / HMI LEDs"),
        ("color.hmiled.background", "HMI LED Background", "color", "#0b0d10", "theme", "Display backdrop for HMI LEDs"),
        ("bulb.alarm.rgb", "Alarm Bulb RGB", "rgb", [0, 80, 255], "signaling", "RGB color tuple for initial alarm flash"),
        ("bulb.maximum.rgb", "Maximum Escalation RGB", "rgb", [255, 30, 0], "signaling", "RGB color tuple when maximum snoozes hit"),
        ("blink.alarm.ms", "Alarm Blink Interval (ms)", "number", 500, "signaling", "Milliseconds per flash during alarm"),
        ("blink.alarm.amount", "Alarm Blink Count", "number", 3, "signaling", "Number of flashes before restoring light state"),
        ("blink.maximum.amount", "Maximum Blink Count", "number", 6, "signaling", "Number of flashes at maximum escalation"),

        # --- SuperSnooze, Timers & Recurrence ---
        ("supersnooze.minutes", "SuperSnooze Duration (min)", "number", 60, "snooze", "Minutes paused when SNOOZE_SUPER is triggered"),
        ("supersnooze.max_count", "Max SuperSnoozes Allowed", "number", 2, "snooze", "Maximum times SuperSnooze can be used per run (0=unlimited)"),
        ("recurrence.interval_minutes", "Recurrence Delay (min)", "number", 0, "schedule", "Minutes until ALERT_RECURRING spawns next cycle (0=immediate)"),
        ("schedule.time", "Daily Schedule Time", "time", "08:00", "schedule", "Scheduled daily trigger time (HH:MM)"),
        ("schedule.date", "Target Date", "date", "", "schedule", "Specific date constraint"),

        # --- Security, 2FA/3FA & Lock PIN ---
        ("challenge_code", "2FA Confirmation Code", "code", "1234", "security", "Required code for ALERT_REQUIRES_2FA"),
        ("third_factor_code", "3FA Caregiver/NFC Code", "code", "9999", "security", "Secondary caregiver/NFC code for ALERT_REQUIRES_3FA"),
        ("lock_pin", "Task Unlock Override PIN", "key", "", "security", "Optional PIN/phrase required to unlock a locked task"),
        ("public_confirm_url", "Public 2FA Portal Base URL", "text", "", "security", "External/local base URL for /tasks/confirm/<run_uuid>/ links"),

        # --- Escalation & Entities ---
        ("escalation.secondary_chain", "Secondary Escalation Chain", "json", [], "escalation", "Ordered list of provider slugs/targets for multi-step escalation"),
        ("escalation.step_minutes", "Escalation Step Interval (min)", "number", 15, "escalation", "Minutes between caregiver escalation steps"),
        ("target.light_entities", "Target Light Entity IDs", "json", ["light.living_room"], "entities", "Home Assistant light entities to flash & restore"),
        ("target.media_player", "Target Voice/TTS Speaker", "entity", "media_player.living_room", "entities", "Home Assistant media_player for TTS/chimes"),
        ("notify.priority", "Alert Priority (-2 to 2)", "prio", 1, "notifications", "Pushover priority level (2 = Emergency repeat)"),
        ("notify.sound", "Notification Sound Name", "text", "persistent", "notifications", "Pushover or local chime sound identifier"),
        ("notify.recipient_email", "Caregiver Escalation Email", "email", "", "notifications", "Email address for secondary escalation"),
    ]

    try:
        for key, label, vtype, default_val, cat, desc in presets:
            TaskParameterPreset.objects.get_or_create(
                key=key,
                defaults={
                    "label": label,
                    "value_type": vtype,
                    "default_value": default_val,
                    "category": cat,
                    "description": desc,
                },
            )
    except OperationalError:
        pass


class TasksConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core.tasks"
    label = "tasks"

    def ready(self):
        post_migrate.connect(seed_task_presets, sender=self)
