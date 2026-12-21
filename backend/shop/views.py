# shikharOutdoor\shop\views.py
from collections import Counter
from datetime import date, timedelta
import re, secrets, string

from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from google.oauth2 import id_token
from google.auth.transport import requests
from google.auth.exceptions import GoogleAuthError, TransportError as GoogleTransportError

from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.views.decorators.http import require_safe
from django.utils.text import slugify
from decimal import Decimal, InvalidOperation

from .audit import audit
from .permissions import IsShopAdmin, ReadOnlyOrShopAdmin, is_shop_admin, is_verified_admin, session_passed_mfa
from . import mfa
from .mfa import tokens as mfa_tokens
from .security import AccountLocked, clean_image, revoke_all_tokens

from .models import (
    AuditLog,
    BlogPost,
    HeroImage,
    SupportMessage, SupportThread,
    Cart, CartItem, CustomUser, Look, Order, OrderItem, OrderStateError, Product,
    ProductImage, Review, SubSection, UserProfile,
)
from .serializers import (
    BlogPostSerializer,
    CartSerializer,
    OrderSerializer,
    ProductImageSerializer,
    ProductSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    LoginSerializer,
    ReviewSerializer,
    SafeTokenRefreshSerializer,
    UserListSerializer,
    UserProfileSerializer,
    UserSerializer,
    ChangePasswordSerializer,
    GoogleAuthSerializer,
    CheckoutSerializer,
    LookSerializer,
    LookWriteSerializer,
)

FREE_SHIPPING_OVER = Decimal("5000")
SHIPPING_FEE = Decimal("150")

MAX_UNITS_PER_PRODUCT = 10   # across all sizes and colours of one product
MAX_OPEN_ORDERS = 5          # undelivered orders one account may hold (orders are cash on delivery)

# List endpoints the frontend reads as a bare array stay arrays, capped to the newest rows.
REVIEW_LIST_CAP = 100


@require_safe  # GET and HEAD only
def health(request):
    """Up only when the database answers too, so an outage shows on Render and the pinger."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "error", "database": "unreachable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


SERVABLE_MEDIA = {"image/jpeg", "image/png", "image/webp"}


def serve_media(request, name):
    """Serve an uploaded image kept in the database (production storage).

    Only real image types are served, with a locked-down policy, so an upload
    can never be turned into a page that runs scripts on this domain.
    """
    from django.http import Http404, HttpResponse
    from django.utils.http import http_date
    from .models import StoredFile
    from .storage import RESPONSIVE_WIDTHS, variant_for

    if "@" in name:  # variants are only reachable through ?w=, never by their stored name
        raise Http404("No such file.")
    row = StoredFile.objects.filter(name=name).only("content", "content_type", "size", "created_at").first()
    if row is None or row.content_type not in SERVABLE_MEDIA:
        raise Http404("No such file.")
    # ?w=640 serves a smaller WebP copy for small screens and cards (made once, then kept).
    width = request.GET.get("w")
    if width:
        if not width.isdigit() or int(width) not in RESPONSIVE_WIDTHS:
            raise Http404("No such size.")
        row = variant_for(row, int(width))
    etag = f'"{row.pk}-{row.size}"'
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponse(status=304)
    else:
        response = HttpResponse(bytes(row.content), content_type=row.content_type)
        response["Content-Length"] = str(row.size)
    # Names are random and never reused, so browsers and Cloudflare may keep them for a year.
    response["Cache-Control"] = "public, max-age=31536000, immutable"
    response["ETag"] = etag
    response["Last-Modified"] = http_date(row.created_at.timestamp())
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cross-Origin-Resource-Policy"] = "cross-origin"  # the shop site lives on another domain
    return response


def tokens_for(user, mfa=False):
    refresh = mfa_tokens(user, mfa)
    return {"refresh": str(refresh), "access": str(refresh.access_token), "user": UserSerializer(user).data}


# ── Helpers ───────────────────────────────────────────────

def error_response(message, status=400, code="error"):
    return Response({"detail": message, "code": code}, status=status)


def body_of(request):
    """The request body as a dict; a JSON list or scalar body counts as empty."""
    return request.data if isinstance(request.data, dict) else {}


def public_name(user):
    """The name shown publicly. Never the username: it is often the email's local part."""
    return user.first_name.strip()[:100] or "Verified customer"


MAX_HERO_IMAGES = 8


def validate_images(files):
    """Check and rename each upload. Returns an error message, or None if all are fine."""
    for f in files:
        original_name = f.name
        try:
            clean_image(f)
        except DjangoValidationError as exc:
            return f"{original_name}: {exc.message}"
    return None


def parse_quantity(raw):
    try:
        q = int(raw)
    except (TypeError, ValueError):
        return None
    return q if 1 <= q <= 10 else None


def parse_price_filter(name, raw):
    try:
        value = Decimal(raw)
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite() or not 0 <= value < 10 ** 10:
        raise ValidationError({name: ["Enter a valid price."]})
    return value


def line_error(product, size, color):
    """Why this product can't be sold in this size and colour, or None if it can."""
    if size not in product.size_options():
        return error_response(f'{product.name} is not available in size {size}.', 400, 'bad_size')
    if color and product.match_color(color) is None:
        return error_response(f'{product.name} is not available in {color}.', 400, 'bad_color')
    return None


def generate_order_number():
    alphabet = string.ascii_uppercase + string.digits
    suffix = ''.join(secrets.choice(alphabet) for _ in range(8))
    return f"SKR-{suffix}"


# ── Simple paginator used by list views ──────────────────

class StandardPagination(PageNumberPagination):
    page_size            = 20
    page_size_query_param = 'page_size'
    max_page_size        = 100


# ── Auth ─────────────────────────────────────────────────

