"""Django admin sign-in with the same two-step rule as the shop admin."""
from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError

from . import mfa
from .audit import audit


class TwoStepAdminLoginForm(AdminAuthenticationForm):
    otp_token = forms.CharField(
        label="Authenticator code", required=False, max_length=20,
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}),
    )

    def clean(self):
        cleaned = super().clean()  # username and password, plus the staff check
        user = self.get_user()
        if user is None:
            return cleaned
        if user.mfa_enabled:
            if cache.get(f"mfa-fail:{user.pk}", 0) >= mfa.MAX_FAILURES:
                raise ValidationError("Too many wrong codes. Try again in 15 minutes.", code="mfa_locked")
            if mfa.check_code(user, cleaned.get("otp_token")) is None:
                mfa.record_failure(user)
                audit(self.request, "admin_site.mfa", user=user, success=False)
                raise ValidationError("Enter the 6-digit code from your authenticator app (or a recovery code).", code="bad_code")
            mfa.clear_failures(user)
        elif mfa.mfa_required_for(user):
            raise ValidationError(
                "This page needs an authenticator app. Use the shop admin (Sign in with Google) instead, "
                "or turn on the authenticator in Admin > Security.", code="mfa_setup_required")
        return cleaned
