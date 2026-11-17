import secrets
from typing import ClassVar

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.db.models import F, Q
from django.db.models.functions import Lower


class CustomUser(AbstractUser):
    ROLE_CHOICES: ClassVar[list[tuple[str, str]]] = [('user', 'User'), ('admin', 'Admin')]
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="user")
    # True once Google has proven this person owns the address. Registering with a
    # password proves nothing, so those accounts stay False until a Google sign-in.
    email_verified = models.BooleanField(default=False)
    # Two-step sign-in (authenticator app). Empty secret = not set up.
    totp_secret    = models.CharField(max_length=64, blank=True, default="")
    totp_pending   = models.CharField(max_length=64, blank=True, default="")  # set up but not yet confirmed
    totp_last_step = models.BigIntegerField(default=0)  # newest code used; stops a code being replayed
    recovery_codes = models.JSONField(default=list, blank=True)  # SHA-256 hashes, each usable once

    @property
    def mfa_enabled(self):
        return bool(self.totp_secret)

    class Meta(AbstractUser.Meta):
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # Blank is allowed more than once: createsuperuser can leave email empty.
            models.UniqueConstraint(Lower("email"), condition=~Q(email=""), name="shop_user_email_ci_unique"),
        ]

    def __str__(self):
        return self.username


class Category(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name

class UserProfile(models.Model):
    user         = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='profile')
    phone        = models.CharField(max_length=30,  blank=True, default="")
    bio          = models.TextField(blank=True,      default="", max_length=1000)
    avatar       = models.ImageField(upload_to='avatars/', null=True, blank=True)
    address_line = models.CharField(max_length=255, blank=True, default="")
    city         = models.CharField(max_length=100, blank=True, default="")
    state        = models.CharField(max_length=100, blank=True, default="")
    postal_code  = models.CharField(max_length=20,  blank=True, default="")
    country      = models.CharField(max_length=100, blank=True, default="")
    location     = models.CharField(max_length=200, blank=True, default="")

    def __str__(self):
        return f"Profile of {self.user.username}"

class Section(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name

class SubSection(models.Model):
    section     = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='sub_sections')
    name        = models.CharField(max_length=255)
    description = models.CharField(max_length=255, blank=True, default="")
    order       = models.PositiveIntegerField(default=0)

    class Meta:
        ordering: ClassVar[list[str]] = ['order', 'name']

    def __str__(self):
        return f"{self.section.name} → {self.name}"


class Badge(models.Model):
    name = models.CharField(max_length=255)

    def __str__(self):
        return self.name


# Sizes the shop offers when a product lists none. Keep in step with DEFAULT_SIZES
# in frontend/src/api/normalize.js, which shows these same choices to customers.
DEFAULT_SIZES = {"Pants": ["28", "30", "32", "34", "36"], "Accessories": ["One size"]}
FALLBACK_SIZES = ["S", "M", "L", "XL"]


class Product(models.Model):
    name     = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="", max_length=5000)
    category = models.ForeignKey(Category, related_name='products', on_delete=models.SET_NULL, null=True, blank=True)
    section  = models.ForeignKey(Section,  related_name='products', on_delete=models.CASCADE)
    sub_section = models.ForeignKey(SubSection, related_name='products', on_delete=models.SET_NULL, null=True, blank=True)
    badge    = models.ForeignKey(Badge,    related_name='products', on_delete=models.SET_NULL, null=True, blank=True)
    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price    = models.DecimalField(max_digits=10, decimal_places=2)
    stock    = models.PositiveIntegerField(default=0)
    # Highest altitude (metres) the piece was tested at; drives "shop by altitude".
    altitude_rating = models.PositiveIntegerField(default=0)
    sizes    = models.CharField(max_length=120, blank=True, default="", help_text="Comma separated, e.g. S,M,L,XL")
    colors   = models.CharField(max_length=200, blank=True, default="", help_text="Comma separated colour names")
    features = models.TextField(blank=True, default="", max_length=5000, help_text="One detail per line")
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['-id']

    def __str__(self):
        return self.name

    def size_options(self):
        listed = [s.strip() for s in self.sizes.split(",") if s.strip()]
        return listed or DEFAULT_SIZES.get(self.section.name, FALLBACK_SIZES)

    def match_color(self, value):
        """The product's own spelling of a colour, or None if it isn't offered."""
        wanted = value.strip().lower()
        for color in self.colors.split(","):
            if color.strip().lower() == wanted:
                return color.strip()
        return None



class ProductImage(models.Model):
    product = models.ForeignKey(
        'Product',
        related_name='images',
        on_delete=models.CASCADE
    )
    image = models.ImageField(upload_to='products/')
    is_primary = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering: ClassVar[list[str]] = ['order']

    def __str__(self):
        return f"Image for {self.product.name}"


class Review(models.Model):
    product    = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user       = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='reviews')
    author     = models.CharField(max_length=100)
    rating     = models.PositiveSmallIntegerField()
    text       = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['-created_at']
        unique_together = ('product', 'user')

    def __str__(self):
        return f"{self.author} on {self.product.name}"

class Cart(models.Model):
    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name='cart'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart of {self.user.username}"


