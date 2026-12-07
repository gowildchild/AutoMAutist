from datetime import datetime
from django.conf import settings
from django.utils import timezone
from jinja2.sandbox import SandboxedEnvironment

_JINJA_ENV = SandboxedEnvironment(autoescape=False)


def format_human_duration(seconds: int) -> str:
    """Returns '<1m', '24m', or '1h 15m' (shows only minutes when under 1 hour)."""
    secs = max(0, int(seconds))
    if secs < 60:
        return "<1m"
    mins, _ = divmod(secs, 60)
    if mins < 60:
        return f"{mins}m"
    hours, rem_mins = divmod(mins, 60)
    return f"{hours}h {rem_mins}m" if rem_mins else f"{hours}h"


def build_template_context(task, run=None, extra: dict | None = None) -> dict:
    """Merges built-in task/run fields, human-readable durations, and custom slugs from /config/automautist-rest-django.conf."""
    now_local = timezone.localtime(timezone.now())
    open_sec = int((timezone.now() - run.started_at).total_seconds()) if run else 0
    open_min = max(0, open_sec // 60)

    # Custom user-defined slugs from CUSTOM_CONF["template_slugs"] in /config/automautist-rest-django.conf
    custom_slugs = dict(getattr(settings, "CUSTOM_TEMPLATE_SLUGS", {}))

    ctx = {
        **custom_slugs,
        "slug": task.slug,
        "friendly_name": task.friendly_name,
        "description": task.description,
        "time": now_local.strftime("%H:%M"),
        "date": now_local.strftime("%Y-%m-%d"),
        "params": task.alert_meta or {},
        "run_uuid": str(run.run_uuid) if run else "",
        "token": run.snooze_token if run else "",
        "state": run.state if run else "idle",
        "snooze_count": run.snooze_count if run else 0,
        "super_snooze_count": getattr(run, "super_snooze_count", 0) if run else 0,
        "nag_count": run.nag_count if run else 0,
        "open_seconds": open_sec,
        "open_minutes": open_min,
        "human_duration": format_human_duration(open_sec),
        "time_task": format_human_duration(open_sec),
    }
    if extra:
        ctx.update(extra)
    return ctx


def render_template_value(obj, context: dict):
    """Renders Jinja2 ({{ ... }} / {% ... %}) first, then {key} placeholders safely."""
    if isinstance(obj, str):
        rendered = obj
        if "{{" in rendered or "{%" in rendered:
            try:
                rendered = _JINJA_ENV.from_string(rendered).render(**context)
            except Exception:
                pass
        if "{" in rendered and "}" in rendered:
            try:
                rendered = rendered.format(**context)
            except Exception:
                pass
        return rendered
    if isinstance(obj, list):
        return [render_template_value(v, context) for v in obj]
    if isinstance(obj, dict):
        return {k: render_template_value(v, context) for k, v in obj.items()}
    return obj
