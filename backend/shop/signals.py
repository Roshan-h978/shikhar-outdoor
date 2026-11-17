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


# ── Delete uploaded files along with the rows that own them ──
# Without this, deleting a product (which cascades to its photos) would leave
# the image bytes behind in storage forever.

from django.db.models.signals import post_delete  # noqa: E402

from .models import BlogPost, HeroImage, Look, ProductImage, UserProfile  # noqa: E402

FILE_FIELDS = {ProductImage: "image", HeroImage: "image", BlogPost: "cover", Look: "photo", UserProfile: "avatar"}


def _delete_file(sender, instance, **kwargs):
    field = getattr(instance, FILE_FIELDS[sender], None)
    if field and field.name:
        field.storage.delete(field.name)


for _model in FILE_FIELDS:
    post_delete.connect(_delete_file, sender=_model, dispatch_uid=f"delete-file-{_model.__name__}")


def _replace_file(sender, instance, **kwargs):
    """When a photo is swapped for a new one, drop the old file."""
    if not instance.pk:
        return
    old = sender.objects.filter(pk=instance.pk).only(FILE_FIELDS[sender]).first()
    old_file = getattr(old, FILE_FIELDS[sender], None) if old else None
    new_file = getattr(instance, FILE_FIELDS[sender], None)
    if old_file and old_file.name and old_file.name != getattr(new_file, "name", None):
        old_file.storage.delete(old_file.name)


from django.db.models.signals import pre_save  # noqa: E402

for _model in (BlogPost, Look, UserProfile):
    pre_save.connect(_replace_file, sender=_model, dispatch_uid=f"replace-file-{_model.__name__}")


@receiver(post_save, sender=LogEntry)
def on_admin_change(sender, instance, created, **kwargs):
    if not created:
        return
    audit(
        None, f"admin_site.{ACTIONS.get(instance.action_flag, 'other')}", user=instance.user,
        target=f"{instance.content_type.model if instance.content_type else '?'}:{instance.object_id} {instance.object_repr}",
        message=instance.get_change_message(),
    )