class RegisterView(generics.CreateAPIView):
    serializer_class  = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "register"

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        audit(request, "auth.register", user=user, target=f"user:{user.pk}")
        return Response(tokens_for(user), status=201)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        identifier = body_of(request).get("username")
        identifier = identifier[:254] if isinstance(identifier, str) else ""
        try:
            serializer.is_valid(raise_exception=True)
        except AccountLocked:
            audit(request, "auth.login", success=False, identifier=identifier, reason="locked")
            raise
        except ValidationError:
            audit(request, "auth.login", success=False, identifier=identifier, reason="invalid")
            raise
        user = serializer.validated_data["user"]
        if mfa.mfa_required_for(user) and not user.mfa_enabled:
            audit(request, "auth.login", user=user, target=f"user:{user.pk}", success=False, reason="admin_must_use_google")
            return error_response("Admins sign in with Google. Use 'Sign in with Google' above.", 403, "google_required")
        if user.mfa_enabled:
            audit(request, "auth.login", user=user, target=f"user:{user.pk}", step="password_ok_code_needed")
            return Response({"mfa_required": True, "mfa_token": mfa.challenge_for(user, "password")})
        update_last_login(None, user)
        audit(request, "auth.login", user=user, target=f"user:{user.pk}")
        return Response(tokens_for(user))


class ThrottledTokenRefreshView(TokenRefreshView):
    serializer_class = SafeTokenRefreshSerializer
    throttle_scope = "token_refresh"


class LogoutView(APIView):
    """Blacklist the posted refresh token.

    No authentication: holding the refresh token is the proof, and an expired
    access token must not stop anyone signing out.
    """
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw = body_of(request).get("refresh")
        if not isinstance(raw, str) or not raw:
            return error_response("Send the refresh token.", 400, "refresh_required")
        try:
            token = RefreshToken(raw)
            token.blacklist()
        except TokenError:
            return error_response("That token is invalid, expired or already signed out.", 400, "invalid_token")
        user = CustomUser.objects.filter(pk=token.get(settings.SIMPLE_JWT.get("USER_ID_CLAIM", "user_id"))).first()
        audit(request, "auth.logout", user=user, target=f"user:{user.pk}" if user else "")
        return Response({"detail": "Signed out."})


class GoogleLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "google_login"

    def post(self, request):
        serializer = GoogleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]

        # Only Google ID tokens issued for THIS app are accepted (audience = our client ID).
        # Access tokens from other apps are rejected, so they can't be replayed here.
        if not settings.GOOGLE_CLIENT_ID:
            return Response({"detail": "Google sign-in is not set up on this server."}, status=400)
        try:
            user_info = id_token.verify_oauth2_token(token, requests.Request(), settings.GOOGLE_CLIENT_ID)
        except GoogleTransportError:
            return Response({"detail": "Couldn't reach Google. Try again in a minute."}, status=503)
        except (ValueError, GoogleAuthError):  # GoogleAuthError covers a wrong issuer
            audit(request, "auth.google_login", success=False, reason="bad_token")
            return Response({"detail": "Google sign-in failed. Please try again."}, status=400)
        if user_info.get("email_verified") not in (True, "true"):
            return Response({"detail": "Your Google email address is not verified."}, status=400)

        email = user_info.get("email")
        if not email:
            return Response({"error": "Google did not return an email"}, status=400)

        email = email.lower()
        user = CustomUser.objects.filter(email__iexact=email).first()
        if user is None:
            base = email.split("@")[0]
            username = base
            counter = 1
            while CustomUser.objects.filter(username=username).exists():
                username = f"{base}{counter}"
                counter += 1
            user = CustomUser(
                email=email,
                username=username,
                first_name=user_info.get("given_name", ""),
                last_name=user_info.get("family_name", ""),
                email_verified=True,
            )
            user.set_unusable_password()
            try:
                with transaction.atomic():
                    user.save()
            except IntegrityError:  # a second sign-in for the same address got there first
                return error_response("Please try signing in again.", 409, "conflict")
        elif not user.is_active:
            return error_response("This account has been disabled.", 403, "account_inactive")
        elif not user.email_verified:
            # Nobody has proven this address until now, so anything set up before this
            # moment may belong to whoever registered it first. Google has just proven
            # the real owner: drop that password and end every session opened with it,
            # which stops account pre-hijacking. Accounts already verified keep theirs.
            with transaction.atomic():
                user.set_unusable_password()
                user.email_verified = True
                user.save(update_fields=["password", "email_verified"])
                revoke_all_tokens(user)

        if user.mfa_enabled:
            audit(request, "auth.google_login", user=user, target=f"user:{user.pk}", step="google_ok_code_needed")
            return Response({"mfa_required": True, "mfa_token": mfa.challenge_for(user, "google")})
        update_last_login(None, user)
        audit(request, "auth.google_login", user=user, target=f"user:{user.pk}")
        return Response(tokens_for(user, mfa=is_shop_admin(user)))


# ── Profile ───────────────────────────────────────────────

class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class  = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProfileUpdateSerializer
        return UserSerializer

    def perform_update(self, serializer):
        changed = sorted(serializer.validated_data)
        serializer.save()
        audit(self.request, "account.profile_update", target=f"user:{self.request.user.pk}", fields=changed)


