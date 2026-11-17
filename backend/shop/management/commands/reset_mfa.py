"""Emergency: turn off two-step sign-in for one account (lost phone and recovery codes).

    python manage.py reset_mfa admin@example.com

Every session of that account is signed out. With REQUIRE_ADMIN_MFA on, the admin
is asked to set two-step up again right after the next sign-in.
"""
from django.core.management.base import BaseCommand, CommandError

from shop import mfa
from shop.audit import audit
from shop.models import CustomUser
from shop.security import revoke_all_tokens


class Command(BaseCommand):
    help = "Turn off two-step sign-in for an account that lost its authenticator."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, email, **options):
        user = CustomUser.objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError(f"No account with the email {email}.")
        mfa.turn_off(user)
        mfa.clear_failures(user)
        revoke_all_tokens(user)
        audit(None, "account.mfa_reset_by_command", user=user, target=f"user:{user.pk}")
        self.stdout.write(self.style.SUCCESS(f"Two-step sign-in is off for {user.email}. They must set it up again."))
