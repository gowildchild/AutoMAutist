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
# tasks/views.py (core endpoints with stateless token policy verification & run_uuid lifecycle)
import json
import ipaddress
from django.conf import settings
from datetime import timedelta
from django.http import JsonResponse, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.actions.auth import authorize_endpoint as _authorize, is_trusted_browser_or_ingress
from core.actions.models import EndpointAccessPolicy, ActionExecutionLog
from core.actions.providers import execute_action_list
from core.tasks.bitmasks import SnoozeTokenData, TaskSnoozeParameters, TaskSnoozeTime, format_human_duration
from core.tasks.models import Task, TaskRun, TaskParameterPreset
from core.models import ApiAuditLog


@require_http_methods(["GET"])
def manager_ui(request):
    return render(request, "tasks/manager.html")


@csrf_exempt
@require_http_methods(["GET", "POST", "PUT", "PATCH", "DELETE"])
def task_crud(request, slug: str):
    task = get_object_or_404(Task, slug=slug)
    ok, msg = _authorize(request, task.endpoint_uuid, "tasks:crud")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    if request.method == "GET":
        return JsonResponse({
            "slug": task.slug,
            "friendly_name": task.friendly_name,
            "description": task.description,
            "endpoint_uuid": str(task.endpoint_uuid),
            "is_active": task.is_active,
            "amount": task.amount,
            "feature_bitmask": task.feature_bitmask,
            "json_bitmasks": task.json_bitmasks,
            "signaling_meta": task.signaling_meta,
            "alert_meta": task.alert_meta,
            "trigger_src": task.trigger_src,
            "trigger_dst": task.trigger_dst,
            "trigger_ack": task.trigger_ack,
            "trigger_actions": task.trigger_actions,
        })
    if task.is_locked:
        return JsonResponse({"error": f"Task '{slug}' is locked by {task.locked_by or 'system'}"}, status=423)

    if request.method == "DELETE":
        task.delete()
        return JsonResponse({"deleted": slug})

    body = json.loads(request.body or "{}")
    for field in ("friendly_name","description","is_active","feature_bitmask","json_bitmasks","signaling_meta","alert_meta","trigger_src","trigger_dst","trigger_ack", "trigger_actions"):
        if field in body:
            setattr(task, field, body[field])
    task.save()
    return JsonResponse({"updated": task.slug})


@csrf_exempt
@require_http_methods(["POST"])
def task_start(request, slug: str):
    task = get_object_or_404(Task, slug=slug)
    ok, msg = _authorize(request, task.endpoint_uuid, "tasks:start")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    now = timezone.now()
    bm = task.json_bitmasks or {}
    st = TaskSnoozeTime(int(bm.get("snooze_time", 0)))
    tok = SnoozeTokenData(
        last_alert_ts=int(now.timestamp()),
        snooze_params=int(bm.get("snooze_params", 0)),
        snooze_time=int(st),
        ch_alarm=int(bm.get("ch_alarm", 0)),
        ch_snooze=int(bm.get("ch_snooze", 0)),
        ch_maximum=int(bm.get("ch_maximum", 0)),
        ch_secondary=int(bm.get("ch_secondary", 0)),
        cooldown_raw=st.cooldown_minutes,
        delivered_nibble=1,
        acked_nibble=0,
    ).encode()

    run = TaskRun.objects.create(
        task=task,
        snooze_token=tok,
        state=TaskRun.STATE_ACTIVE,
        started_at=now,
        next_nag_at=now + timedelta(seconds=st.nag_interval_seconds) if st.nag_interval_seconds else None,
        audit_log=[{"event": "started", "ts": now.isoformat()}],
    )
    task.is_active = True
    task.amount += 1
    task.last_queried = now
    task.save(update_fields=["is_active", "amount", "last_queried", "updated_at"])

    stage_sig = (task.signaling_meta.get("stages") or {}).get("alarm", {})
    ctx = {
        "slug": task.slug,
        "friendly_name": task.friendly_name,
        "run_uuid": str(run.run_uuid),
        "token": tok,
        "blink_ms": stage_sig.get("blink_ms", 500),
        "blink_amount": stage_sig.get("blink_amount", 3),
        "bulb_rgb": stage_sig.get("bulb_rgb", [0, 80, 255]),
    }
    action_results = execute_action_list(task.trigger_actions.get("alarm", []), ctx)
    if any(r.get("success") for r in action_results):
        run.delivered_at = now
        run.save(update_fields=["delivered_at"])

    return JsonResponse({"run_uuid": str(run.run_uuid), "token": tok, "signaling": stage_sig, "actions": action_results})


