"""Audit log: who did what, from where. Writes never break the request they record."""
import ipaddress
import logging

from django.conf import settings
from django.db import transaction

logger = logging.getLogger("shop.audit")

# Keys whose values must never reach the log, whatever a caller passes in.
SECRET_KEYS = {"password", "new_password", "old_password", "confirm_password", "token", "refresh", "access"}


def client_ip(request):
    """The client IP, trusting only the last NUM_PROXIES entries of X-Forwarded-For.

    Same rule DRF's throttles use, so the audit log and rate limits agree.
    """
    if request is None:
        return None
    meta = request.META
    remote = meta.get("REMOTE_ADDR")
    xff = meta.get("HTTP_X_FORWARDED_FOR")
    num_proxies = settings.REST_FRAMEWORK.get("NUM_PROXIES")
    candidate = remote
    if num_proxies is not None and xff:
        if num_proxies == 0:
            candidate = remote
        else:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                candidate = parts[-min(num_proxies, len(parts))]
    try:
        return str(ipaddress.ip_address(candidate)) if candidate else None
    except ValueError:
        return None


def _label(user):
    if user is None or not getattr(user, "is_authenticated", False):
        return ""
    return (user.email or user.username or f"user {user.pk}")[:254]


def _clean(details):
    out = {}
    for k, v in (details or {}).items():
        if k.lower() in SECRET_KEYS:
            continue
        if isinstance(v, str):
            v = v[:300]
        elif not isinstance(v, (int, float, bool, type(None), list, dict)):
            v = str(v)[:300]
        out[k] = v
    return out


def audit(request, action, *, user=None, target="", success=True, **details):
    """Record one event. `user` overrides request.user (e.g. at sign-in, before auth)."""
    from .models import AuditLog  # avoid import cycles with models

    actor = user if user is not None else getattr(request, "user", None)
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None
    entry = {
        "actor": actor if actor is not None and actor.pk else None,
        "actor_label": _label(actor) or str(details.pop("identifier", ""))[:254],
        "action": action[:60],
        "target": str(target)[:255],
        "ip": client_ip(request),
        "user_agent": (request.META.get("HTTP_USER_AGENT", "") if request is not None else "")[:255],
        "success": success,
        "details": _clean(details),
    }
    logger.info("audit %s actor=%s target=%s ip=%s success=%s", entry["action"], entry["actor_label"] or "-",
                entry["target"] or "-", entry["ip"] or "-", success)
    try:
        with transaction.atomic():  # a savepoint, so a failed insert can't poison the caller's transaction
            AuditLog.objects.create(**entry)
    except Exception:  # an audit failure must not turn a good request into a 500
        logger.exception("Could not write audit log entry for %s", action)
