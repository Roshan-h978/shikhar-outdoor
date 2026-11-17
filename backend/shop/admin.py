from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from .models import (
    AuditLog, Cart, CartItem, CustomUser, Look,
    Order, OrderItem, OrderStateError, Product, ProductImage, Review, Section, HeroImage, BlogPost, SubSection, Badge, Category, UserProfile,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "section", "price", "stock", "altitude_rating")
    list_filter = ("category", "section", "badge")
    search_fields = ("name",)
    list_editable = ("price", "stock")
    inlines = [ProductImageInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "name", "category", "price", "size", "color", "quantity")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "full_name", "phone", "city", "total", "status", "created_at")
    list_filter = ("status", "city")
    search_fields = ("order_number", "full_name", "phone", "user__email")
    list_editable = ("status",)
    inlines = [OrderItemInline]

    def save_model(self, request, obj, form, change):
        """Status edits follow the same rules as the API, so stock stays right."""
        if change and "status" in form.changed_data:
            previous = Order.objects.get(pk=obj.pk).status
            target, obj.status = obj.status, previous
            if previous == Order.CANCELLED:
                self.message_user(request, f"{obj.order_number}: a cancelled order can't be reopened.", messages.ERROR)
            elif target != Order.CANCELLED:
                obj.status = target
            else:
                super().save_model(request, obj, form, change)
                try:
                    obj.cancel()
                except OrderStateError as exc:
                    self.message_user(request, f"{obj.order_number}: {exc}", messages.ERROR)
                return
        super().save_model(request, obj, form, change)


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ("email", "username", "first_name", "last_name", "role", "is_staff", "date_joined")
    list_filter = ("role", "is_staff", "is_superuser", "is_active")
    search_fields = ("email", "username")
    fieldsets = UserAdmin.fieldsets + (("Shop", {"fields": ("role", "email_verified")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Shop", {"fields": ("email", "role")}),)

    def get_readonly_fields(self, request, obj=None):
        readonly = ("email_verified",)
        if not request.user.is_superuser:
            # Any of these would let a staff member promote themselves.
            readonly += ("is_superuser", "groups", "user_permissions")
        return readonly

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False  # otherwise staff could reset a superuser's password
        return super().has_change_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if change and "email" in form.changed_data:
            obj.email_verified = False  # Google hasn't proven the new address
        super().save_model(request, obj, form, change)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: an audit trail anyone could edit would prove nothing."""
    list_display = ("created_at", "action", "actor_label", "target", "ip", "success")
    list_filter = ("success", "action")
    search_fields = ("actor_label", "target", "ip", "action")
    date_hierarchy = "created_at"

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for model in (Look, HeroImage, BlogPost, Section, SubSection, Badge, Category, Review, UserProfile, Cart, CartItem):
    admin.site.register(model)


# The Django admin sign-in also asks for the authenticator code.
from .admin_login import TwoStepAdminLoginForm  # noqa: E402

admin.site.login_form = TwoStepAdminLoginForm
admin.site.login_template = "admin/login.html"
