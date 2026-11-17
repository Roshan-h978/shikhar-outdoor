# shikharOutdoor\shop\serializers.py
from rest_framework import serializers
from .models import (
    BlogPost, Cart, CartItem, CustomUser, Look, Order, OrderItem, Product, ProductImage,
    Review, Section, Badge, Category, SubSection, UserProfile,
)
import re
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from .security import (
    AccountLocked, clean_image, clear_login_failures, is_locked_out,
    login_failure_key, record_login_failure,
)


class UserSerializer(serializers.ModelSerializer):
    mfa_enabled = serializers.BooleanField(read_only=True)
    mfa_required = serializers.SerializerMethodField()
    session_verified = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "is_staff",
            "is_superuser",
            "date_joined",
            "mfa_enabled",
            "mfa_required",
            "session_verified",
        )
        read_only_fields = ("date_joined",)

    def get_mfa_required(self, obj):
        from .mfa import mfa_required_for
        return mfa_required_for(obj)

    def get_session_verified(self, obj):
        """Whether the session reading this signed in with Google or the authenticator code."""
        from .permissions import session_passed_mfa
        request = self.context.get("request")
        if request is None or getattr(request.user, "pk", None) != obj.pk:
            return None
        return session_passed_mfa(request)


class BlogPostSerializer(serializers.ModelSerializer):
    cover = serializers.ImageField(read_only=True)

    class Meta:
        model = BlogPost
        fields = ("id", "title", "slug", "excerpt", "content", "cover", "published", "created_at", "updated_at")
        read_only_fields = ("slug", "created_at", "updated_at")


class UserProfileSerializer(serializers.ModelSerializer):
    avatar = serializers.ImageField(required=False, allow_null=True)

    def validate_avatar(self, value):
        return clean_image(value) if value else value

    class Meta:
        model  = UserProfile
        fields = (
            "phone", "bio", "avatar",
            "address_line", "city", "state",
            "postal_code", "country", "location",
        )

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        request = self.context.get("request")
        if instance.avatar and request:
            rep["avatar"] = request.build_absolute_uri(instance.avatar.url)
        else:
            rep["avatar"] = instance.avatar.url if instance.avatar else None
        return rep


# FIX: Only one ChangePasswordSerializer — uses Django's validate_password for strength checks
class ChangePasswordSerializer(serializers.Serializer):
    old_password     = serializers.CharField(write_only=True)
    new_password     = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "New passwords do not match."})

        user = self.context["request"].user
        validate_password(attrs["new_password"], user=user)
        return attrs


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)

    class Meta:
        model = CustomUser
        # username is intentionally excluded from fields since it is auto-generated from email
        fields = ("email", "password", "first_name", "last_name")

    def validate_email(self, value):
        if CustomUser.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value.lower()

    def validate(self, attrs):
        # An unsaved user, so the similarity check can compare against name and email.
        candidate = CustomUser(
            username=attrs["email"].split("@")[0],
            email=attrs["email"],
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages})
        return attrs

    def create(self, validated_data):
        base = re.sub(r'[^\w.@+-]', '', validated_data["email"].split("@")[0].replace(" ", "_")).strip("_") \
               or validated_data["email"].split("@")[0]

        username = base
        counter = 1
        while CustomUser.objects.filter(username=username).exists():
            username = f"{base}{counter}"
            counter += 1

        try:
            with transaction.atomic():
                return CustomUser.objects.create_user(
                    username=username,
                    email=validated_data["email"],
                    password=validated_data["password"],
                    first_name=validated_data.get("first_name", "").strip(),
                    last_name=validated_data.get("last_name", "").strip(),
                )
        except IntegrityError:  # lost a race with an identical registration
            raise serializers.ValidationError({"email": ["An account with this email already exists."]})


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128)

    def validate(self, data):
        email_or_username = data["username"]
        password = data["password"]

        user = (
            CustomUser.objects.filter(email__iexact=email_or_username).first()
            or CustomUser.objects.filter(username=email_or_username).first()
        )

        lockout_key = login_failure_key(email_or_username, user)
        if is_locked_out(lockout_key):
            raise AccountLocked()

        if user is None:
            make_password(password)  # same hashing cost, so timing doesn't reveal unknown users
            record_login_failure(lockout_key)
            raise serializers.ValidationError("Invalid credentials")

        if not user.check_password(password):
            record_login_failure(lockout_key)
            raise serializers.ValidationError("Invalid credentials")

        clear_login_failures(lockout_key)

        if not user.is_active:
            raise serializers.ValidationError("User is inactive")

        data["user"] = user
        return data


