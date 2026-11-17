from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission, SAFE_METHODS


def is_shop_admin(user):
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser or getattr(user, "role", "") == "admin"))


def session_passed_mfa(request):
    """True when the login token came from a sign-in that passed the authenticator code."""
    auth = getattr(request, "auth", None)
    try:
        return bool(auth and auth.get("mfa"))
    except AttributeError:
        return False


def admin_mfa_problem(request):
    """Why this admin session may not use admin features yet, or None if it may.

    A strong admin session is one that signed in with Google (Google's own 2-Step
    Verification sends the code to the admin's phone) or with the optional
    authenticator code. When REQUIRE_ADMIN_MFA is on (the default in production),
    admin features need a strong session; a password alone is never enough.
    """
    from .mfa import mfa_required_for
    user = request.user
    if user.mfa_enabled and not session_passed_mfa(request):
        return {"detail": "Sign in again with your authenticator code.", "code": "mfa_required"}
    if mfa_required_for(user) and not session_passed_mfa(request):
        return {"detail": "Admins sign in with Google. Sign out, then use 'Sign in with Google'.", "code": "google_required"}
    return None


def is_verified_admin(request):
    """An admin whose session passes the two-step rules. Safe for read-only checks too."""
    return is_shop_admin(request.user) and admin_mfa_problem(request) is None


class IsShopAdmin(BasePermission):
    """Only shop admins (role=admin, staff or superuser) whose session passed two-step."""
    message = "Admin access required."

    def has_permission(self, request, view):
        if not is_shop_admin(request.user):
            return False
        problem = admin_mfa_problem(request)
        if problem:
            raise PermissionDenied(problem)
        return True


class ReadOnlyOrShopAdmin(BasePermission):
    """Anyone can read; only verified shop admins can write."""
    message = "Admin access required."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return IsShopAdmin().has_permission(request, view)