class CartItem(models.Model):
    cart    = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    # As long as Product.sizes and Product.colors, so any listed option fits.
    size    = models.CharField(max_length=120)
    color   = models.CharField(max_length=200, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = ('cart', 'product', 'size', 'color')

    def __str__(self):
        return f"{self.quantity}x {self.product.name} ({self.size})"


class OrderStateError(Exception):
    """The order's current status doesn't allow the requested change."""


class Order(models.Model):
    DELIVERED = 'Delivered'
    CANCELLED = 'Cancelled'
    CLOSED_STATUSES = (DELIVERED, CANCELLED)

    STATUS_CHOICES: ClassVar[list[tuple[str, str]]] = [
        ('Order Placed',     'Order Placed'),
        ('Confirmed',        'Confirmed'),
        ('Packed',           'Packed'),
        ('Out for Delivery', 'Out for Delivery'),
        ('Delivered',        'Delivered'),
        ('Cancelled',        'Cancelled'),
    ]

    user           = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    order_number   = models.CharField(max_length=20, unique=True)
    status         = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Order Placed')
    subtotal       = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_fee   = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total          = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at     = models.DateTimeField(auto_now_add=True)
    estimated_delivery = models.DateField()

    # Delivery details captured at checkout
    full_name      = models.CharField(max_length=120, blank=True, default="")
    phone          = models.CharField(max_length=30, blank=True, default="")
    address        = models.CharField(max_length=255, blank=True, default="")
    city           = models.CharField(max_length=100, blank=True, default="")
    note           = models.CharField(max_length=300, blank=True, default="")
    payment_method = models.CharField(max_length=40, default="Cash on delivery")

    class Meta:
        ordering: ClassVar[list[str]] = ['-created_at']

    def __str__(self):
        # The account can be gone: orders outlive a deleted customer.
        buyer = self.user.username if self.user else self.full_name or "deleted customer"
        return f"Order {self.order_number} by {buyer}"

    def cancel(self):
        """Cancel the order and put its stock back, exactly once."""
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=self.pk)
            if order.status == self.DELIVERED:
                raise OrderStateError("A delivered order can't be cancelled.")
            if order.status != self.CANCELLED:
                for item in order.items.exclude(product=None):
                    Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)
                order.status = self.CANCELLED
                order.save(update_fields=["status"])
        self.status = self.CANCELLED


class OrderItem(models.Model):
    order    = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product  = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    name     = models.CharField(max_length=255)   # snapshot name at time of order
    category = models.CharField(max_length=100, blank=True)
    price    = models.DecimalField(max_digits=10, decimal_places=2)
    size     = models.CharField(max_length=120)
    color    = models.CharField(max_length=200, blank=True, default="")
    quantity = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.quantity}x {self.name}"


class HeroImage(models.Model):
    """One picture in the slider at the top of the home page, oldest first."""
    image      = models.ImageField(upload_to='site/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['created_at', 'id']

    def __str__(self):
        return self.image.name


class BlogPost(models.Model):
    """A journal story. Only published ones show on the website."""
    title      = models.CharField(max_length=160)
    slug       = models.SlugField(max_length=180, unique=True)
    excerpt    = models.CharField(max_length=300, blank=True, default="")
    content    = models.TextField(max_length=50000)
    cover      = models.ImageField(upload_to='blog/', blank=True, null=True)
    published  = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['-created_at', '-id']

    def __str__(self):
        return self.title


def new_support_token():
    return secrets.token_urlsafe(32)


class SupportThread(models.Model):
    """A customer's conversation with the shop. The token is the guest's only key to it."""
    token      = models.CharField(max_length=64, unique=True, default=new_support_token, editable=False)
    user       = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="support_threads")
    name       = models.CharField(max_length=80)
    contact    = models.CharField(max_length=120)
    unread     = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['-updated_at', '-id']

    def __str__(self):
        return f"{self.name} ({self.contact})"


class SupportMessage(models.Model):
    thread     = models.ForeignKey(SupportThread, on_delete=models.CASCADE, related_name="messages")
    from_admin = models.BooleanField(default=False)
    text       = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['created_at', 'id']


class StoredFile(models.Model):
    """An uploaded file kept in the database (see shop/storage.py)."""
    name         = models.CharField(max_length=255, unique=True)
    content      = models.BinaryField()
    content_type = models.CharField(max_length=100)
    size         = models.PositiveIntegerField()
    created_at   = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class AuditLog(models.Model):
    """An append-only record of sign-ins and admin changes. Never edited through the app."""
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    # Kept as text too, so the record survives the account being deleted.
    actor      = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_label = models.CharField(max_length=254, blank=True, default="")
    action     = models.CharField(max_length=60, db_index=True)
    target     = models.CharField(max_length=255, blank=True, default="")
    ip         = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    success    = models.BooleanField(default=True)
    details    = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['-created_at', '-id']

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action} by {self.actor_label or 'anonymous'}"


class Look(models.Model):
    """A "shop the look" outfit: a photo (optional) and a list of product pieces."""
    title      = models.CharField(max_length=120)
    intro      = models.CharField(max_length=255, blank=True, default="")
    photo      = models.ImageField(upload_to='looks/', null=True, blank=True)
    # [{"product_id": 1, "color": "Snow"}, ...]
    pieces     = models.JSONField(default=list, blank=True)
    order      = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ['order', '-created_at']

    def __str__(self):
        return self.title
