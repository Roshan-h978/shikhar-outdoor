from rest_framework.permissions import BasePermission, SAFE_METHODS


def is_shop_admin(user):
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser or getattr(user, "role", "") == "admin"))


class IsShopAdmin(BasePermission):
    """Only shop admins (role=admin, staff or superuser)."""
    message = "Admin access required."

    def has_permission(self, request, view):
        return is_shop_admin(request.user)


class ReadOnlyOrShopAdmin(BasePermission):
    """Anyone can read; only shop admins can write."""
    message = "Admin access required."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or is_shop_admin(request.user)
