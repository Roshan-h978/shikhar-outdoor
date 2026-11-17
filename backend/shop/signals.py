"""Audit the Django admin site's sign-ins and changes.

The API never calls django.contrib.auth.login/authenticate, so these only fire for
the /admin/ pages. API events are recorded in the views themselves.
"""
from django.contrib.admin.models import LogEntry
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_save
from django.dispatch import receiver

from .audit import audit


@receiver(user_logged_in)
def on_admin_login(sender, request, user, **kwargs):
    audit(request, "admin_site.login", user=user)


@receiver(user_logged_out)
def on_admin_logout(sender, request, user, **kwargs):
    if user is not None:
        audit(request, "admin_site.logout", user=user)


@receiver(user_login_failed)
def on_admin_login_failed(sender, credentials, request=None, **kwargs):
    # Django has already masked the password in `credentials`.
    audit(request, "admin_site.login", success=False, identifier=credentials.get("username", ""))


ACTIONS = {1: "add", 2: "change", 3: "delete"}


@receiver(post_save, sender=LogEntry)
def on_admin_change(sender, instance, created, **kwargs):
    if not created:
        return
    audit(
        None, f"admin_site.{ACTIONS.get(instance.action_flag, 'other')}", user=instance.user,
        target=f"{instance.content_type.model if instance.content_type else '?'}:{instance.object_id} {instance.object_repr}",
        message=instance.get_change_message(),
    )
