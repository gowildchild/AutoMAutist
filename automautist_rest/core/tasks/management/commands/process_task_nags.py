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
# tasks/management/commands/process_task_nags.py
import time
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.actions.providers import execute_action_list
from core.tasks.bitmasks import SnoozeTokenData, TaskSnoozeParameters, TaskSnoozeTime, format_human_duration
from core.tasks.models import TaskRun


class Command(BaseCommand):
    help = "Processes active/snoozed TaskRuns: fires automatic nags, escalates over-maximum alerts, and closes expired cooldowns."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Run continuously in standalone daemon mode.")
        parser.add_argument("--interval", type=int, default=10, help="Polling interval in seconds when --loop is used.")

    def handle(self, *args, **options):
        if not options["loop"]:
            processed = self.tick()
            self.stdout.write(f"Processed {processed} task runs.")
            return

        interval = max(1, options["interval"])
        self.stdout.write(f"Starting AutoMAutist nag/escalation worker (interval={interval}s)...")
        while True:
            try:
                self.tick()
            except Exception as exc:
                self.stderr.write(f"[process_task_nags] Error: {exc}")
            time.sleep(interval)

    def tick(self) -> int:
        now = timezone.now()
        due_runs = TaskRun.objects.select_related("task").filter(
            state__in=[
                TaskRun.STATE_ACTIVE,
                TaskRun.STATE_SNOOZED,
                TaskRun.STATE_SUPERSNOOZED,
                TaskRun.STATE_MAXIMUM,
            ],
            next_nag_at__isnull=False,
            next_nag_at__lte=now,
        )
        count = 0
        for run in due_runs:
            with transaction.atomic():
                locked_run = TaskRun.objects.select_for_update().select_related("task").get(pk=run.pk)
                if locked_run.next_nag_at and locked_run.next_nag_at <= now:
                    self._process_single_run(locked_run, now)
                    count += 1
        return count

    def _process_single_run(self, run: TaskRun, now) -> None:
        task = run.task
        bm = task.json_bitmasks or {}
        meta = task.alert_meta or {}
        params = TaskSnoozeParameters(int(bm.get("snooze_params", 0)))
        st = TaskSnoozeTime(int(bm.get("snooze_time", 0)))

        # 1. Check if automatic reset cooldown window has elapsed -> auto-close run
        cooldown_mins = st.cooldown_minutes
        if cooldown_mins > 0 and now >= run.started_at + timedelta(minutes=cooldown_mins):
            run.state = TaskRun.STATE_CLOSED
            run.ended_at = now
            run.next_nag_at = None
            run.open_duration_seconds = int((now - run.started_at).total_seconds())
            run.audit_log.append({"event": "cooldown_reset_closed", "ts": now.isoformat()})
            run.save()
            self._sync_task_active_flag(task)
            execute_action_list(task.trigger_actions.get("clear", []), {
                "slug": task.slug,
                "friendly_name": task.friendly_name,
                "run_uuid": str(run.run_uuid),
                "token": run.snooze_token,
                "open_duration_seconds": run.open_duration_seconds,
                "human_duration": format_human_duration(run.open_duration_seconds),
            })
            return

        # 1b. If ALERT_CLEAR_ACK silenced the bell, keep run open silently until completed
        if run.alert_acked:
            run.next_nag_at = None
            run.save(update_fields=["next_nag_at"])
            return

        # 1c. If waking up from STATE_SUPERSNOOZED, transition back to STATE_ACTIVE/SNOOZED
        woke_from_supersnooze = run.state == TaskRun.STATE_SUPERSNOOZED
        if woke_from_supersnooze:
            run.state = TaskRun.STATE_ACTIVE

        # 2. Check if automatic re-warning or continuous nagging is enabled (or waking from SuperSnooze)
        if not woke_from_supersnooze and not (
            params & (TaskSnoozeParameters.SNOOZE_AUTOMATIC | TaskSnoozeParameters.SNOOZE_NAG | TaskSnoozeParameters.SNOOZE_MAXIMUM)
        ):
            run.next_nag_at = None
            run.save(update_fields=["next_nag_at"])
            return

        run.nag_count += 1
        max_cap = st.max_snoozes
        total_attempts = run.snooze_count + run.nag_count
        reached_max = bool(max_cap and total_attempts >= max_cap)

        # 3. Determine stage (snooze vs. maximum) and next interval
        if reached_max or run.state == TaskRun.STATE_MAXIMUM:
            run.state = TaskRun.STATE_MAXIMUM
            stage_key = "maximum"
            if params & TaskSnoozeParameters.ALERT_MAX_NAGGING:
                next_delta = timedelta(minutes=5)
            elif params & TaskSnoozeParameters.SNOOZE_MAXIMUM:
                next_delta = timedelta(minutes=10)
            else:
                next_delta = timedelta(seconds=st.nag_interval_seconds or 600)
        else:
            stage_key = "snooze"
            base_sec = st.nag_interval_seconds or 600
            next_delta = timedelta(seconds=base_sec)

        run.next_nag_at = now + next_delta

        # 4. Refresh timestamps inside the bit-packed snooze_token & wrap delivered_nibble 1..15
        tok_data = SnoozeTokenData.decode(run.snooze_token)
        tok_data.last_alert_ts = int(now.timestamp())

        # 4b. wrap counter when reaching 15 nags to 1
        # tok_data.delivered_nibble = min(15, tok_data.delivered_nibble + 1)
        tok_data.delivered_nibble = (tok_data.delivered_nibble % 15) + 1
        run.snooze_token = tok_data.encode()

        open_sec = max(0, int((now - run.started_at).total_seconds()))
        open_minutes = max(1, open_sec // 60)
        stage_sig = (task.signaling_meta.get("stages") or {}).get(stage_key, {})
        ctx = {
            "slug": task.slug,
            "friendly_name": task.friendly_name,
            "description": task.description,
            "run_uuid": str(run.run_uuid),
            "token": run.snooze_token,
            "stage": stage_key,
            "params": meta,
            "snooze_count": run.snooze_count,
            "super_snooze_count": run.super_snooze_count,
            "nag_count": run.nag_count,
            "open_minutes": open_minutes,
            "human_duration": format_human_duration(open_sec),
            "blink_ms": stage_sig.get("blink_ms", 500),
            "blink_amount": stage_sig.get("blink_amount", 6 if stage_key == "maximum" else 1),
            "bulb_rgb": stage_sig.get("bulb_rgb", [255, 40, 0]),
        }

        # 5. Execute stage actions (snooze or maximum)
        results = execute_action_list(task.trigger_actions.get(stage_key, []), ctx)

        # 6. Multi-step or single-shot secondary recipient escalation when maximum is hit
        if reached_max and (params & TaskSnoozeParameters.ALERT_MAX_SECONDARY):
            secondary_actions = task.trigger_actions.get("secondary", [])
            if secondary_actions:
                step_idx = run.escalation_step
                # If secondary_actions has multiple entries, escalate step-by-step on subsequent maximum ticks
                if step_idx < len(secondary_actions):
                    spec = secondary_actions[step_idx]
                    sec_res = execute_action_list([spec], {**ctx, "escalation_step": step_idx + 1})
                    results.extend(sec_res)
                    run.escalation_step = step_idx + 1
                    run.audit_log.append({
                        "event": "secondary_escalated",
                        "step": run.escalation_step,
                        "provider": spec.get("provider"),
                        "ts": now.isoformat(),
                    })

        # 7. If delivery failed and ALERT_DELIVERY_ERR is set, notify secondary fallback
        if (params & TaskSnoozeParameters.ALERT_DELIVERY_ERR) and any(not r.get("success") for r in results):
            execute_action_list(task.trigger_actions.get("secondary", []), ctx)
            run.audit_log.append({"event": "delivery_error_fallback", "ts": now.isoformat()})

        if params & TaskSnoozeParameters.ALERT_LOG_ACTIONS:
            run.audit_log.append({
                "event": f"worker_{stage_key}",
                "nag_count": run.nag_count,
                "next_nag_at": run.next_nag_at.isoformat(),
                "ts": now.isoformat(),
            })

        run.save()

    @staticmethod
    def _sync_task_active_flag(task) -> None:
        still_open = TaskRun.objects.filter(
            task=task,
            state__in=[
                TaskRun.STATE_ACTIVE,
                TaskRun.STATE_SNOOZED,
                TaskRun.STATE_SUPERSNOOZED,
                TaskRun.STATE_MAXIMUM,
            ],
        ).exists()
        if not still_open and task.is_active:
            task.is_active = False
            task.save(update_fields=["is_active", "updated_at"])