@require_http_methods(["GET"])
def task_monitor(request, run_uuid):
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    now = timezone.now()
    open_sec = int((now - run.started_at).total_seconds())
    profile = request.GET.get("profile", "dark")
    themes = run.task.signaling_meta.get("themes") or {}
    return JsonResponse({
        "run_uuid": str(run.run_uuid),
        "task": run.task.slug,
        "state": run.state,
        "token": run.snooze_token,
        "open_duration_seconds": open_sec,
        "snooze_count": run.snooze_count,
        "nag_count": run.nag_count,
        "theme": themes.get(profile, themes.get("dark", {})),
        "stages": run.task.signaling_meta.get("stages", {}),
    })


@csrf_exempt
@require_http_methods(["POST"])
def task_snooze_raw(request, run_uuid):
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    if run.state in (TaskRun.STATE_ACKED, TaskRun.STATE_CLOSED):
        return JsonResponse({"error": "Task is already closed"}, status=409)

    params = TaskSnoozeParameters(int((run.task.json_bitmasks or {}).get("snooze_params", 0)))
    if not (params & TaskSnoozeParameters.SNOOZE_ALLOWED):
        return JsonResponse({"error": "Forbidden to snooze this task!"}, status=403)

    st = TaskSnoozeTime(int((run.task.json_bitmasks or {}).get("snooze_time", 0)))
    now = timezone.now()
    run.snooze_count += 1
    run.last_snoozed_at = now
    max_cap = st.max_snoozes

    if max_cap and run.snooze_count >= max_cap:
        run.state = TaskRun.STATE_MAXIMUM
        stage_key = "maximum"
        # Over maximum: nag every 10 minutes if SNOOZE_MAXIMUM is set
        run.next_nag_at = now + timedelta(minutes=10) if (params & TaskSnoozeParameters.SNOOZE_MAXIMUM) else None
    else:
        run.state = TaskRun.STATE_SNOOZED
        stage_key = "snooze"
        run.next_nag_at = now + timedelta(seconds=st.nag_interval_seconds or 600)

    tok_data = SnoozeTokenData.decode(run.snooze_token)
    tok_data.last_snooze_ts = int(now.timestamp())
    run.snooze_token = tok_data.encode()
    run.audit_log.append({"event": stage_key, "snooze_count": run.snooze_count, "ts": now.isoformat()})
    run.save()
    open_minutes = max(1, int((now - run.started_at).total_seconds() // 60))
    stage_sig = (run.task.signaling_meta.get("stages") or {}).get(stage_key, {})
    ctx = {
        "slug": run.task.slug,
        "friendly_name": run.task.friendly_name,
        "run_uuid": str(run.run_uuid),
        "token": run.snooze_token,
        "snooze_count": run.snooze_count,
        "open_minutes": open_minutes,
        "blink_ms": stage_sig.get("blink_ms", 500),
        "blink_amount": stage_sig.get("blink_amount", 6 if stage_key == "maximum" else 1),
        "bulb_rgb": stage_sig.get("bulb_rgb", [255, 60, 0]),
    }
    action_results = execute_action_list(run.task.trigger_actions.get(stage_key, []), ctx)
    return JsonResponse({"run_uuid": str(run.run_uuid), "state": run.state, "token": run.snooze_token, "signaling": stage_sig, "actions": action_results})

@csrf_exempt
@require_http_methods(["POST"])
def task_snooze(request, run_uuid):
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    if not run.delivered_at:
        return JsonResponse({"error": "Trying to snooze a quiet bird?"}, status=409)

    ok, msg = _authorize(request, run.task.endpoint_uuid, "tasks:snooze")
    if not ok:
        return JsonResponse({"error": msg}, status=403)

    if run.state in (TaskRun.STATE_ACKED, TaskRun.STATE_CLOSED):
        return JsonResponse({"error": "Task is already closed"}, status=409)

    params = TaskSnoozeParameters(int((run.task.json_bitmasks or {}).get("snooze_params", 0)))
    if not (params & TaskSnoozeParameters.SNOOZE_ALLOWED):
        return JsonResponse({"error": "Forbidden to snooze this task!"}, status=403)

    if params & TaskSnoozeParameters.SNOOZE_LOCKED:
        return JsonResponse({"error": "Snooze is locked for this task!"}, status=423)

    # 1. Anti-replay: verify token CRC8 and ensure it matches the current step's active token
    body = json.loads(request.body or "{}")
    provided_token = (body.get("token") or "").strip().upper()
    if not provided_token:
        return JsonResponse({"error": "Snooze token missing"}, status=400)

    try:
        provided_data = SnoozeTokenData.decode(provided_token)
        current_data = SnoozeTokenData.decode(run.snooze_token)
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)

    if provided_token != run.snooze_token.upper() or provided_data.delivered_nibble != current_data.delivered_nibble:
        return JsonResponse(
            {"error": "Snooze token is stale or already used!", "expected_seq": current_data.delivered_nibble},
            status=409,
        )

    # 2. Anti-spam cooldown: prevent rapid double-taps from jumping straight to 'maximum'
    now = timezone.now()
    min_gap_sec = int((run.task.alert_meta or {}).get("min_snooze_gap_seconds", 30))
    last_touch = run.last_snoozed_at or run.started_at
    if min_gap_sec > 0 and (now - last_touch).total_seconds() < min_gap_sec:
        retry_after = max(1, int(min_gap_sec - (now - last_touch).total_seconds()))
        return JsonResponse({"error": "Cool down hitting the snooze button!", "retry_after_seconds": retry_after}, status=429)

    st = TaskSnoozeTime(int((run.task.json_bitmasks or {}).get("snooze_time", 0)))
    run.snooze_count += 1
    run.last_snoozed_at = now
    max_cap = st.max_snoozes

    if max_cap and run.snooze_count >= max_cap:
        run.state = TaskRun.STATE_MAXIMUM
        stage_key = "maximum"
        run.next_nag_at = now + timedelta(minutes=10) if (params & TaskSnoozeParameters.SNOOZE_MAXIMUM) else None
    else:
        run.state = TaskRun.STATE_SNOOZED
        stage_key = "snooze"
        run.next_nag_at = now + timedelta(seconds=st.nag_interval_seconds or 600)

    # 3. Advance sequence counter (1..15) and rotate snooze_token so this token can never be replayed
    next_seq = (current_data.delivered_nibble % 15) + 1
    current_data.last_snooze_ts = int(now.timestamp())
    current_data.delivered_nibble = next_seq
    run.snooze_token = current_data.encode()

    open_minutes = max(1, int((now - run.started_at).total_seconds() // 60))
    run.audit_log.append({"event": stage_key, "snooze_count": run.snooze_count, "seq": next_seq, "ts": now.isoformat()})
    run.save()

    stage_sig = (run.task.signaling_meta.get("stages") or {}).get(stage_key, {})
    ctx = {
        "slug": run.task.slug,
        "friendly_name": run.task.friendly_name,
        "run_uuid": str(run.run_uuid),
        "token": run.snooze_token,
        "snooze_count": run.snooze_count,
        "open_minutes": open_minutes,
        "blink_ms": stage_sig.get("blink_ms", 500),
        "blink_amount": stage_sig.get("blink_amount", 6 if stage_key == "maximum" else 1),
        "bulb_rgb": stage_sig.get("bulb_rgb", [255, 60, 0]),
    }
    action_results = execute_action_list(run.task.trigger_actions.get(stage_key, []), ctx)
    return JsonResponse({
        "run_uuid": str(run.run_uuid),
        "state": run.state,
        "token": run.snooze_token,
        "seq": next_seq,
        "signaling": stage_sig,
        "actions": action_results,
    })



def _finalize_run_ack(run: TaskRun, method: str, payload: dict):
    now = timezone.now()
    tok_data = SnoozeTokenData.decode(run.snooze_token)
    tok_data.last_ack_ts = int(now.timestamp())
    tok_data.acked_nibble = 1
    run.snooze_token = tok_data.encode()
    run.state = TaskRun.STATE_ACKED
    run.ended_at = now
    run.open_duration_seconds = max(0, int((now - run.started_at).total_seconds()))
    run.audit_log.append({"event": "acked", "method": method, "meta": payload, "ts": now.isoformat()})
    run.save()

    if not TaskRun.objects.filter(task=run.task, state__in=[TaskRun.STATE_ACTIVE, TaskRun.STATE_SNOOZED, TaskRun.STATE_MAXIMUM]).exists():
        run.task.is_active = False
        run.task.save(update_fields=["is_active", "updated_at"])

    ctx = {"slug": run.task.slug, "friendly_name": run.task.friendly_name, "run_uuid": str(run.run_uuid), "token": run.snooze_token}
    execute_action_list(run.task.trigger_actions.get("clear", []), ctx)


@csrf_exempt
@require_http_methods(["POST"])
def task_ack(request, run_uuid):
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    params = TaskSnoozeParameters(int((run.task.json_bitmasks or {}).get("snooze_params", 0)))
    if params & (TaskSnoozeParameters.ALERT_REQUIRES_2FA | TaskSnoozeParameters.ALERT_REQUIRES_3FA):
        return JsonResponse({"error": "2FA/3FA required; submit challenge to api-tasks-2fack"}, status=428)

    body = json.loads(request.body or "{}")
    if "token" in body:
        SnoozeTokenData.decode(body["token"])  # Verifies CRC8 integrity
    _finalize_run_ack(run, "direct", body)
    return JsonResponse({"run_uuid": str(run.run_uuid), "state": run.state, "token": run.snooze_token, "open_duration_seconds": run.open_duration_seconds})


@csrf_exempt
@require_http_methods(["POST"])
def task_2fack(request, run_uuid):
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    body = json.loads(request.body or "{}")
    expected_code = str((run.task.alert_meta or {}).get("challenge_code", ""))
    if expected_code and str(body.get("challenge_code", "")) != expected_code:
        return JsonResponse({"error": "Invalid 2FA/3FA challenge response"}, status=401)
    if "token" in body:
        SnoozeTokenData.decode(body["token"])
    _finalize_run_ack(run, "2fa", body)

    return JsonResponse({"run_uuid": str(run.run_uuid), "state": run.state, "token": run.snooze_token, "open_duration_seconds": run.open_duration_seconds})

@csrf_exempt
@require_http_methods(["GET", "POST"])
def task_collection(request):
    if request.method == "GET":
        tasks = Task.objects.all().order_by("slug")
        return JsonResponse({
            "tasks": [
                {
                    "slug": t.slug,
                    "friendly_name": t.friendly_name,
                    "description": t.description,
                    "endpoint_uuid": str(t.endpoint_uuid),
                    "is_active": t.is_active,
                    "is_locked": t.is_locked,
                    "amount": t.amount,
                }
                for t in tasks
            ]
        })

    body = json.loads(request.body or "{}")
    slug = body["slug"]
    if Task.objects.filter(slug=slug).exists():
        return JsonResponse({"error": "Task slug already exists"}, status=409)

    base_data = {}
    if body.get("clone_from"):
        src = get_object_or_404(Task, slug=body["clone_from"])
        base_data = {
            "feature_bitmask": src.feature_bitmask,
            "json_bitmasks": dict(src.json_bitmasks),
            "signaling_meta": dict(src.signaling_meta),
            "alert_meta": dict(src.alert_meta),
            "trigger_src": list(src.trigger_src),
            "trigger_dst": list(src.trigger_dst),
            "trigger_ack": list(src.trigger_ack),
            "trigger_actions": dict(src.trigger_actions),
        }

    for field in ("feature_bitmask", "json_bitmasks", "signaling_meta", "alert_meta", "trigger_src", "trigger_dst", "trigger_ack", "trigger_actions"):
        if field in body:
            base_data[field] = body[field]

    t = Task.objects.create(
        slug=slug,
        friendly_name=body.get("friendly_name", slug),
        description=body.get("description", ""),
        **base_data,
    )
    return JsonResponse({"created": t.slug, "endpoint_uuid": str(t.endpoint_uuid)}, status=201)


@csrf_exempt
@require_http_methods(["POST"])
def task_lock(request, slug: str):
    t = get_object_or_404(Task, slug=slug)
    body = json.loads(request.body or "{}")
    locked = bool(body.get("locked", not t.is_locked))
    t.is_locked = locked
    t.locked_by = body.get("by", "") if locked else ""
    t.locked_at = timezone.now() if locked else None
    t.save(update_fields=["is_locked", "locked_by", "locked_at", "updated_at"])
    return JsonResponse({"slug": t.slug, "is_locked": t.is_locked, "locked_by": t.locked_by})


@csrf_exempt
@require_http_methods(["POST"])
def task_erase(request, slug: str):
    """Soft-erase: resets counters, query logs, and run history without deleting the task config."""
    t = get_object_or_404(Task, slug=slug)
    if t.is_locked:
        return JsonResponse({"error": f"Task '{slug}' is locked"}, status=423)
    deleted_runs, _ = t.runs.all().delete()
    t.is_active = False
    t.amount = 0
    t.last_queried = None
    t.json_queries = []
    t.json_meta = {}
    t.save(update_fields=["is_active", "amount", "last_queried", "json_queries", "json_meta", "updated_at"])
    return JsonResponse({"erased": slug, "deleted_runs": deleted_runs})

def public_confirm_2fa_view(request, run_uuid):
    """Public/caregiver mobile-friendly 2FA & 3FA confirmation page (/tasks/confirm/<run_uuid>/)."""
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    task = run.task
    bm = task.json_bitmasks or {}
    params = TaskSnoozeParameters(int(bm.get("snooze_params", 0)))
    meta = task.alert_meta or {}

    requires_3fa = bool(params & TaskSnoozeParameters.ALERT_REQUIRES_3FA)
    open_sec = run.open_duration_seconds if run.ended_at else max(0, int((timezone.now() - run.started_at).total_seconds()))
    context = {
        "task": task,
        "run": run,
        "requires_3fa": requires_3fa,
        "open_duration": format_human_duration(open_sec),
        "error_msg": "",
        "result_data": None,
    }

    if request.method == "POST" and run.state not in (TaskRun.STATE_ACKED, TaskRun.STATE_CLOSED):
        code = request.POST.get("challenge_code", "").strip()
        code_3fa = request.POST.get("third_factor_code", "").strip()
        expected_code = str(meta.get("challenge_code", "")).strip()
        expected_3fa = str(meta.get("third_factor_code", "")).strip()

        if expected_code and code != expected_code:
            context["error_msg"] = "Invalid 2FA confirmation code."
        elif requires_3fa and expected_3fa and code_3fa != expected_3fa:
            context["error_msg"] = "Invalid 3FA caregiver/secondary verification code."
        else:
            now = timezone.now()
            run.state = TaskRun.STATE_ACKED
            run.ended_at = now
            run.next_nag_at = None
            run.open_duration_seconds = int((now - run.started_at).total_seconds())
            run.audit_log.append({
                "event": "public_2fa_confirmed",
                "requires_3fa": requires_3fa,
                "ts": now.isoformat(),
            })
            run.save()
            _sync_task_active_flag(task)
            human_dur = format_human_duration(run.open_duration_seconds)
            execute_action_list(task.trigger_actions.get("clear", []), {
                "slug": task.slug,
                "friendly_name": task.friendly_name,
                "run_uuid": str(run.run_uuid),
                "token": run.snooze_token,
                "open_duration_seconds": run.open_duration_seconds,
                "human_duration": human_dur,
            })
            context["result_data"] = {
                "message": "Task has been verified and cleared.",
                "human_duration": human_dur,
            }

    return render(request, "tasks/confirm_2fa.html", context)

@require_http_methods(["GET"])
def task_active_alerts(request):
    """Returns currently open/active TaskRuns for the UI alert banner and Home Assistant integration."""
    active_states = [
#        TaskRun.STATE_OPEN,
        TaskRun.STATE_ACTIVE,
        TaskRun.STATE_SNOOZED,
        TaskRun.STATE_SUPERSNOOZED,
        TaskRun.STATE_MAXIMUM,
#        TaskRun.STATE_SECONDARY,
    ]
    runs = (
        TaskRun.objects.select_related("task")
        .filter(state__in=active_states)
        .order_by("-started_at")
    )
    now = timezone.now()
    alerts = []
    for r in runs:
        t = r.task
        bm = t.json_bitmasks or {}
        params = TaskSnoozeParameters(int(bm.get("snooze_params", 0)))
        open_sec = max(0, int((now - r.started_at).total_seconds()))
        alerts.append({
            "run_uuid": str(r.run_uuid),
            "slug": t.slug,
            "friendly_name": t.friendly_name,
            "description": t.description,
            "state": r.state,
            "stage": r.stage,
            "snooze_token": r.snooze_token,
            "snooze_count": r.snooze_count,
            "super_snooze_count": r.super_snooze_count,
            "nag_count": r.nag_count,
            "open_duration_seconds": open_sec,
            "human_duration": format_human_duration(open_sec),
            "snooze_allowed": bool(params & TaskSnoozeParameters.SNOOZE_ALLOWED),
            "supersnooze_allowed": bool(params & TaskSnoozeParameters.SNOOZE_SUPER),
            "requires_2fa": bool(params & TaskSnoozeParameters.ALERT_REQUIRES_2FA),
            "requires_3fa": bool(params & TaskSnoozeParameters.ALERT_REQUIRES_3FA),
            "clear_ack": bool(params & TaskSnoozeParameters.ALERT_CLEAR_ACK),
            "retire_ack": bool(params & TaskSnoozeParameters.ALERT_RETIRE_ACK),
            "clear_confirm": bool(params & TaskSnoozeParameters.ALERT_CLEAR_CONFIRM),
        })
    return JsonResponse({"alerts": alerts})

@require_http_methods(["GET"])
def task_presets_export(request):
    """Exports all configured TaskDefinitions (and optional ActionProviders) as portable JSON."""
    if not is_trusted_browser_or_ingress(request):
        return JsonResponse({"error": "Trusted UI/Ingress session required"}, status=403)

    tasks_out = []
    for t in TaskDefinition.objects.all().order_by("slug"):
        tasks_out.append({
            "slug": t.slug,
            "friendly_name": t.friendly_name,
            "description": t.description,
            "is_enabled": t.is_enabled,
            "is_locked": t.is_locked,
            "locked_by": t.locked_by,
            "snooze_interval_seconds": t.snooze_interval_seconds,
            "max_snooze_count": t.max_snooze_count,
            "secondary_interval_seconds": t.secondary_interval_seconds,
            "max_secondary_count": t.max_secondary_count,
            "json_bitmasks": t.json_bitmasks,
            "alert_meta": t.alert_meta,
            "custom_params": t.custom_params,
            "trigger_actions": t.trigger_actions,
        })

    return JsonResponse({
        "format": "automautist-task-presets-v1",
        "exported_at": timezone.now().isoformat(),
        "count": len(tasks_out),
        "tasks": tasks_out,
    })


@csrf_exempt
@require_http_methods(["POST"])
def task_presets_import(request):
    """Imports or updates TaskDefinitions from a JSON preset payload (respecting locked tasks)."""
    if not is_trusted_browser_or_ingress(request):
        return JsonResponse({"error": "Trusted UI/Ingress session required"}, status=403)

    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)

    items = body.get("tasks") if isinstance(body, dict) else body
    if not isinstance(items, list):
        return JsonResponse({"error": "Expected a list under 'tasks'"}, status=400)

    created, updated, skipped_locked = 0, 0, []
    updatable_fields = (
        "friendly_name",
        "description",
        "is_enabled",
        "snooze_interval_seconds",
        "max_snooze_count",
        "secondary_interval_seconds",
        "max_secondary_count",
        "json_bitmasks",
        "alert_meta",
        "custom_params",
        "trigger_actions",
    )

    for entry in items:
        if not isinstance(entry, dict) or not entry.get("slug"):
            continue
        slug = str(entry["slug"]).strip()
        existing = TaskDefinition.objects.filter(slug=slug).first()
        if existing:
            if existing.is_locked:
                skipped_locked.append(slug)
                continue
            for field in updatable_fields:
                if field in entry:
                    setattr(existing, field, entry[field])
            existing.save()
            updated += 1
        else:
            kwargs = {
                "slug": slug,
                "friendly_name": entry.get("friendly_name", slug),
            }
            for field in updatable_fields:
                if field in entry and field != "friendly_name":
                    kwargs[field] = entry[field]
            TaskDefinition.objects.create(**kwargs)
            created += 1

    return JsonResponse({
        "status": "ok",
        "created": created,
        "updated": updated,
        "skipped_locked": skipped_locked,
    })

@require_http_methods(["GET"])
def task_audit_logs(request):
    """Returns recent TaskRun audit events and ApiFailureLog entries for /ui/tasks/."""
    if not is_trusted_browser_or_ingress(request):
        return JsonResponse({"error": "Trusted UI/Ingress session required"}, status=403)

    limit = min(int(request.GET.get("limit", 50)), 200)
    runs_out = []
    for r in TaskRun.objects.select_related("task").order_by("-started_at")[:limit]:
        runs_out.append({
            "run_uuid": str(r.run_uuid),
            "slug": r.task.slug,
            "friendly_name": r.task.friendly_name,
            "state": r.state,
            "stage": r.stage,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "ended_at": r.ended_at.isoformat() if r.ended_at else None,
            "snooze_count": r.snooze_count,
            "super_snooze_count": r.super_snooze_count,
            "nag_count": r.nag_count,
            "audit_log": r.audit_log or [],
        })

    failures_out = []
    try:
        from core.models import ApiFailureLog
        for f in ApiFailureLog.objects.order_by("-timestamp")[:limit]:
            failures_out.append({
                "id": f.id,
                "timestamp": f.timestamp.isoformat() if f.timestamp else None,
                "method": f.method,
                "path": f.path,
                "status_code": f.status_code,
                "client_ip": f.client_ip,
                "reason": f.reason,
                "detail": f.detail,
            })
    except Exception:
        pass

    return JsonResponse({
        "runs": runs_out,
        "failures": failures_out,
    })

@csrf_exempt
@require_http_methods(["POST"])
def task_supersnooze(request, run_uuid):
    """Extended pause (SNOOZE_SUPER) on an active TaskRun (/api/tasks/supersnooze/<run_uuid>/)."""
    run = get_object_or_404(TaskRun.objects.select_related("task"), run_uuid=run_uuid)
    task = run.task
    if not _authorize_task_request(request, task, "tasks:snooze"):
        return JsonResponse({"error": "Unauthorized"}, status=401)

    if run.state in (TaskRun.STATE_ACKED, TaskRun.STATE_CLOSED):
        return JsonResponse({"error": "Task is already closed", "state": run.state}, status=409)

    bm = task.json_bitmasks or {}
    params = TaskSnoozeParameters(int(bm.get("snooze_params", 0)))
    if not (params & TaskSnoozeParameters.SNOOZE_SUPER):
        return JsonResponse({"error": "SuperSnooze not enabled on this task"}, status=403)

    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        body = {}

    meta = task.alert_meta or {}
    ss_cfg = meta.get("supersnooze") if isinstance(meta.get("supersnooze"), dict) else {}
    minutes = int(body.get("minutes") or ss_cfg.get("minutes") or 120)
    minutes = max(1, min(minutes, 1440))

    now = timezone.now()
    run.state = TaskRun.STATE_SUPERSNOOZED
    run.stage = "supersnooze"
    run.super_snooze_count += 1
    run.next_nag_at = now + timedelta(minutes=minutes)
    run.audit_log.append({
        "event": "supersnoozed",
        "minutes": minutes,
        "super_snooze_count": run.super_snooze_count,
        "ts": now.isoformat(),
    })
    run.save()

    open_sec = max(0, int((now - run.started_at).total_seconds()))
    human_dur = format_human_duration(open_sec)
    execute_action_list(task.trigger_actions.get("supersnooze", []), {
        "slug": task.slug,
        "friendly_name": task.friendly_name,
        "run_uuid": str(run.run_uuid),
        "token": run.snooze_token,
        "stage": run.stage,
        "snooze_count": run.snooze_count,
        "super_snooze_count": run.super_snooze_count,
        "nag_count": run.nag_count,
        "open_duration_seconds": open_sec,
        "human_duration": human_dur,
        "supersnooze_minutes": minutes,
    })

    return JsonResponse({
        "status": "supersnoozed",
        "run_uuid": str(run.run_uuid),
        "state": run.state,
        "super_snooze_count": run.super_snooze_count,
        "minutes": minutes,
        "next_nag_at": run.next_nag_at.isoformat(),
    })