class GoogleAuthSerializer(serializers.Serializer):
    token = serializers.CharField()


class SafeTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except get_user_model().DoesNotExist:  # the account was deleted after the token was issued
            raise InvalidToken("Token is invalid.")


class ProductImageSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ("id", "image", "is_primary", "order")

    def get_image(self, obj):
        request = self.context.get("request")
        if obj.image and request:
            return request.build_absolute_uri(obj.image.url)
        return obj.image.url if obj.image else None


class ProductSerializer(serializers.ModelSerializer):
    category    = serializers.CharField(source='category.name', allow_null=True, required=False, max_length=255)
    section     = serializers.CharField(source='section.name', max_length=255)
    sub_section = serializers.CharField(source='sub_section.name', allow_null=True, required=False, max_length=255)
    badge       = serializers.CharField(source='badge.name', allow_null=True, required=False, max_length=255)
    images      = ProductImageSerializer(many=True, read_only=True)
    description = serializers.CharField(allow_blank=True, required=False, default="", max_length=5000)

    class Meta:
        model  = Product
        fields = (
            "id", "name", "description", "category", "section", "sub_section",
            "badge", "original_price", "price", "stock", "images",
            "altitude_rating", "sizes", "colors", "features",
        )

    def validate_price(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("Price must be above zero.")
        return value

    def validate(self, attrs):
        price = attrs.get("price", getattr(self.instance, "price", None))
        original = attrs.get("original_price", getattr(self.instance, "original_price", None))
        if original is not None and price is not None and original <= price:
            raise serializers.ValidationError({"original_price": "Original price must be higher than the selling price."})
        return attrs

    LABELS = {Category: "category", Section: "type", Badge: "badge"}

    def _get_or_create_related(self, model, name):
        """Categories and types come from the admin's list; only badges are free text."""
        if not name:
            return None
        if model is Badge:
            obj = Badge.objects.filter(name__iexact=name).first()
            return obj or Badge.objects.create(name=name)
        obj = model.objects.filter(name__iexact=name.strip()).first()
        if obj is None:
            field = "section" if model is Section else "category"
            raise serializers.ValidationError({field: [f'There is no {self.LABELS[model]} called "{name}". Add it under Categories first.']})
        return obj

    def _extract_name(self, value):
        """Value arrives as dict {'name': '...'} from source mapping, or plain string."""
        if isinstance(value, dict):
            return value.get('name') or None
        return value or None

    def create(self, validated_data):
        category_raw    = validated_data.pop('category',    None)
        section_raw     = validated_data.pop('section',     {})
        sub_section_raw = validated_data.pop('sub_section', None)
        badge_raw       = validated_data.pop('badge',       None)

        category_name    = self._extract_name(category_raw)
        section_name     = self._extract_name(section_raw)
        sub_section_name = self._extract_name(sub_section_raw)
        badge_name       = self._extract_name(badge_raw)

        section = self._get_or_create_related(Section, section_name)

        sub_section = None
        if sub_section_name and section:
            sub_section = section.sub_sections.filter(name__iexact=sub_section_name.strip()).first()
            if sub_section is None:
                raise serializers.ValidationError({"sub_section": [f'{section.name} has no sub-type called "{sub_section_name}".']})

        return Product.objects.create(
            category=self._get_or_create_related(Category, category_name),
            section=section,
            sub_section=sub_section,
            badge=self._get_or_create_related(Badge, badge_name),
            **validated_data,
        )

    def update(self, instance, validated_data):
        category_raw    = validated_data.pop('category',    None)
        section_raw     = validated_data.pop('section',     None)
        validated_data.pop('sub_section', None)
        badge_raw       = validated_data.pop('badge',       None)

        category_name = self._extract_name(category_raw)
        section_name  = self._extract_name(section_raw)
        badge_name    = self._extract_name(badge_raw)

        if category_name is not None:
            instance.category = self._get_or_create_related(Category, category_name)
        if section_name is not None:
            instance.section = self._get_or_create_related(Section, section_name)
            if instance.sub_section_id and instance.sub_section.section_id != instance.section.pk:
                instance.sub_section = None  # the old sub-type belongs to the old type
        if 'badge' in self.initial_data:
            instance.badge = self._get_or_create_related(Badge, badge_name) if badge_name else None

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class ReviewSerializer(serializers.ModelSerializer):
    date = serializers.SerializerMethodField()

    class Meta:
        model  = Review
        fields = ('id', 'author', 'rating', 'text', 'date')
        read_only_fields = ('id', 'author')

    def get_date(self, obj):
        return obj.created_at.strftime('%b %Y')

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value


class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomUser
        fields = ("username", "first_name", "last_name", "email")
        # Email is the identity Google login links to, and there is no way to verify a new one.
        read_only_fields = ("email",)

    def validate_username(self, value):
        user = self.instance
        if CustomUser.objects.filter(username=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("This username is already taken.")
        return value


class UserListSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomUser
        fields = ("id", "username", "first_name", "last_name", "email", "role", "is_staff", "is_superuser", "date_joined")


class CartItemSerializer(serializers.ModelSerializer):
    product_id       = serializers.IntegerField(source='product.id', read_only=True)
    product_name     = serializers.CharField(source='product.name', read_only=True)
    product_category = serializers.CharField(source='product.category.name', read_only=True)
    price            = serializers.DecimalField(source='product.price', max_digits=10, decimal_places=2, read_only=True)
    image            = serializers.SerializerMethodField()

    class Meta:
        model  = CartItem
        fields = ('id', 'product_id', 'product_name', 'product_category', 'price', 'size', 'color', 'quantity', 'image')

    def get_image(self, obj):
        request = self.context.get('request')
        images = obj.product.images.all()
        primary = images.filter(is_primary=True).first() or images.first()
        if primary and request:
            return request.build_absolute_uri(primary.image.url)
        return None


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)

    class Meta:
        model  = Cart
        fields = ('id', 'items', 'updated_at')


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model  = OrderItem
        fields = ('id', 'product_id', 'name', 'category', 'price', 'size', 'color', 'quantity')


class OrderSerializer(serializers.ModelSerializer):
    items         = OrderItemSerializer(many=True, read_only=True)
    status_label  = serializers.CharField(source='status', read_only=True)
    status_index  = serializers.SerializerMethodField()
    user_username = serializers.CharField(source='user.username', read_only=True, default="")
    user_email    = serializers.CharField(source='user.email', read_only=True, default="")

    ORDER_STAGES = [
        'Order Placed', 'Confirmed', 'Packed', 'Out for Delivery', 'Delivered'
    ]

    class Meta:
        model  = Order
        fields = (
            'id', 'order_number', 'status', 'status_label', 'status_index',
            'subtotal', 'shipping_fee', 'total', 'created_at', 'estimated_delivery',
            'items', 'user_username', 'user_email',
            'full_name', 'phone', 'address', 'city', 'note', 'payment_method',
        )

    def get_status_index(self, obj):
        try:
            return self.ORDER_STAGES.index(obj.status)
        except ValueError:
            return 0


# Checkout

class CheckoutSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)
    phone = serializers.RegexField(r"^(\+?977[- ]?)?9[78]\d{8}$", error_messages={"invalid": "Enter a Nepal mobile number, for example 98XXXXXXXX."})
    address = serializers.CharField(max_length=255, min_length=5)
    city = serializers.CharField(max_length=100)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    payment_method = serializers.ChoiceField(choices=["Cash on delivery"], default="Cash on delivery")

    def validate_phone(self, value):
        return value.replace(" ", "")


