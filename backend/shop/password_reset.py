"""Forgotten-password reset by email.

1. POST /api/password-reset/ {"email"}: if a customer account has that email,
   it gets a one-time link. The answer is the same either way, so nobody can
   use this to find out who has an account.
2. POST /api/password-reset/confirm/ {"uid", "token", "new_password"}: sets
   the new password. The link stops working once used (Django's token is tied
   to the password hash and last sign-in) and after PASSWORD_RESET_TIMEOUT.

Limits: the IP limits come from DRF scopes "password_reset" and
"password_reset_confirm" (database cache, shared and kept across restarts).
On top of those, one email address gets at most RESET_EMAILS_PER_ADDRESS
emails an hour, so nobody can flood someone's inbox from many IPs.

Admins are not sent links: they sign in with Google only.
"""
import hashlib
import logging

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .audit import audit
from .models import CustomUser
from .permissions import is_shop_admin
from .security import clear_login_failures, login_failure_key, revoke_all_tokens

log = logging.getLogger(__name__)

RESET_EMAILS_PER_ADDRESS = 3
SENT = {"detail": "If an account uses that email, a reset link is on its way. Check your inbox and spam folder."}


class ResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class ResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    new_password = serializers.CharField(max_length=128, write_only=True, trim_whitespace=False)


def _address_key(email):
    return "pwreset-sent:" + hashlib.sha256(email.strip().lower().encode()).hexdigest()


def reset_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"


def send_reset_email(user):
    minutes = settings.PASSWORD_RESET_TIMEOUT // 60
    send_mail(
        subject="Reset your Shikhar Outdoor password",
        message=(
            f"Hi {user.first_name or 'there'},\n\n"
            "Someone asked to reset the password for your Shikhar Outdoor account.\n"
            f"Choose a new password here (the link works once, for {minutes} minutes):\n\n"
            f"{reset_link(user)}\n\n"
            "If this wasn't you, ignore this email. Your password stays the same.\n\n"
            "Shikhar Outdoor"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        key = _address_key(email)
        sent = cache.get(key, 0)
        user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
        if sent >= RESET_EMAILS_PER_ADDRESS:
            audit(request, "auth.password_reset_request", success=False, reason="address_limit")
            return Response(SENT)
        cache.set(key, sent + 1, 60 * 60)

        if user is None or is_shop_admin(user):
            audit(request, "auth.password_reset_request", success=False,
                  reason="admin" if user else "no_account")
            return Response(SENT)
        try:
            send_reset_email(user)
        except Exception:  # the mail server being down must not reveal that the account exists
            log.exception("Password reset email failed for user %s", user.pk)
            audit(request, "auth.password_reset_request", user=user, target=f"user:{user.pk}",
                  success=False, reason="email_failed")
            return Response(SENT)
        audit(request, "auth.password_reset_request", user=user, target=f"user:{user.pk}")
        return Response(SENT)


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset_confirm"

    def post(self, request):
        serializer = ResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        bad_link = Response({"detail": "This reset link is invalid or has expired. Ask for a new one.",
                             "code": "invalid_link"}, status=400)
        try:
            pk = int(force_str(urlsafe_base64_decode(data["uid"])))
        except (TypeError, ValueError, OverflowError, UnicodeDecodeError):
            return bad_link
        user = CustomUser.objects.filter(pk=pk, is_active=True).first()
        if user is None or is_shop_admin(user) or not default_token_generator.check_token(user, data["token"]):
            audit(request, "auth.password_reset", success=False, reason="invalid_link")
            return bad_link
        try:
            validate_password(data["new_password"], user=user)
        except DjangoValidationError as e:
            return Response({"new_password": list(e.messages)}, status=400)

        with transaction.atomic():
            user.set_password(data["new_password"])
            user.save(update_fields=["password"])  # also makes this link (and any older one) invalid
            revoke_all_tokens(user)                # signs every device out
        clear_login_failures(login_failure_key(user.email, user))
        audit(request, "auth.password_reset", user=user, target=f"user:{user.pk}")
        return Response({"detail": "Your password has been changed. Sign in with the new one."})
