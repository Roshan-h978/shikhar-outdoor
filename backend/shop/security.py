"""Security helpers shared by the views and serializers."""
import hashlib
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

# ── Tokens ────────────────────────────────────────────────

def revoke_all_tokens(user):
    """Blacklist every refresh token the user holds.

    Access tokens are stateless, so they are revoked separately: SIMPLE_JWT's
    CHECK_REVOKE_TOKEN rejects them as soon as the password hash changes.
    """
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=t) for t in OutstandingToken.objects.filter(user=user)],
        ignore_conflicts=True,
    )


# ── Per-account login lockout ─────────────────────────────

LOGIN_LOCKOUT_ATTEMPTS = 10
LOGIN_LOCKOUT_SECONDS = 15 * 60


class AccountLocked(APIException):
    status_code = 429
    default_code = "account_locked"
    wait = LOGIN_LOCKOUT_SECONDS  # DRF sends this as Retry-After

    def __init__(self):
        super().__init__({
            "detail": "Too many failed sign-in attempts. Try again in 15 minutes.",
            "code": self.default_code,
        })


def login_failure_key(identifier, user):
    """Unknown names lock exactly like real accounts, so a lockout reveals nothing."""
    if user is not None:
        return f"login-fail:user:{user.pk}"
    digest = hashlib.sha256(identifier.strip().lower().encode()).hexdigest()
    return f"login-fail:name:{digest}"


def is_locked_out(key):
    return cache.get(key, 0) >= LOGIN_LOCKOUT_ATTEMPTS


def record_login_failure(key):
    # Not cache.incr(): on the database cache it would reset the timeout to the default.
    cache.set(key, cache.get(key, 0) + 1, LOGIN_LOCKOUT_SECONDS)


def clear_login_failures(key):
    cache.delete(key)


class LockoutModelBackend(ModelBackend):
    """ModelBackend with the same per-account lockout as the API login.

    Covers the Django admin sign-in page, which DRF throttles never see. The
    counter is shared with the API, so switching login pages doesn't reset it.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        UserModel = get_user_model()
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)
        if username is None or password is None:
            return None
        user = UserModel._default_manager.filter(**{UserModel.USERNAME_FIELD: username}).first()
        key = login_failure_key(username, user)
        if is_locked_out(key):
            raise PermissionDenied("Too many failed sign-in attempts.")  # authenticate() turns this into a failure
        result = super().authenticate(request, username=username, password=password, **kwargs)
        if result is None:
            record_login_failure(key)
        else:
            clear_login_failures(key)
        return result


# ── Image uploads ─────────────────────────────────────────

MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def clean_image(upload):
    """Check an upload really is a small JPEG, PNG or WebP, and rename it.

    The browser's content type and filename are ignored: the format comes from
    the file's own bytes, and the stored name and extension are generated here.
    """
    if upload.size > MAX_IMAGE_BYTES:
        raise ValidationError("Images must be 5 MB or smaller.")
    try:
        upload.seek(0)
        with Image.open(upload, formats=tuple(IMAGE_EXTENSIONS)) as image:
            real_format = image.format
            image.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise ValidationError("Use a JPG, PNG or WebP image.")
    finally:
        upload.seek(0)
    upload.name = f"{uuid.uuid4().hex}.{IMAGE_EXTENSIONS[real_format]}"
    return upload
