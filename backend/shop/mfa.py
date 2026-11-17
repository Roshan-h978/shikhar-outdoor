"""Two-step sign-in with an authenticator app (TOTP, RFC 6238) plus one-time recovery codes.

Flow:
  1. Password or Google proves the first factor. If the account has two-step on,
     the API answers with a short-lived signed `mfa_token` instead of login tokens.
  2. POST /api/login/mfa/ with that token and a 6-digit code (or a recovery code)
     returns the login tokens, marked with the claim `mfa: true`.
  3. Admin endpoints only accept tokens carrying that claim (see permissions.py).
"""
import base64
import hashlib
import hmac
import io
import secrets
import time

import pyotp
import segno
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.tokens import RefreshToken

ISSUER = "Shikhar Outdoor"
CHALLENGE_SALT = "shop.mfa.challenge"
CHALLENGE_SECONDS = 5 * 60
MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60
RECOVERY_CODE_COUNT = 8


class TooManyCodes(APIException):
    status_code = 429
    default_code = "mfa_locked"
    wait = LOCK_SECONDS

    def __init__(self):
        super().__init__({"detail": "Too many wrong codes. Try again in 15 minutes.", "code": self.default_code})


def mfa_required_for(user):
    """Admins must use two-step when REQUIRE_ADMIN_MFA is on (the default in production)."""
    from .permissions import is_shop_admin
    return bool(getattr(settings, "REQUIRE_ADMIN_MFA", False) and is_shop_admin(user))


# ── codes ─────────────────────────────────────────────────

def _digits(code):
    return "".join(ch for ch in str(code or "") if ch.isdigit())


def verify_totp(user, code, secret=None):
    """Accept the current code or its neighbours (clock drift), never one already used."""
    code = _digits(code)
    secret = secret or user.totp_secret
    if len(code) != 6 or not secret:
        return False
    totp = pyotp.TOTP(secret)
    now_step = int(time.time()) // 30
    for step in (now_step - 1, now_step, now_step + 1):
        if hmac.compare_digest(totp.at(step * 30), code) and step > user.totp_last_step:
            with transaction.atomic():
                # Re-read under a lock so two requests can't both spend the same code.
                fresh = type(user).objects.select_for_update().get(pk=user.pk)
                if step <= fresh.totp_last_step:
                    return False
                fresh.totp_last_step = step
                fresh.save(update_fields=["totp_last_step"])
            user.totp_last_step = step
            return True
    return False


def _hash_code(code):
    clean = "".join(ch for ch in str(code or "").upper() if ch.isalnum())
    return hashlib.sha256(f"{settings.SECRET_KEY}:{clean}".encode()).hexdigest()


def new_recovery_codes():
    """Plain codes to show once, and their hashes to store."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I mix-ups
    plain = ["".join(secrets.choice(alphabet) for _ in range(10)) for _ in range(RECOVERY_CODE_COUNT)]
    plain = [f"{c[:5]}-{c[5:]}" for c in plain]
    return plain, [_hash_code(c) for c in plain]


def use_recovery_code(user, code):
    target = _hash_code(code)
    with transaction.atomic():
        fresh = type(user).objects.select_for_update().get(pk=user.pk)
        for stored in fresh.recovery_codes:
            if hmac.compare_digest(stored, target):
                fresh.recovery_codes = [c for c in fresh.recovery_codes if c != stored]
                fresh.save(update_fields=["recovery_codes"])
                user.recovery_codes = fresh.recovery_codes
                return True
    return False


def check_code(user, code):
    """A 6-digit authenticator code or a recovery code. Returns 'totp', 'recovery' or None."""
    text = "".join(str(code or "").split())
    if text.isdigit():  # "123456" or "123 456": an authenticator code
        return "totp" if verify_totp(user, text) else None
    # Anything with letters is a recovery code (they can contain digits too).
    return "recovery" if use_recovery_code(user, text) else None


# ── failure lockout ───────────────────────────────────────

def _fail_key(user):
    return f"mfa-fail:{user.pk}"


def ensure_not_locked(user):
    if cache.get(_fail_key(user), 0) >= MAX_FAILURES:
        raise TooManyCodes()


def record_failure(user):
    key = _fail_key(user)
    cache.set(key, cache.get(key, 0) + 1, LOCK_SECONDS)


def clear_failures(user):
    cache.delete(_fail_key(user))


# ── sign-in challenge ─────────────────────────────────────

def _password_tag(user):
    # Changing or removing the password kills challenges issued before it.
    return hashlib.sha256(user.password.encode()).hexdigest()[:16]


def challenge_for(user, method):
    return signing.dumps({"u": user.pk, "m": method, "p": _password_tag(user)}, salt=CHALLENGE_SALT)


def user_from_challenge(token):
    from .models import CustomUser
    if not isinstance(token, str) or len(token) > 1000:
        return None, None
    try:
        data = signing.loads(token, salt=CHALLENGE_SALT, max_age=CHALLENGE_SECONDS)
    except signing.BadSignature:
        return None, None
    user = CustomUser.objects.filter(pk=data.get("u"), is_active=True).first()
    if user is None or not user.mfa_enabled or data.get("p") != _password_tag(user):
        return None, None
    return user, data.get("m")


# ── setup ─────────────────────────────────────────────────

def start_setup(user):
    secret = pyotp.random_base32()
    user.totp_pending = secret
    user.save(update_fields=["totp_pending"])
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email or user.username, issuer_name=ISSUER)
    out = io.BytesIO()
    segno.make(uri, error="m").save(out, kind="svg", scale=5, border=2, dark="#0b0f12", light="#ffffff", xmldecl=False, svgns=True)
    qr = "data:image/svg+xml;base64," + base64.b64encode(out.getvalue()).decode()
    return {"secret": secret, "otpauth_uri": uri, "qr": qr}


def finish_setup(user, code):
    """Confirm the pending secret with a code from the app. Returns plain recovery codes or None."""
    if not user.totp_pending or not verify_totp(user, code, secret=user.totp_pending):
        return None
    plain, hashes = new_recovery_codes()
    user.totp_secret, user.totp_pending, user.recovery_codes = user.totp_pending, "", hashes
    user.save(update_fields=["totp_secret", "totp_pending", "recovery_codes"])
    return plain


def turn_off(user):
    user.totp_secret = user.totp_pending = ""
    user.recovery_codes = []
    user.totp_last_step = 0
    user.save(update_fields=["totp_secret", "totp_pending", "recovery_codes", "totp_last_step"])


def tokens(user, mfa):
    refresh = RefreshToken.for_user(user)
    if mfa:
        refresh["mfa"] = True  # copied into every access token made from this refresh token
    return refresh