# Shop the look

class LookSerializer(serializers.ModelSerializer):
    photo = serializers.SerializerMethodField()

    class Meta:
        model = Look
        fields = ("id", "title", "intro", "photo", "pieces", "order")

    def get_photo(self, obj):
        if not obj.photo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.photo.url) if request else obj.photo.url


class LookWriteSerializer(serializers.ModelSerializer):
    pieces = serializers.JSONField()
    photo = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = Look
        fields = ("title", "intro", "photo", "pieces", "order")

    def validate_pieces(self, value):
        import json
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                raise serializers.ValidationError("Pieces must be a JSON list.")
        if not isinstance(value, list) or len(value) < 2:
            raise serializers.ValidationError("A look needs at least two pieces.")
        if len(value) > 20:
            raise serializers.ValidationError("A look can have at most 20 pieces.")
        clean = []
        for item in value:
            try:
                pid = int(item["product_id"])
            except (KeyError, TypeError, ValueError):
                raise serializers.ValidationError("Each piece needs a product_id.")
            if not Product.objects.filter(pk=pid).exists():
                raise serializers.ValidationError(f"Product {pid} does not exist.")
            if any(c["product_id"] == pid for c in clean):
                raise serializers.ValidationError("Each product can appear only once in a look.")
            clean.append({"product_id": pid, "color": str(item.get("color", ""))[:60]})
        return clean
