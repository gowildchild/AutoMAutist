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
import uuid
from django.db import models
from django.utils import timezone


class Task(models.Model):
    slug = models.SlugField(max_length=64, unique=True, db_index=True)
    friendly_name = models.CharField(max_length=128)
    endpoint_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_active = models.BooleanField(default=False, db_index=True)

    last_queried = models.DateTimeField(null=True, blank=True)
    amount = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    feature_bitmask = models.BigIntegerField(default=0)
    json_bitmasks = models.JSONField(default=dict, blank=True)

    # Generalized signaling_meta: themes (dark, light, night, hmi-led) + stage blink rules (blink_ms, blink_amount, bulb_rgb)
    signaling_meta = models.JSONField(default=dict, blank=True)

    json_queries = models.JSONField(default=list, blank=True)
    json_meta = models.JSONField(default=dict, blank=True)
    alert_meta = models.JSONField(default=dict, blank=True)

    trigger_src = models.JSONField(default=list, blank=True)
    trigger_dst = models.JSONField(default=list, blank=True)
    trigger_ack = models.JSONField(default=list, blank=True)
    trigger_actions = models.JSONField(default=dict, blank=True)

    description = models.TextField(blank=True)
    is_locked = models.BooleanField(default=False, db_index=True)
    locked_by = models.CharField(max_length=128, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.friendly_name} ({self.slug})"


class TaskRun(models.Model):
    """Represents one active/historical execution of a Task, bound to a unique run_uuid and bit-packed snooze_token."""
    STATE_ACTIVE = "active"
    STATE_SNOOZED = "snoozed"
    STATE_SUPERSNOOZED = "supersnoozed"
    STATE_MAXIMUM = "maximum"
    STATE_ACKED = "acked"
    STATE_CLOSED = "closed"

    run_uuid = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True, editable=False)
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="runs")
    snooze_token = models.CharField(max_length=96, unique=True, db_index=True)
    state = models.CharField(max_length=16, default=STATE_ACTIVE, db_index=True)

    started_at = models.DateTimeField(default=timezone.now, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    last_snoozed_at = models.DateTimeField(null=True, blank=True)
    next_nag_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    snooze_count = models.PositiveIntegerField(default=0)
    super_snooze_count = models.PositiveIntegerField(default=0)
    nag_count = models.PositiveIntegerField(default=0)
    escalation_step = models.PositiveIntegerField(default=0)
    alert_acked = models.BooleanField(default=False)
    clear_confirm_pending = models.BooleanField(default=False)
    total_snoozed_seconds = models.PositiveIntegerField(default=0)
    open_duration_seconds = models.PositiveIntegerField(default=0)

    # Snapshot of light/entity states before blinking so they can be restored after 3 or 6 blinks
    restore_snapshot = models.JSONField(default=dict, blank=True)
    audit_log = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-started_at"]


class TaskParameterPreset(models.Model):
    """Database-backed library of reusable task parameters (color pickers, timers, recurrences, supersnooze, etc.)."""
    KEY_TYPES = [
        ("color", "Color Picker (#RRGGBB)"),
        ("rgb", "RGB Tuple ([R,G,B])"),
        ("number", "Number"),
        ("counter", "Counter"),
        ("hash", "Hash of Value"),
        ("salt", "Salt Value"),
        ("token", "Token"),
        ("ctoken", "Custom Token"),
        ("elevate", "Elevation Request"),
        ("key", "Key or Token"),
        ("log", "Log Entry"),
        ("code", "Code for Action"),
        ("time", "Time (HH:MM)"),
        ("date", "Date (DD/MM/YYYY)"),
        ("boolean", "Boolean (true/false)"),
        ("bitmask", "Bitmask"),
        ("feature", "Feature Bitmask"),
        ("policy", "Policy Bitmask"),
        ("constrain", "Constrain"),
        ("prio", "Priority"),
        ("tag", "Template Tag"),
        ("map", "Mapped Values"),
        ("trans", "Translation"),
        ("ipv4", "IPv4 Number"),
        ("ipv6", "IPv6 Number"),
        ("asn", "AS Number"),
        ("entity", "Entity ID"),
        ("email", "Email Address"),
        ("text", "Text / Entity ID"),
        ("json", "JSON List / Object"),
    ]
    key = models.CharField(max_length=80, unique=True)          # e.g. "color.dark.foreground"
    label = models.CharField(max_length=120)                    # e.g. "Dark Theme Foreground"
    value_type = models.CharField(max_length=16, choices=KEY_TYPES, default="text")
    default_value = models.JSONField(default=None, null=True, blank=True)
    category = models.CharField(max_length=40, default="general")
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["category", "key"]