class UserProfileView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, FormParser, JSONParser]

    def _get_profile(self, user):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        return profile

    def get(self, request):
        profile    = self._get_profile(request.user)
        serializer = UserProfileSerializer(profile, context={"request": request})
        return Response(serializer.data)

    def patch(self, request):
        profile    = self._get_profile(request.user)
        serializer = UserProfileSerializer(
            profile, data=request.data,
            partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    # A stolen access token must not be enough to guess the current password.
    throttle_scope = "change_password"

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            audit(request, "account.password_change", target=f"user:{request.user.pk}", success=False,
                  fields=sorted(serializer.errors))
            raise ValidationError(serializer.errors)
        with transaction.atomic():
            request.user.set_password(serializer.validated_data["new_password"])
            request.user.save(update_fields=["password"])
            revoke_all_tokens(request.user)
        audit(request, "account.password_change", target=f"user:{request.user.pk}")
        # Every old token is now dead, including this device's, so hand it fresh ones.
        return Response({"detail": "Password updated successfully.", **tokens_for(request.user, mfa=session_passed_mfa(request))})


class UserListView(generics.ListAPIView):
    serializer_class  = UserListSerializer
    permission_classes = [IsShopAdmin]
    pagination_class  = StandardPagination

    def get_queryset(self):
        return CustomUser.objects.all().order_by("-date_joined")


class UserDetailView(APIView):
    permission_classes = [IsShopAdmin]

    def delete(self, request, pk):
        """Orders stay as a record; they just lose the link to the account."""
        target = CustomUser.objects.filter(pk=pk).first()
        if not target:
            return error_response("That account is already gone.", 404, "not_found")
        if target.pk == request.user.pk:
            return error_response("You can't delete your own account.", 400, "cannot_delete_self")
        if target.is_superuser and not request.user.is_superuser:
            return error_response("Only a super admin can delete a super admin.", 403, "cannot_delete_superuser")
        if is_shop_admin(target) and not request.user.is_superuser:
            return error_response("Only a super admin can delete another admin.", 403, "cannot_delete_admin")
        label = f"user:{target.pk} {target.email or target.username}"
        target.delete()
        audit(request, "admin.user_delete", target=label)
        return Response(status=204)


# ── Products ──────────────────────────────────────────────

class AddProductView(APIView):
    permission_classes = [IsShopAdmin]
    parser_classes     = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        images = request.FILES.getlist("images")
        bad = validate_images(images)
        if bad:
            return error_response(bad, 400, "bad_image")

        data = {
            "name":           request.data.get("name"),
            "description":    request.data.get("description", ""),
            "category":       request.data.get("category"),
            "section":        request.data.get("section"),
            "sub_section":    request.data.get("sub_section") or None,
            "badge":          request.data.get("badge") or None,
            "original_price": request.data.get("original_price") or None,
            "price":          request.data.get("price"),
            "stock":          request.data.get("stock"),
            "altitude_rating": request.data.get("altitude_rating") or 0,
            "sizes":          request.data.get("sizes", ""),
            "colors":         request.data.get("colors", ""),
            "features":       request.data.get("features", ""),
        }

        serializer = ProductSerializer(data=data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        product = serializer.save()

        for i, image_file in enumerate(images):
            ProductImage.objects.create(
                product=product,
                image=image_file,
                is_primary=(i == 0),
                order=i,
            )
        audit(request, "admin.product_create", target=f"product:{product.pk} {product.name}", images=len(images))
        return Response(ProductSerializer(product, context={"request": request}).data, status=201)


class ProductListView(generics.ListAPIView):
    serializer_class   = ProductSerializer
    permission_classes = [AllowAny]
    pagination_class   = StandardPagination

    def get_queryset(self):
        qs = Product.objects.select_related(
            'category', 'section', 'sub_section', 'badge'
        ).prefetch_related('images')

        if section := self.request.query_params.get('section'):
            qs = qs.filter(section__name__iexact=section)
        if category := self.request.query_params.get('category'):
            qs = qs.filter(category__name__iexact=category)
        if badge := self.request.query_params.get('badge'):
            qs = qs.filter(badge__name__iexact=badge)
        if q := self.request.query_params.get('q'):
            qs = qs.filter(name__icontains=q)
        if min_price := self.request.query_params.get('min_price'):
            qs = qs.filter(price__gte=parse_price_filter('min_price', min_price))
        if max_price := self.request.query_params.get('max_price'):
            qs = qs.filter(price__lte=parse_price_filter('max_price', max_price))
        return qs


class ProductDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProductSerializer
    queryset         = Product.objects.all()

    permission_classes = [ReadOnlyOrShopAdmin]

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()

        data = request.data.copy()

        sub_section_name = data.pop('sub_section', None)
        if isinstance(sub_section_name, list):
            sub_section_name = sub_section_name[0] if sub_section_name else None
        if sub_section_name is not None:
            if not isinstance(sub_section_name, str):
                return error_response("Sub-section must be text.", 400, "bad_sub_section")
            sub_section_name = sub_section_name.strip()
            if len(sub_section_name) > 255:
                return error_response("Keep the sub-section name under 255 characters.", 400, "bad_sub_section")

        serializer = self.get_serializer(instance, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        # One transaction: an unknown sub-type must not leave the other edits half-saved.
        with transaction.atomic():
            product = serializer.save()
            if sub_section_name is not None:
                if sub_section_name in ("", "null"):
                    product.sub_section = None
                else:
                    sub = product.section.sub_sections.filter(name__iexact=sub_section_name).first()
                    if sub is None:
                        transaction.set_rollback(True)
                        return error_response(f'{product.section.name} has no sub-type called "{sub_section_name}".', 400, "bad_sub_section")
                    product.sub_section = sub
                product.save()

        audit(request, "admin.product_update", target=f"product:{product.pk} {product.name}",
              fields=sorted(set(serializer.validated_data) | ({"sub_section"} if sub_section_name is not None else set())))
        return Response(ProductSerializer(product, context={'request': request}).data)

    def perform_update(self, serializer):
        product = serializer.save()
        audit(self.request, "admin.product_update", target=f"product:{product.pk} {product.name}",
              fields=sorted(serializer.validated_data))

    def perform_destroy(self, instance):
        label = f"product:{instance.pk} {instance.name}"
        instance.delete()
        audit(self.request, "admin.product_delete", target=label)


# ── Product Images ────────────────────────────────────────

class ProductImageUploadView(APIView):
    permission_classes = [IsShopAdmin]
    parser_classes     = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        try:
            product = Product.objects.get(pk=pk)
        except Product.DoesNotExist:
            return Response({"error": "Product not found."}, status=404)

        images = request.FILES.getlist("images")
        if not images:
            return Response({"error": "No images provided."}, status=400)
        bad = validate_images(images)
        if bad:
            return error_response(bad, 400, "bad_image")

        created = []
        for i, image_file in enumerate(images):
            is_primary = (i == 0 and not product.images.exists())
            img = ProductImage.objects.create(
                product=product,
                image=image_file,
                is_primary=is_primary,
                order=product.images.count(),
            )
            created.append(img)

        audit(request, "admin.product_images_add", target=f"product:{product.pk} {product.name}", count=len(created))

        serializer = ProductImageSerializer(created, many=True, context={"request": request})
        return Response(serializer.data, status=201)

    def delete(self, request, pk):
        image_id = body_of(request).get("image_id")
        try:
            image = ProductImage.objects.get(pk=image_id, product__pk=pk)
            image.image.delete(save=False)
            image.delete()
            audit(request, "admin.product_image_delete", target=f"product:{pk}", image_id=image_id)
            return Response({"detail": "Image deleted."})
        except (ProductImage.DoesNotExist, TypeError, ValueError):
            return Response({"error": "Image not found."}, status=404)


# ── Reviews ───────────────────────────────────────────────

class ReviewListCreateView(APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == 'GET' else [IsAuthenticated()]

    def get(self, request, pk):
        try:
            product = Product.objects.get(pk=pk)
        except Product.DoesNotExist:
            return error_response('Product not found.', 404, 'product_not_found')
        reviews = product.reviews.all()[:REVIEW_LIST_CAP]
        return Response(ReviewSerializer(reviews, many=True).data)

    def post(self, request, pk):
        try:
            product = Product.objects.get(pk=pk)
        except Product.DoesNotExist:
            return error_response('Product not found.', 404, 'product_not_found')

        if Review.objects.filter(product=product, user=request.user).exists():
            return error_response('You have already reviewed this product.', 400, 'already_reviewed')

        bought = OrderItem.objects.filter(
            order__user=request.user, order__status=Order.DELIVERED, product=product,
        ).exists()
        if not bought:
            return error_response('Only customers who received this product can review it.', 403, 'purchase_required')

        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                serializer.save(product=product, user=request.user, author=public_name(request.user))
        except IntegrityError:
            return error_response('You have already reviewed this product.', 400, 'already_reviewed')
        return Response(serializer.data, status=201)


# ── Cart ──────────────────────────────────────────────────

class CartView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)

    def delete(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        cart.items.all().delete()
        return Response({'detail': 'Cart cleared.'})


class CartItemListView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data     = body_of(request)
        size     = str(data.get('size', 'M')).strip()
        color    = data.get('color') or ''
        quantity = parse_quantity(data.get('quantity', 1))
        if quantity is None:
            return error_response('Quantity must be between 1 and 10.', 400, 'bad_quantity')
        if not isinstance(color, str):
            return error_response('Color must be text.', 400, 'bad_color')
        color = color.strip()

        try:
            product = Product.objects.get(pk=int(data.get('product_id')))
        except (TypeError, ValueError):
            return error_response('Send a valid product_id.', 400, 'bad_product')
        except Product.DoesNotExist:
            return error_response('Product not found.', 404, 'product_not_found')

        bad_line = line_error(product, size, color)
        if bad_line:
            return bad_line
        color = product.match_color(color) if color else ''

        cart, _ = Cart.objects.get_or_create(user=request.user)
        in_cart = cart.items.filter(product=product).aggregate(total=Sum('quantity'))['total'] or 0
        if in_cart + quantity > MAX_UNITS_PER_PRODUCT:
            return error_response(
                f'You can order up to {MAX_UNITS_PER_PRODUCT} of {product.name} at a time.', 400, 'quantity_limit'
            )

        item, created = CartItem.objects.get_or_create(
            cart=cart, product=product, size=size, color=color,
            defaults={'quantity': quantity}
        )
        if not created:
            item.quantity += quantity
            item.save()

        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data, status=201)


# ── Orders ────────────────────────────────────────────────

class OrderListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_throttles(self):
        # Only placing an order counts against the checkout limit, not reading the list.
        self.throttle_scope = 'checkout' if self.request.method == 'POST' else None
        return super().get_throttles()

    def get(self, request):
        orders = Order.objects.filter(user=request.user).order_by('-created_at')
        serializer = OrderSerializer(orders, many=True)
        return Response(serializer.data)

    def post(self, request):
        details = CheckoutSerializer(data=request.data)
        details.is_valid(raise_exception=True)
        d = details.validated_data

        with transaction.atomic():
            # Lock the cart row so concurrent requests queue up
            cart = Cart.objects.select_for_update().filter(user=request.user).first()
            if not cart or not cart.items.exists():
                return error_response('Cart is empty.', 400, 'cart_empty')

            open_orders = Order.objects.filter(user=request.user).exclude(status__in=Order.CLOSED_STATUSES).count()
            if open_orders >= MAX_OPEN_ORDERS:
                return error_response(
                    f'You already have {open_orders} orders on the way. '
                    'Wait for one to arrive before placing another.', 400, 'too_many_open_orders'
                )

            items = list(cart.items.select_related('product__category'))
            # Lock the products too, so two buyers can't take the last unit.
            products = {
                p.pk: p for p in Product.objects.select_for_update().filter(pk__in=[i.product_id for i in items])
            }
            wanted = Counter()
            for item in items:
                bad_line = line_error(products[item.product_id], item.size, item.color)
                if bad_line:
                    return bad_line
                wanted[item.product_id] += item.quantity

            # Sizes and colours of one product draw on the same stock, so check the sum.
            for product_id, quantity in wanted.items():
                p = products[product_id]
                if quantity > MAX_UNITS_PER_PRODUCT:
                    return error_response(
                        f'You can order up to {MAX_UNITS_PER_PRODUCT} of {p.name} at a time.', 400, 'quantity_limit'
                    )
                if p.stock < quantity:
                    left = f"Only {p.stock} left" if p.stock else "Sold out"
                    return error_response(f'{p.name}: {left}.', 400, 'out_of_stock')

            subtotal = sum(products[i.product_id].price * i.quantity for i in items)
            shipping = Decimal("0") if subtotal >= FREE_SHIPPING_OVER else SHIPPING_FEE

            order = Order.objects.create(
                user=request.user,
                order_number=generate_order_number(),
                status='Order Placed',
                subtotal=subtotal,
                shipping_fee=shipping,
                total=subtotal + shipping,
                estimated_delivery=date.today() + timedelta(days=4),
                **d,
            )
            for item in items:
                p = products[item.product_id]
                OrderItem.objects.create(
                    order=order,
                    product=p,
                    name=p.name,
                    category=p.category.name[:100] if p.category else '',
                    price=p.price,
                    size=item.size,
                    color=item.color,
                    quantity=item.quantity,
                )
            for product_id, quantity in wanted.items():
                p = products[product_id]
                p.stock -= quantity
                p.save(update_fields=['stock'])

            cart.items.all().delete()

        return Response(OrderSerializer(order).data, status=201)


class AdminOrderListView(generics.ListAPIView):
    serializer_class = OrderSerializer
    permission_classes = [IsShopAdmin]
    pagination_class = StandardPagination
    queryset = Order.objects.all().order_by('-created_at')


class AdminOrderUpdateView(APIView):
    """Update order status — admin only."""
    permission_classes = [IsShopAdmin]

    def patch(self, request, pk):
        status_val = body_of(request).get('status')
        valid = [c[0] for c in Order.STATUS_CHOICES]
        if status_val not in valid:
            return error_response(f'Invalid status. Must be one of: {valid}', 400, 'invalid_status')

        with transaction.atomic():
            order = Order.objects.select_for_update().filter(pk=pk).first()
            if order is None:
                return error_response('Order not found.', 404, 'order_not_found')
            previous = order.status

            if status_val == Order.CANCELLED:
                try:
                    order.cancel()
                except OrderStateError as exc:
                    return error_response(str(exc), 400, 'cannot_cancel')
            elif order.status == Order.CANCELLED:
                # Its stock has gone back on sale, so it can't quietly become live again.
                return error_response('A cancelled order can\'t be reopened.', 400, 'order_cancelled')
            else:
                order.status = status_val
                order.save(update_fields=['status'])
        audit(request, "admin.order_status", target=f"order:{order.pk} {order.order_number}",
              previous=previous, status=status_val)
        return Response(OrderSerializer(order).data)


# ── Shop the look ─────────────────────────────────────────

def hero_images_response(request, status=200):
    images = [{"id": h.id, "url": request.build_absolute_uri(h.image.url)} for h in HeroImage.objects.all()]
    return Response(images, status=status)


class HeroImageListView(APIView):
    permission_classes = [ReadOnlyOrShopAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        return hero_images_response(request)

    def post(self, request):
        files = request.FILES.getlist("images")
        if not files:
            return error_response("Choose at least one picture.", 400, "no_images")
        if HeroImage.objects.count() + len(files) > MAX_HERO_IMAGES:
            return error_response(f"The home page can show up to {MAX_HERO_IMAGES} pictures.", 400, "too_many_images")
        bad = validate_images(files)
        if bad:
            return error_response(bad, 400, "bad_image")
        for f in files:
            HeroImage.objects.create(image=f)
        audit(request, "admin.hero_images_add", count=len(files))
        return hero_images_response(request, 201)


class HeroImageDetailView(APIView):
    permission_classes = [IsShopAdmin]

    def delete(self, request, pk):
        hero = HeroImage.objects.filter(pk=pk).first()
        if not hero:
            return error_response("That picture is already gone.", 404, "not_found")
        hero.image.delete(save=False)
        hero.delete()
        audit(request, "admin.hero_image_delete", target=f"hero:{pk}")
        return hero_images_response(request)


BLOG_LIST_CAP = 100


def unique_blog_slug(title):
    base = slugify(title)[:170] or "story"
    slug, n = base, 2
    while BlogPost.objects.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def blog_cover_error(request):
    cover = request.FILES.get("cover")
    bad = validate_images([cover]) if cover else None
    return error_response(bad, 400, "bad_image") if bad else None


class BlogListView(APIView):
    permission_classes = [ReadOnlyOrShopAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        posts = BlogPost.objects.all()
        if not (request.query_params.get("all") and is_verified_admin(request)):
            posts = posts.filter(published=True)
        return Response(BlogPostSerializer(posts[:BLOG_LIST_CAP], many=True, context={"request": request}).data)

    def post(self, request):
        bad = blog_cover_error(request)
        if bad:
            return bad
        s = BlogPostSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        post = s.save(slug=unique_blog_slug(s.validated_data["title"]), cover=request.FILES.get("cover"))
        audit(request, "admin.blog_create", target=f"blog:{post.pk} {post.slug}", published=post.published)
        return Response(s.data, status=201)


class BlogDetailView(APIView):
    permission_classes = [ReadOnlyOrShopAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def find(self, request, slug):
        post = BlogPost.objects.filter(slug=slug).first()
        return post if post and (post.published or is_verified_admin(request)) else None

    def get(self, request, slug):
        post = self.find(request, slug)
        if not post:
            return error_response("We couldn't find that story.", 404, "not_found")
        return Response(BlogPostSerializer(post, context={"request": request}).data)

    def patch(self, request, slug):
        post = self.find(request, slug)
        if not post:
            return error_response("We couldn't find that story.", 404, "not_found")
        bad = blog_cover_error(request)
        if bad:
            return bad
        s = BlogPostSerializer(post, data=request.data, partial=True, context={"request": request})
        s.is_valid(raise_exception=True)
        s.save()
        cover = request.FILES.get("cover")
        if cover or request.data.get("remove_cover"):
            post.cover.delete(save=False)
            post.cover = cover
            post.save()
        audit(request, "admin.blog_update", target=f"blog:{post.pk} {post.slug}", published=post.published)
        return Response(BlogPostSerializer(post, context={"request": request}).data)

    def delete(self, request, slug):
        post = self.find(request, slug)
        if not post:
            return error_response("That story is already gone.", 404, "not_found")
        label = f"blog:{post.pk} {post.slug}"
        post.cover.delete(save=False)
        post.delete()
        audit(request, "admin.blog_delete", target=label)
        return Response(status=204)


class LookListCreateView(APIView):
    permission_classes = [ReadOnlyOrShopAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        return Response(LookSerializer(Look.objects.all(), many=True, context={"request": request}).data)

    def post(self, request):
        photo = request.FILES.get("photo")
        bad = validate_images([photo]) if photo else None
        if bad:
            return error_response(bad, 400, "bad_image")
        s = LookWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        look = s.save()
        audit(request, "admin.look_create", target=f"look:{look.pk} {look.title}")
        return Response(LookSerializer(look, context={"request": request}).data, status=201)


class LookDetailView(APIView):
    permission_classes = [IsShopAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def patch(self, request, pk):
        look = Look.objects.filter(pk=pk).first()
        if not look:
            return error_response('Look not found.', 404, 'look_not_found')
        photo = request.FILES.get("photo")
        bad = validate_images([photo]) if photo else None
        if bad:
            return error_response(bad, 400, "bad_image")
        s = LookWriteSerializer(look, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        look = s.save()
        audit(request, "admin.look_update", target=f"look:{look.pk} {look.title}")
        return Response(LookSerializer(look, context={"request": request}).data)

    def delete(self, request, pk):
        deleted, _ = Look.objects.filter(pk=pk).delete()
        if deleted:
            audit(request, "admin.look_delete", target=f"look:{pk}")
        return Response(status=204)


# ---- customer messages ----
MAX_SUPPORT_TEXT = 1000
MAX_THREAD_MESSAGES = 200
SUPPORT_LIST_CAP = 100
PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()-]{6,19}$")


def support_body(request):
    """A JSON body can be any shape, so read it only when it really is an object."""
    return request.data if isinstance(request.data, dict) else {}


def clean_text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ""


def valid_contact(value):
    if PHONE_RE.match(value):
        return True
    try:
        validate_email(value)
        return True
    except DjangoValidationError:
        return False


def message_json(m):
    return {"id": m.id, "from_admin": m.from_admin, "text": m.text, "created_at": m.created_at}


def thread_response(thread, status=200):
    return Response({"token": thread.token, "messages": [message_json(m) for m in thread.messages.all()]}, status=status)


class SupportSendView(APIView):
    """A customer sends a message. The first one opens a thread and returns its private token."""
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_scope = "support_send"

    def post(self, request):
        data = support_body(request)
        raw = data.get("text")
        if not isinstance(raw, str) or not raw.strip():
            return error_response("Write a message first.", 400, "empty_message")
        if len(raw.strip()) > MAX_SUPPORT_TEXT:
            return error_response(f"Keep your message under {MAX_SUPPORT_TEXT} characters.", 400, "message_too_long")
        text = raw.strip()

        token = data.get("token")
        if token:
            thread = SupportThread.objects.filter(token=token).first() if isinstance(token, str) else None
            if not thread:
                return error_response("We couldn't find this conversation.", 404, "thread_not_found")
            if thread.messages.count() >= MAX_THREAD_MESSAGES:
                return error_response("This conversation is full. Please email us instead.", 400, "thread_full")
        elif request.user.is_authenticated:
            name = request.user.get_full_name() or request.user.username
            thread = SupportThread.objects.create(user=request.user, name=name[:80], contact=request.user.email[:120])
        else:
            name, contact = clean_text(data.get("name"), 80), clean_text(data.get("contact"), 120)
            if len(name) < 2:
                return error_response("Tell us your name.", 400, "bad_name")
            if not valid_contact(contact):
                return error_response("Add a phone number or email so we can reach you.", 400, "bad_contact")
            thread = SupportThread.objects.create(name=name, contact=contact)

        SupportMessage.objects.create(thread=thread, text=text)
        thread.unread = True
        thread.save(update_fields=["unread", "updated_at"])
        return thread_response(thread, 201)


class SupportThreadView(APIView):
    """Reads a thread. The token travels in the body so it never lands in a URL or a log."""
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_scope = "support_read"

    def post(self, request):
        token = support_body(request).get("token")
        thread = SupportThread.objects.filter(token=token).first() if isinstance(token, str) and token else None
        if not thread:
            return error_response("We couldn't find this conversation.", 404, "thread_not_found")
        return thread_response(thread)


class AdminSupportListView(APIView):
    permission_classes = [IsShopAdmin]

    def get(self, request):
        threads = SupportThread.objects.prefetch_related("messages")[:SUPPORT_LIST_CAP]
        return Response([{
            "id": t.id, "name": t.name, "contact": t.contact, "unread": t.unread, "updated_at": t.updated_at,
            "messages": [message_json(m) for m in t.messages.all()],
        } for t in threads])


class AdminSupportDetailView(APIView):
    permission_classes = [IsShopAdmin]
    parser_classes = [JSONParser]

    def thread(self, pk):
        return SupportThread.objects.filter(pk=pk).first()

    def post(self, request, pk):
        thread = self.thread(pk)
        if not thread:
            return error_response("That conversation is gone.", 404, "thread_not_found")
        raw = support_body(request).get("text")
        if not isinstance(raw, str) or not raw.strip():
            return error_response("Write a reply first.", 400, "empty_message")
        if len(raw.strip()) > MAX_SUPPORT_TEXT:
            return error_response(f"Keep your reply under {MAX_SUPPORT_TEXT} characters.", 400, "message_too_long")
        message = SupportMessage.objects.create(thread=thread, from_admin=True, text=raw.strip())
        thread.unread = False
        thread.save(update_fields=["unread", "updated_at"])
        audit(request, "admin.support_reply", target=f"thread:{thread.pk}")
        return Response(message_json(message), status=201)

    def patch(self, request, pk):
        """Marks a thread as read. This leaves updated_at alone so the list order stays put."""
        if not SupportThread.objects.filter(pk=pk).update(unread=False):
            return error_response("That conversation is gone.", 404, "thread_not_found")
        return Response(status=204)

    def delete(self, request, pk):
        thread = self.thread(pk)
        if not thread:
            return error_response("That conversation is gone.", 404, "thread_not_found")
        thread.delete()
        audit(request, "admin.support_delete", target=f"thread:{pk}")
        return Response(status=204)


# ---- audit log (read-only, admins) ----

class AdminAuditLogView(APIView):
    permission_classes = [IsShopAdmin]

    def get(self, request):
        logs = AuditLog.objects.all()
        if action := request.query_params.get("action"):
            logs = logs.filter(action__startswith=action[:60])
        if request.query_params.get("failed"):
            logs = logs.filter(success=False)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(logs, request, view=self)
        return paginator.get_paginated_response([{
            "id": e.id, "created_at": e.created_at, "actor": e.actor_label, "action": e.action,
            "target": e.target, "ip": e.ip, "success": e.success, "details": e.details,
        } for e in page])

# ---- categories, types (sections) and sub-types (admin-managed) ----
from django.db.models import Count  # noqa: E402

from .models import Category, Section  # noqa: E402

TAXONOMY_NAME_MAX = 60


def clean_taxonomy_name(raw):
    """Collapse spaces; 1-60 characters. Returns None when unusable."""
    if not isinstance(raw, str):
        return None
    name = " ".join(raw.split())
    return name if 1 <= len(name) <= TAXONOMY_NAME_MAX else None


def bad_name():
    return error_response(f"Enter a name of 1 to {TAXONOMY_NAME_MAX} characters.", 400, "bad_name")


def taxonomy_payload():
    categories = Category.objects.annotate(n=Count("products")).order_by("pk")  # the order the admin added them
    sections = Section.objects.annotate(n=Count("products")).prefetch_related("sub_sections").order_by("name")
    sub_counts = dict(SubSection.objects.annotate(n=Count("products")).values_list("pk", "n"))
    return {
        "categories": [{"id": c.pk, "name": c.name, "products": c.n} for c in categories],
        "sections": [{
            "id": s.pk, "name": s.name, "products": s.n,
            "sub_sections": [{"id": sub.pk, "name": sub.name, "products": sub_counts.get(sub.pk, 0)} for sub in s.sub_sections.all()],
        } for s in sections],
    }


class TaxonomyView(APIView):
    """Everything the shop filters and the product editor choose from."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(taxonomy_payload())


class _NamedListView(APIView):
    """POST {name} creates one. Subclasses set model and label."""
    permission_classes = [IsShopAdmin]
    model = None
    label = ""

    def post(self, request):
        name = clean_taxonomy_name(body_of(request).get("name"))
        if not name:
            return bad_name()
        if self.model.objects.filter(name__iexact=name).exists():
            return error_response(f'There is already a {self.label} called "{name}".', 400, "duplicate")
        obj = self.model.objects.create(name=name)
        audit(request, f"admin.{self.label.replace(' ', '_')}_create", target=f"{self.label}:{obj.pk} {name}")
        return Response(taxonomy_payload(), status=201)


class _NamedDetailView(APIView):
    """PATCH {name} renames (products follow); DELETE refuses while products use it."""
    permission_classes = [IsShopAdmin]
    model = None
    label = ""

    def get_obj(self, pk):
        return self.model.objects.filter(pk=pk).first()

    def siblings(self, obj):
        return self.model.objects.exclude(pk=obj.pk)

    def patch(self, request, pk):
        obj = self.get_obj(pk)
        if obj is None:
            return error_response(f"That {self.label} is already gone.", 404, "not_found")
        name = clean_taxonomy_name(body_of(request).get("name"))
        if not name:
            return bad_name()
        if self.siblings(obj).filter(name__iexact=name).exists():
            return error_response(f'There is already a {self.label} called "{name}".', 400, "duplicate")
        old, obj.name = obj.name, name
        obj.save(update_fields=["name"])
        audit(request, f"admin.{self.label.replace(' ', '_')}_rename", target=f"{self.label}:{obj.pk}", previous=old, name=name)
        return Response(taxonomy_payload())

    def delete(self, request, pk):
        obj = self.get_obj(pk)
        if obj is None:
            return error_response(f"That {self.label} is already gone.", 404, "not_found")
        used = obj.products.count()
        if used:
            plural = "product uses" if used == 1 else "products use"
            return error_response(
                f'{used} {plural} "{obj.name}". Move {"it" if used == 1 else "them"} to another {self.label} first.',
                409, "in_use",
            )
        name = obj.name
        obj.delete()
        audit(request, f"admin.{self.label.replace(' ', '_')}_delete", target=f"{self.label}:{pk} {name}")
        return Response(taxonomy_payload())


class CategoryListView(_NamedListView):
    model, label = Category, "category"


class CategoryDetailView(_NamedDetailView):
    model, label = Category, "category"


class SectionListView(_NamedListView):
    model, label = Section, "type"


class SectionDetailView(_NamedDetailView):
    model, label = Section, "type"

    def delete(self, request, pk):
        # Deleting a type would also delete its products (and its sub-types), so the
        # in-use check in the parent matters doubly here.
        return super().delete(request, pk)


class SubSectionListView(APIView):
    permission_classes = [IsShopAdmin]

    def post(self, request, pk):
        section = Section.objects.filter(pk=pk).first()
        if section is None:
            return error_response("That type is already gone.", 404, "not_found")
        name = clean_taxonomy_name(body_of(request).get("name"))
        if not name:
            return bad_name()
        if section.sub_sections.filter(name__iexact=name).exists():
            return error_response(f'{section.name} already has "{name}".', 400, "duplicate")
        sub = SubSection.objects.create(section=section, name=name)
        audit(request, "admin.sub_type_create", target=f"sub_type:{sub.pk} {section.name} > {name}")
        return Response(taxonomy_payload(), status=201)


class SubSectionDetailView(_NamedDetailView):
    model, label = SubSection, "sub-type"

    def siblings(self, obj):
        return SubSection.objects.filter(section=obj.section).exclude(pk=obj.pk)



# ---- two-step sign-in (authenticator app) ----

def mfa_status(user):
    return {
        "enabled": user.mfa_enabled,
        "required": mfa.mfa_required_for(user),
        "recovery_codes_left": len(user.recovery_codes) if user.mfa_enabled else 0,
    }


class MfaVerifyView(APIView):
    """Second sign-in step: the challenge from /login/ or /google-login/ plus a code."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "mfa"

    def post(self, request):
        data = body_of(request)
        user, method = mfa.user_from_challenge(data.get("mfa_token"))
        if user is None:
            return error_response("This sign-in has expired. Start again.", 400, "mfa_expired")
        mfa.ensure_not_locked(user)
        kind = mfa.check_code(user, data.get("code"))
        if kind is None:
            mfa.record_failure(user)
            audit(request, "auth.mfa", user=user, target=f"user:{user.pk}", success=False, method=method)
            return error_response("That code didn't work. Check your authenticator app and try again.", 400, "bad_code")
        mfa.clear_failures(user)
        update_last_login(None, user)
        audit(request, "auth.mfa", user=user, target=f"user:{user.pk}", method=method, used=kind,
              recovery_codes_left=len(user.recovery_codes))
        return Response({**tokens_for(user, mfa=True), "recovery_codes_left": len(user.recovery_codes)})


class MfaAdminOnly(APIView):
    """Two-step settings: for admins, including ones who haven't set it up yet."""
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not is_shop_admin(request.user):
            self.permission_denied(request, message="Admin access required.")


class MfaStatusView(MfaAdminOnly):
    def get(self, request):
        return Response(mfa_status(request.user))


class MfaSetupView(MfaAdminOnly):
    """Start setup: a new secret and its QR code. Nothing changes until it's confirmed."""
    throttle_scope = "mfa"

    def post(self, request):
        if request.user.mfa_enabled:
            return error_response("Two-step sign-in is already on.", 400, "mfa_already_on")
        return Response(mfa.start_setup(request.user))


class MfaEnableView(MfaAdminOnly):
    """Confirm setup with a code from the app. Returns recovery codes once, and fresh tokens."""
    throttle_scope = "mfa"

    def post(self, request):
        user = request.user
        if user.mfa_enabled:
            return error_response("Two-step sign-in is already on.", 400, "mfa_already_on")
        mfa.ensure_not_locked(user)
        codes = mfa.finish_setup(user, body_of(request).get("code"))
        if codes is None:
            mfa.record_failure(user)
            return error_response("That code didn't match. Make sure the app shows Shikhar Outdoor and try the newest code.", 400, "bad_code")
        mfa.clear_failures(user)
        revoke_all_tokens(user)  # sessions from before two-step must sign in again
        audit(request, "account.mfa_enable", target=f"user:{user.pk}")
        return Response({"recovery_codes": codes, **tokens_for(user, mfa=True), **mfa_status(user)})


class MfaDisableView(MfaAdminOnly):
    """Turn two-step off (or move to a new phone): needs a current code from this session."""
    throttle_scope = "mfa"

    def post(self, request):
        user = request.user
        if not user.mfa_enabled:
            return error_response("Two-step sign-in is already off.", 400, "mfa_already_off")
        if not session_passed_mfa(request):
            return error_response("Sign in again with your authenticator code first.", 403, "mfa_required")
        mfa.ensure_not_locked(user)
        if mfa.check_code(user, body_of(request).get("code")) is None:
            mfa.record_failure(user)
            return error_response("That code didn't work.", 400, "bad_code")
        mfa.clear_failures(user)
        mfa.turn_off(user)
        revoke_all_tokens(user)
        audit(request, "account.mfa_disable", target=f"user:{user.pk}")
        return Response({**tokens_for(user), **mfa_status(user)})


class MfaRecoveryCodesView(MfaAdminOnly):
    """New recovery codes (the old ones stop working). Needs a current authenticator code."""
    throttle_scope = "mfa"

    def post(self, request):
        user = request.user
        if not user.mfa_enabled or not session_passed_mfa(request):
            return error_response("Sign in again with your authenticator code first.", 403, "mfa_required")
        mfa.ensure_not_locked(user)
        if not mfa.verify_totp(user, body_of(request).get("code")):
            mfa.record_failure(user)
            return error_response("That code didn't work.", 400, "bad_code")
        mfa.clear_failures(user)
        plain, hashes = mfa.new_recovery_codes()
        user.recovery_codes = hashes
        user.save(update_fields=["recovery_codes"])
        audit(request, "account.mfa_recovery_codes", target=f"user:{user.pk}")
        return Response({"recovery_codes": plain, **mfa_status(user)})
