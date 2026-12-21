from django.contrib.auth.hashers import make_password
import tempfile
"""Security regression tests. Run with: python manage.py test shop"""
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.contrib import admin
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.hashers import check_password
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.cache import cache, caches
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import RequestFactory, override_settings
from django.test import TestCase as DjangoTestCase
from google.auth.exceptions import GoogleAuthError, TransportError
from PIL import Image
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from . import security
from .admin import CustomUserAdmin, OrderAdmin
from .models import (
    Cart, CartItem, Category, CustomUser, Order, OrderItem, Product,
    ProductImage, Review, Section, SupportMessage, SupportThread, UserProfile,
)
from .views import MAX_OPEN_ORDERS, REVIEW_LIST_CAP


class TestCase(DjangoTestCase):
    """Every test starts with empty in-memory flood counters (shop/throttles.py),
    as the database cache already does through each test's rollback."""

    def _pre_setup(self):
        super()._pre_setup()
        caches["throttle"].clear()

PASSWORD = "Tr3k!mountain99"
NEW_PASSWORD = "N3w!summit-route77"
ADDRESS = {"full_name": "Asha Rai", "phone": "9812345678", "address": "Thamel street 1", "city": "Kathmandu"}
NO_THROTTLE = {k: "100000/minute" for k in ("login", "register", "google_login", "token_refresh", "checkout", "change_password")}

# Real password hashing takes most of a second per user, which these tests don't need.
fast_hashing = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def setUpModule():
    fast_hashing.enable()


def tearDownModule():
    fast_hashing.disable()


def image_bytes(fmt="PNG"):
    out = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(out, fmt)
    return out.getvalue()


def google_claims(email, **extra):
    return {"iss": "accounts.google.com", "email": email, "email_verified": True,
            "given_name": "Gita", "family_name": "Lama", **extra}


class ShopTestCase(TestCase):
    """Fixtures plus a fresh cache, with the scoped limits out of the way.

    Tests about the limits themselves restore the real rates.
    """

    def setUp(self):
        cache.clear()
        patcher = mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, NO_THROTTLE)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.section, _ = Section.objects.get_or_create(name="Jackets")
        self.category, _ = Category.objects.get_or_create(name="Men")
        self.product = Product.objects.create(
            name="Shell", section=self.section, category=self.category, price="1000", stock=6,
            sizes="S,M,L", colors="Snow,Flag blue",
        )
        self.alice = self.make_user("alice")
        self.bob = self.make_user("bob")
        self.admin_user = self.make_user("boss", role="admin")

    def make_user(self, name, **kwargs):
        return CustomUser.objects.create_user(name, f"{name}@example.test", PASSWORD, **kwargs)

    def client_for(self, user=None):
        client = APIClient()
        if user:
            token = str(RefreshToken.for_user(user).access_token)
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    def with_token(self, access):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return client

    def login(self, username="alice@example.test", password=PASSWORD):
        return APIClient().post("/api/login/", {"username": username, "password": password}, format="json")

    def google_login(self, email):
        with override_settings(GOOGLE_CLIENT_ID="x"):
            with mock.patch("shop.views.id_token.verify_oauth2_token", return_value=google_claims(email)):
                response = APIClient().post("/api/google-login/", {"token": "t"}, format="json")
        return response

    def add_to_cart(self, client, **kwargs):
        body = {"product_id": self.product.pk, "size": "M", "quantity": 1, **kwargs}
        return client.post("/api/cart/items/", body, format="json")

    def place_order(self, user, status=None, quantity=1):
        order = Order.objects.create(
            user=user, order_number=f"T-{Order.objects.count()}", subtotal="1000", total="1000",
            estimated_delivery="2026-12-01", status=status or "Order Placed",
        )
        OrderItem.objects.create(order=order, product=self.product, name="Shell", price="1000", size="M", quantity=quantity)
        return order


class AccessGuarantees(ShopTestCase):
    def test_private_endpoints_refuse_anonymous(self):
        for path in ("users/", "admin/orders/", "orders/", "cart/", "profile/", "profile/extended/"):
            self.assertEqual(APIClient().get("/api/" + path).status_code, 401, path)

    def test_admin_endpoints_refuse_customers(self):
        client = self.client_for(self.alice)
        for path in ("users/", "admin/orders/"):
            self.assertEqual(client.get("/api/" + path).status_code, 403, path)
        self.assertEqual(client.post("/api/add-product/", {}, format="json").status_code, 403)
        self.assertEqual(client.patch(f"/api/products/{self.product.pk}/", {"price": "1"}, format="json").status_code, 403)
        self.assertEqual(client.delete(f"/api/products/{self.product.pk}/").status_code, 403)

    def test_customers_cannot_reach_each_others_orders_or_cart(self):
        self.place_order(self.alice)
        self.assertEqual(self.client_for(self.bob).get("/api/orders/").json(), [])
        self.add_to_cart(self.client_for(self.alice))
        self.assertEqual(self.client_for(self.bob).get("/api/cart/").json()["items"], [])

    def test_client_prices_and_status_are_ignored(self):
        client = self.client_for(self.alice)
        self.add_to_cart(client, price="1")
        response = client.post("/api/orders/", {
            **ADDRESS, "total": "1", "subtotal": "1", "shipping_fee": "0", "status": "Delivered", "order_number": "X",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["subtotal"], "1000.00")
        self.assertEqual(response.json()["total"], "1150.00")
        self.assertEqual(response.json()["status"], "Order Placed")
        self.assertNotEqual(response.json()["order_number"], "X")

    def test_registration_and_profile_cannot_raise_privileges(self):
        response = APIClient().post("/api/register/", {
            "email": "mal@example.test", "password": PASSWORD, "role": "admin", "is_staff": True, "is_superuser": True,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        user = CustomUser.objects.get(email="mal@example.test")
        self.assertEqual((user.role, user.is_staff, user.is_superuser), ("user", False, False))
        self.client_for(user).patch("/api/profile/", {"role": "admin", "is_staff": True}, format="json")
        user.refresh_from_db()
        self.assertEqual((user.role, user.is_staff), ("user", False))


class PreHijack(ShopTestCase):
    """H1: registering someone else's email must not give a way into their account."""

    def test_email_is_read_only_on_profile(self):
        client = self.client_for(self.alice)
        response = client.patch("/api/profile/", {"email": "target@example.test", "first_name": "A"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "alice@example.test")
        self.alice.refresh_from_db()
        self.assertEqual((self.alice.email, self.alice.first_name), ("alice@example.test", "A"))

    def test_put_on_profile_does_not_need_or_change_email(self):
        response = self.client_for(self.alice).put("/api/profile/", {"username": "alice2"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.alice.refresh_from_db()
        self.assertEqual((self.alice.email, self.alice.username), ("alice@example.test", "alice2"))

    def test_new_accounts_start_unverified(self):
        APIClient().post("/api/register/", {"email": "new@example.test", "password": PASSWORD}, format="json")
        self.assertFalse(CustomUser.objects.get(email="new@example.test").email_verified)

    def test_google_signup_is_verified_and_has_no_password(self):
        response = self.google_login("fresh@example.test")
        self.assertEqual(response.status_code, 200)
        user = CustomUser.objects.get(email="fresh@example.test")
        self.assertTrue(user.email_verified)
        self.assertFalse(user.has_usable_password())
        self.assertIsNotNone(user.last_login)

    def test_first_google_login_ends_the_squatters_access(self):
        attacker = APIClient().post("/api/register/", {"email": "victim@example.test", "password": PASSWORD}, format="json").json()
        response = self.google_login("victim@example.test")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["id"], attacker["user"]["id"])

        victim = CustomUser.objects.get(email="victim@example.test")
        self.assertTrue(victim.email_verified)
        self.assertFalse(victim.has_usable_password())
        self.assertEqual(self.login("victim@example.test").status_code, 400)
        self.assertEqual(self.with_token(attacker["access"]).get("/api/orders/").status_code, 401)
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": attacker["refresh"]}, format="json").status_code, 401)
        self.assertEqual(self.with_token(response.json()["access"]).get("/api/orders/").status_code, 200)

    def test_rotated_refresh_tokens_are_revoked_too(self):
        attacker = self.login().json()
        rotated = APIClient().post("/api/token/refresh/", {"refresh": attacker["refresh"]}, format="json").json()
        self.google_login("alice@example.test")
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": rotated["refresh"]}, format="json").status_code, 401)

    def test_verified_user_keeps_password_and_other_sessions(self):
        """M6: the old last_login test wiped real users' passwords on every Google login."""
        self.assertEqual(self.google_login("alice@example.test").status_code, 200)
        self.alice.refresh_from_db()
        self.alice.set_password(PASSWORD)
        self.alice.save()
        session = self.login().json()

        self.assertEqual(self.google_login("alice@example.test").status_code, 200)

        self.alice.refresh_from_db()
        self.assertTrue(self.alice.has_usable_password())
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.with_token(session["access"]).get("/api/profile/").status_code, 200)
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": session["refresh"]}, format="json").status_code, 200)

    def test_existing_accounts_default_to_unverified(self):
        self.assertFalse(self.alice.email_verified)


class Sessions(ShopTestCase):
    def test_login_records_last_login(self):
        """M6"""
        self.assertIsNone(self.alice.last_login)
        self.assertEqual(self.login().status_code, 200)
        self.alice.refresh_from_db()
        self.assertIsNotNone(self.alice.last_login)

    def test_change_password_revokes_old_tokens_and_returns_new_ones(self):
        """H3"""
        old = self.login().json()
        other_device = self.login().json()
        response = self.with_token(old["access"]).post("/api/change-password/", {
            "old_password": PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD,
        }, format="json")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual({"detail", "access", "refresh", "user"}, set(body))

        for tokens in (old, other_device):
            self.assertEqual(self.with_token(tokens["access"]).get("/api/profile/").status_code, 401)
            self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": tokens["refresh"]}, format="json").status_code, 401)
        self.assertEqual(self.with_token(body["access"]).get("/api/profile/").status_code, 200)
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": body["refresh"]}, format="json").status_code, 200)
        self.assertEqual(self.login(password=NEW_PASSWORD).status_code, 200)

    def test_access_from_a_rotated_refresh_keeps_working(self):
        """CHECK_REVOKE_TOKEN must not end sessions at each 30 minute refresh."""
        first = self.login().json()
        second = APIClient().post("/api/token/refresh/", {"refresh": first["refresh"]}, format="json").json()
        third = APIClient().post("/api/token/refresh/", {"refresh": second["refresh"]}, format="json").json()
        self.assertEqual(self.with_token(second["access"]).get("/api/profile/").status_code, 200)
        self.assertEqual(self.with_token(third["access"]).get("/api/profile/").status_code, 200)

    def test_tokens_from_before_this_release_are_refused_once(self):
        """Old tokens carry no password claim, so those users sign in again after deploy."""
        token = RefreshToken.for_user(self.alice)
        del token["hash_password"]
        access = token.access_token
        self.assertEqual(self.with_token(str(access)).get("/api/profile/").status_code, 401)

    def test_admin_changing_a_password_ends_access_tokens(self):
        tokens = self.login().json()
        self.alice.set_password(NEW_PASSWORD)
        self.alice.save()
        self.assertEqual(self.with_token(tokens["access"]).get("/api/profile/").status_code, 401)

    def test_change_password_needs_the_old_one(self):
        response = self.client_for(self.alice).post("/api/change-password/", {
            "old_password": "wrong", "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.login().status_code, 200)

    def test_logout_blacklists_refresh_token(self):
        tokens = self.login().json()
        response = APIClient().post("/api/logout/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": tokens["refresh"]}, format="json").status_code, 401)

    def test_logout_ignores_a_stale_access_token(self):
        tokens = self.login().json()
        client = self.with_token("expired-or-garbage")
        self.assertEqual(client.post("/api/logout/", {"refresh": tokens["refresh"]}, format="json").status_code, 200)

    def test_logout_bad_input_is_a_400(self):
        for body in ({}, {"refresh": ""}, {"refresh": 5}, {"refresh": "garbage"}, [1]):
            self.assertEqual(APIClient().post("/api/logout/", body, format="json").status_code, 400, body)

    def test_second_logout_is_a_400_not_a_500(self):
        tokens = self.login().json()
        APIClient().post("/api/logout/", {"refresh": tokens["refresh"]}, format="json")
        response = APIClient().post("/api/logout/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "invalid_token")

    def test_revoke_all_tokens_can_run_twice(self):
        RefreshToken.for_user(self.alice)
        security.revoke_all_tokens(self.alice)
        security.revoke_all_tokens(self.alice)
        self.assertEqual(BlacklistedToken.objects.filter(token__user=self.alice).count(),
                         OutstandingToken.objects.filter(user=self.alice).count())

    def test_refresh_for_deleted_user_is_a_401(self):
        token = str(RefreshToken.for_user(self.bob))
        self.bob.delete()
        self.assertEqual(APIClient().post("/api/token/refresh/", {"refresh": token}, format="json").status_code, 401)

    def test_inactive_user_gets_no_google_tokens(self):
        """L3"""
        self.alice.is_active = False
        self.alice.save()
        response = self.google_login("alice@example.test")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "account_inactive")
        self.assertNotIn("access", response.json())
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.has_usable_password())

    def test_unknown_login_pays_for_a_hash(self):
        """M5: the unknown-user path must do the same work as a wrong password."""
        with mock.patch("shop.serializers.make_password") as hasher:
            self.assertEqual(self.login("ghost@example.test").status_code, 400)
        hasher.assert_called_once_with(PASSWORD)

    def test_unknown_and_wrong_password_look_the_same(self):
        self.assertEqual(self.login("ghost@example.test").json(), self.login(password="wrong-one").json())

    def test_password_checked_against_name_at_registration(self):
        """L4"""
        response = APIClient().post("/api/register/", {
            "email": "rameshkumar@example.test", "password": "rameshkumar1", "first_name": "Ramesh",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())

    def test_weak_passwords_still_rejected(self):
        response = APIClient().post("/api/register/", {"email": "w@example.test", "password": "password"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_user_payload_keeps_admin_flags_the_frontend_reads(self):
        """L5 was left alone: frontend/src/api/normalize.js reads is_staff and is_superuser."""
        user = self.login().json()["user"]
        self.assertIn("is_staff", user)
        self.assertIn("is_superuser", user)


class Throttling(TestCase):
    """H2, with the real rates."""

    def setUp(self):
        cache.clear()
        self.section, _ = Section.objects.get_or_create(name="Jackets")
        self.user = CustomUser.objects.create_user("carol", "carol@example.test", PASSWORD)

    def statuses(self, path, body, times, client=None, **extra):
        client = client or APIClient()
        return [client.post(path, body, format="json", **extra).status_code for _ in range(times)]

    def test_login_limit(self):
        codes = self.statuses("/api/login/", {"username": "nobody", "password": "x"}, 6)
        self.assertEqual(codes, [400] * 5 + [429])

    def test_register_limit(self):
        client = APIClient()
        codes = [client.post("/api/register/", {"email": f"u{i}@example.test", "password": PASSWORD}, format="json").status_code
                 for i in range(11)]
        self.assertEqual(codes, [201] * 10 + [429])

    def test_google_limit(self):
        with mock.patch("shop.views.id_token.verify_oauth2_token", side_effect=ValueError):
            with override_settings(GOOGLE_CLIENT_ID="x"):
                codes = self.statuses("/api/google-login/", {"token": "t"}, 11)
        self.assertEqual(codes, [400] * 10 + [429])

    def test_refresh_limit(self):
        codes = self.statuses("/api/token/refresh/", {"refresh": "garbage"}, 31)
        self.assertEqual(codes, [401] * 30 + [429])

    def test_checkout_limit_counts_posts_but_not_reads(self):
        client = APIClient()
        client.force_authenticate(self.user)
        self.assertEqual(self.statuses("/api/orders/", {}, 10, client), [400] * 10)
        self.assertEqual(client.get("/api/orders/").status_code, 200)
        self.assertEqual(client.post("/api/orders/", {}, format="json").status_code, 429)
        self.assertEqual(client.get("/api/orders/").status_code, 200)

    def test_forged_forwarded_for_prefix_does_not_dodge_the_limit(self):
        drf = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        with override_settings(REST_FRAMEWORK=drf):
            self.assertEqual(api_settings.NUM_PROXIES, 1)
            client = APIClient()
            codes = [client.post("/api/login/", {"username": "n", "password": "x"}, format="json",
                                 HTTP_X_FORWARDED_FOR=f"10.0.0.{i}, 203.0.113.7").status_code for i in range(6)]
        self.assertEqual(codes, [400] * 5 + [429])

    def test_different_clients_have_separate_limits(self):
        drf = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        with override_settings(REST_FRAMEWORK=drf):
            self.statuses("/api/login/", {"username": "n", "password": "x"}, 6, HTTP_X_FORWARDED_FOR="203.0.113.7")
            other = self.statuses("/api/login/", {"username": "n", "password": "x"}, 1, HTTP_X_FORWARDED_FOR="203.0.113.8")
        self.assertEqual(other, [400])

    def test_cache_is_shared_and_large_enough(self):
        self.assertEqual(settings.CACHES["default"]["BACKEND"], "django.core.cache.backends.db.DatabaseCache")
        self.assertGreater(settings.CACHES["default"]["OPTIONS"]["MAX_ENTRIES"], 1000)

    def num_proxies_for(self, **env):
        code = ("import django; from django.conf import settings; django.setup();"
                "print(settings.REST_FRAMEWORK['NUM_PROXIES'])")
        full_env = {**os.environ, "DJANGO_SETTINGS_MODULE": "shikharOutdoor.settings", "SECRET_KEY": "x" * 60,
                    "NUM_PROXIES": "", "DATABASE_URL": "postgresql://u:p@127.0.0.1:5432/unused", **env}
        out = subprocess.run([sys.executable, "-c", code], env=full_env, capture_output=True, text=True,
                             cwd=Path(settings.BASE_DIR), check=True)
        return out.stdout.strip()

    def test_num_proxies_defaults(self):
        self.assertEqual(self.num_proxies_for(DEBUG="False"), "1")
        self.assertEqual(self.num_proxies_for(DEBUG="True"), "None")
        self.assertEqual(self.num_proxies_for(DEBUG="False", NUM_PROXIES="2"), "2")


class LoginLockout(ShopTestCase):
    def fail(self, times, username="alice@example.test"):
        return [self.login(username, "wrong-one") for _ in range(times)]

    def test_locks_after_repeated_failures_even_with_the_right_password(self):
        responses = self.fail(security.LOGIN_LOCKOUT_ATTEMPTS)
        self.assertEqual({r.status_code for r in responses}, {400})
        locked = self.login()
        self.assertEqual(locked.status_code, 429)
        self.assertEqual(locked.json()["code"], "account_locked")
        self.assertEqual(locked["Retry-After"], str(security.LOGIN_LOCKOUT_SECONDS))

    def test_lock_covers_email_and_username_together(self):
        self.fail(5)
        self.fail(5, "alice")
        self.assertEqual(self.login("alice", PASSWORD).status_code, 429)

    def test_success_clears_the_count(self):
        self.fail(security.LOGIN_LOCKOUT_ATTEMPTS - 1)
        self.assertEqual(self.login().status_code, 200)
        self.fail(security.LOGIN_LOCKOUT_ATTEMPTS - 1)
        self.assertEqual(self.login().status_code, 200)

    def test_other_accounts_are_unaffected(self):
        self.fail(security.LOGIN_LOCKOUT_ATTEMPTS)
        self.assertEqual(self.login("bob@example.test").status_code, 200)

    def test_lock_expires(self):
        self.fail(security.LOGIN_LOCKOUT_ATTEMPTS)
        cache.clear()
        self.assertEqual(self.login().status_code, 200)

    def test_unknown_names_lock_the_same_way(self):
        self.fail(security.LOGIN_LOCKOUT_ATTEMPTS, "Ghost@Example.test")
        response = self.login("ghost@example.test", "wrong-one")
        self.assertEqual(response.status_code, 429)


class CartRules(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.client_for(self.alice)

    def test_rejects_size_the_product_does_not_come_in(self):
        response = self.add_to_cart(self.client, size="Z9")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "bad_size")
        self.assertFalse(CartItem.objects.exists())

    def test_long_size_is_rejected_not_truncated(self):
        self.product.sizes = "S"
        self.product.save()
        self.assertEqual(self.add_to_cart(self.client, size="S" + " x" * 20).status_code, 400)

    def test_product_without_listed_sizes_uses_the_shops_defaults(self):
        accessories, _ = Section.objects.get_or_create(name="Accessories")
        beanie = Product.objects.create(name="Beanie", section=accessories, price="10", stock=5)
        self.assertEqual(self.add_to_cart(self.client, product_id=beanie.pk, size="One size").status_code, 201)
        self.assertEqual(self.add_to_cart(self.client, product_id=beanie.pk, size="M").status_code, 400)
        plain = Product.objects.create(name="Plain", section=self.section, price="10", stock=5)
        self.assertEqual(self.add_to_cart(self.client, product_id=plain.pk, size="XL").status_code, 201)

    def test_total_per_product_is_capped_across_lines(self):
        self.assertEqual(self.add_to_cart(self.client, size="S", quantity=6).status_code, 201)
        response = self.add_to_cart(self.client, size="M", quantity=5)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "quantity_limit")
        self.assertEqual(self.add_to_cart(self.client, size="M", quantity=4).status_code, 201)

    def test_same_line_is_capped_too(self):
        self.add_to_cart(self.client, quantity=8)
        self.assertEqual(self.add_to_cart(self.client, quantity=3).status_code, 400)
        self.assertEqual(CartItem.objects.get().quantity, 8)

    def test_bad_quantities(self):
        for quantity in (-1, 0, 11, 10 ** 9, "x", None):
            self.assertEqual(self.add_to_cart(self.client, quantity=quantity).status_code, 400, quantity)

    def test_color_is_stored_in_the_products_spelling_and_returned(self):
        response = self.add_to_cart(self.client, color="flag BLUE")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["items"][0]["color"], "Flag blue")

    def test_color_outside_the_product_is_rejected(self):
        response = self.add_to_cart(self.client, color="Hot pink")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "bad_color")

    def test_color_must_be_text(self):
        self.assertEqual(self.add_to_cart(self.client, color=["Snow"]).status_code, 400)

    def test_blank_color_stays_valid(self):
        self.assertEqual(self.add_to_cart(self.client).json()["items"][0]["color"], "")
        self.assertEqual(self.add_to_cart(self.client, color="").status_code, 201)
        self.assertEqual(CartItem.objects.get().quantity, 2)

    def test_null_and_spaces_count_as_blank_color(self):
        self.assertEqual(self.add_to_cart(self.client, color=None).json()["items"][0]["color"], "")
        self.assertEqual(self.add_to_cart(self.client, color="  ").status_code, 201)
        self.assertEqual(CartItem.objects.get().quantity, 2)

    def test_longest_listed_options_fit_the_columns(self):
        size, color = "S" * 120, "C" * 200
        self.product.sizes, self.product.colors = size, color
        self.product.save()
        self.assertEqual(self.add_to_cart(self.client, size=size, color=color).status_code, 201)
        order = self.client.post("/api/orders/", ADDRESS, format="json")
        self.assertEqual(order.status_code, 201)
        self.assertEqual(order.json()["items"][0]["color"], color)

    def test_colors_are_separate_lines(self):
        self.add_to_cart(self.client, color="Snow")
        self.add_to_cart(self.client, color="Flag blue")
        self.add_to_cart(self.client, color="Snow")
        self.assertEqual(sorted(CartItem.objects.values_list("color", "quantity")), [("Flag blue", 1), ("Snow", 2)])

    def test_cart_unique_constraint_includes_color(self):
        cart = Cart.objects.create(user=self.bob)
        CartItem.objects.create(cart=cart, product=self.product, size="M", color="Snow")
        CartItem.objects.create(cart=cart, product=self.product, size="M", color="")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CartItem.objects.create(cart=cart, product=self.product, size="M", color="Snow")


class Checkout(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.client_for(self.alice)
        self.cart = Cart.objects.create(user=self.alice)

    def line(self, quantity=1, size="M", color=""):
        return CartItem.objects.create(cart=self.cart, product=self.product, size=size, color=color, quantity=quantity)

    def checkout(self):
        return self.client.post("/api/orders/", ADDRESS, format="json")

    def test_stock_is_checked_on_the_sum_of_lines(self):
        self.line(5, "S")
        self.line(5, "M")
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "out_of_stock")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 6)
        self.assertFalse(Order.objects.exists())

    def test_stock_drops_once_by_the_sum(self):
        self.line(2, "S")
        self.line(3, "M")
        self.assertEqual(self.checkout().status_code, 201)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        self.assertFalse(self.cart.items.exists())

    def test_old_cart_row_with_bad_size_fails_cleanly(self):
        self.line(1, "Z0")
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "bad_size")

    def test_old_cart_row_with_bad_color_fails_cleanly(self):
        self.line(1, "M", "Hot pink")
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "bad_color")

    def test_quantity_cap_at_checkout(self):
        self.product.stock = 100
        self.product.save()
        self.line(6, "S")
        self.line(6, "M")
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "quantity_limit")

    def test_color_reaches_the_order(self):
        self.line(1, "M", "Snow")
        response = self.checkout()
        self.assertEqual(response.json()["items"][0]["color"], "Snow")
        self.assertEqual(OrderItem.objects.get().color, "Snow")

    def test_blank_color_checkout_still_works(self):
        self.line(1, "M")
        self.assertEqual(self.checkout().json()["items"][0]["color"], "")

    def test_open_order_limit(self):
        for _ in range(MAX_OPEN_ORDERS):
            self.place_order(self.alice)
        self.line(1)
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "too_many_open_orders")

    def test_closed_orders_do_not_count_as_open(self):
        for _ in range(MAX_OPEN_ORDERS):
            self.place_order(self.alice, status="Delivered")
        self.place_order(self.alice, status="Cancelled")
        self.line(1)
        self.assertEqual(self.checkout().status_code, 201)

    def test_another_customers_orders_do_not_count(self):
        for _ in range(MAX_OPEN_ORDERS):
            self.place_order(self.bob)
        self.line(1)
        self.assertEqual(self.checkout().status_code, 201)

    def test_empty_cart(self):
        self.assertEqual(self.checkout().json()["code"], "cart_empty")


class Cancellation(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.client_for(self.admin_user)

    def set_status(self, order, status):
        return self.admin.patch(f"/api/admin/orders/{order.pk}/", {"status": status}, format="json")

    def stock(self):
        self.product.refresh_from_db()
        return self.product.stock

    def test_cancelling_restores_stock(self):
        order = self.place_order(self.alice, quantity=3)
        response = self.set_status(order, "Cancelled")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "Cancelled")
        self.assertEqual(self.stock(), 9)

    def test_cancelling_twice_restores_once(self):
        order = self.place_order(self.alice, quantity=3)
        self.set_status(order, "Cancelled")
        self.assertEqual(self.set_status(order, "Cancelled").status_code, 200)
        self.assertEqual(self.stock(), 9)

    def test_cancelled_order_cannot_be_reopened(self):
        order = self.place_order(self.alice)
        self.set_status(order, "Cancelled")
        response = self.set_status(order, "Confirmed")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "order_cancelled")
        order.refresh_from_db()
        self.assertEqual(order.status, "Cancelled")

    def test_delivered_order_cannot_be_cancelled(self):
        order = self.place_order(self.alice, status="Delivered")
        response = self.set_status(order, "Cancelled")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "cannot_cancel")
        self.assertEqual(self.stock(), 6)

    def test_deleted_product_does_not_break_cancelling(self):
        order = self.place_order(self.alice)
        self.product.delete()
        self.assertEqual(self.set_status(order, "Cancelled").status_code, 200)

    def test_existing_stages_keep_their_index(self):
        order = self.place_order(self.alice)
        for index, stage in enumerate(["Order Placed", "Confirmed", "Packed", "Out for Delivery", "Delivered"]):
            response = self.set_status(order, stage)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status_index"], index)

    def test_cancelled_order_index_stays_in_range(self):
        order = self.place_order(self.alice)
        self.assertEqual(self.set_status(order, "Cancelled").json()["status_index"], 0)

    def test_customers_cannot_cancel_through_the_admin_route(self):
        order = self.place_order(self.alice)
        client = self.client_for(self.alice)
        self.assertEqual(client.patch(f"/api/admin/orders/{order.pk}/", {"status": "Cancelled"}, format="json").status_code, 403)

    def test_bad_status_and_list_body(self):
        order = self.place_order(self.alice)
        self.assertEqual(self.set_status(order, "Nope").status_code, 400)
        self.assertEqual(self.admin.patch(f"/api/admin/orders/{order.pk}/", [1], format="json").status_code, 400)
        self.assertEqual(self.admin.patch("/api/admin/orders/99999/", {"status": "Confirmed"}, format="json").status_code, 404)

    def django_admin_save(self, order, status):
        request = RequestFactory().post("/")
        request.user = self.admin_user
        request.session = {}
        request._messages = FallbackStorage(request)
        order_admin = OrderAdmin(Order, AdminSite())
        order.status = status
        order_admin.save_model(request, order, SimpleNamespace(changed_data=["status"]), True)
        order.refresh_from_db()
        return order

    def test_django_admin_cancel_restores_stock(self):
        order = self.django_admin_save(self.place_order(self.alice, quantity=2), "Cancelled")
        self.assertEqual(order.status, "Cancelled")
        self.assertEqual(self.stock(), 8)

    def test_django_admin_cannot_reopen_or_cancel_delivered(self):
        cancelled = self.place_order(self.alice, status="Cancelled")
        self.assertEqual(self.django_admin_save(cancelled, "Packed").status, "Cancelled")
        delivered = self.place_order(self.alice, status="Delivered")
        self.assertEqual(self.django_admin_save(delivered, "Cancelled").status, "Delivered")
        self.assertEqual(self.stock(), 6)

    def test_django_admin_normal_status_change(self):
        self.assertEqual(self.django_admin_save(self.place_order(self.alice), "Packed").status, "Packed")


@override_settings(STORAGES={
    **settings.STORAGES,
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
})
class Uploads(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.client_for(self.alice)
        self.admin = self.client_for(self.admin_user)

    def avatar(self, name, content, content_type="image/png"):
        upload = SimpleUploadedFile(name, content, content_type)
        return self.client.patch("/api/profile/extended/", {"avatar": upload}, format="multipart")

    def product_image(self, name, content, content_type="image/png"):
        upload = SimpleUploadedFile(name, content, content_type)
        return self.admin.post(f"/api/products/{self.product.pk}/images/", {"images": [upload]}, format="multipart")

    def test_good_avatars_get_a_generated_name(self):
        for fmt, ext in (("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")):
            response = self.avatar("my holiday.png", image_bytes(fmt))
            self.assertEqual(response.status_code, 200, fmt)
            name = UserProfile.objects.get(user=self.alice).avatar.name
            self.assertRegex(name, rf"^avatars/[0-9a-f]{{32}}\.{ext}$")

    def test_avatar_formats_outside_the_list_are_rejected(self):
        for fmt, name in (("GIF", "a.gif"), ("BMP", "a.bmp"), ("TIFF", "a.tiff")):
            self.assertEqual(self.avatar(name, image_bytes(fmt)).status_code, 400, fmt)

    def test_avatar_disguised_as_png_is_rejected(self):
        self.assertEqual(self.avatar("a.png", image_bytes("GIF")).status_code, 400)

    def test_avatar_that_is_not_an_image_is_rejected(self):
        self.assertEqual(self.avatar("x.html", b"<script>alert(1)</script>").status_code, 400)
        self.assertEqual(self.avatar("x.png", b"<script>alert(1)</script>").status_code, 400)

    def test_oversized_avatar_is_rejected(self):
        big = image_bytes("PNG") + b"\0" * (security.MAX_IMAGE_BYTES + 1)
        response = self.avatar("big.png", big)
        self.assertEqual(response.status_code, 400)
        self.assertIn("avatar", response.json())
        self.assertFalse(UserProfile.objects.filter(user=self.alice).exclude(avatar="").exclude(avatar=None).exists())

    def test_avatar_can_be_cleared_and_other_fields_still_save(self):
        self.avatar("a.png", image_bytes())
        response = self.client.patch("/api/profile/extended/", {"avatar": None, "city": "Pokhara"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["avatar"])

    def test_product_image_gets_real_extension_and_generated_name(self):
        response = self.product_image("../../evil.png", image_bytes("WEBP"))
        self.assertEqual(response.status_code, 201)
        self.assertRegex(ProductImage.objects.get().image.name, r"^products/[0-9a-f]{32}\.webp$")

    def test_html_with_forged_type_is_rejected_for_products(self):
        response = self.product_image("../../evil.html", b"<script>alert(document.domain)</script>")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "bad_image")
        self.assertFalse(ProductImage.objects.exists())

    def test_gif_with_forged_type_is_rejected_for_products(self):
        self.assertEqual(self.product_image("x.png", image_bytes("GIF")).status_code, 400)

    def test_oversized_product_image_is_rejected(self):
        self.assertEqual(self.product_image("x.png", image_bytes() + b"\0" * security.MAX_IMAGE_BYTES).status_code, 400)

    def test_add_product_checks_images_before_creating_anything(self):
        before = Product.objects.count()
        response = self.admin.post("/api/add-product/", {
            "name": "New", "section": "Jackets", "price": "10", "stock": 1,
            "images": [SimpleUploadedFile("x.png", b"not an image", "image/png")],
        }, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Product.objects.count(), before)

    def test_add_product_with_real_image(self):
        response = self.admin.post("/api/add-product/", {
            "name": "New", "section": "Jackets", "price": "10", "stock": 1,
            "images": [SimpleUploadedFile("x.png", image_bytes("JPEG"), "image/png")],
        }, format="multipart")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(ProductImage.objects.get().image.name.endswith(".jpg"))

    def test_look_photo_is_checked_and_renamed(self):
        other = Product.objects.create(name="Other", section=self.section, price="10", stock=1)
        pieces = json.dumps([{"product_id": self.product.pk}, {"product_id": other.pk}])
        bad = self.admin.post("/api/looks/", {"title": "t", "pieces": pieces,
                                              "photo": SimpleUploadedFile("x.png", image_bytes("GIF"), "image/png")}, format="multipart")
        self.assertEqual(bad.status_code, 400)
        good = self.admin.post("/api/looks/", {"title": "t", "pieces": pieces,
                                               "photo": SimpleUploadedFile("x.png", image_bytes("PNG"), "image/png")}, format="multipart")
        self.assertEqual(good.status_code, 201)
        self.assertRegex(good.json()["photo"], r"looks/[0-9a-f]{32}\.png$")

    def test_clean_image_rewinds_the_file(self):
        upload = SimpleUploadedFile("x.png", image_bytes())
        security.clean_image(upload)
        self.assertEqual(upload.read(4), b"\x89PNG")


class Content(ShopTestCase):
    def deliver_to(self, user):
        return self.place_order(user, status="Delivered")

    def review(self, user, **kwargs):
        body = {"rating": 5, "text": "Kept me dry on the pass.", **kwargs}
        return self.client_for(user).post(f"/api/products/{self.product.pk}/reviews/", body, format="json")

    def test_review_needs_a_delivered_order_for_that_product(self):
        response = self.review(self.alice)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "purchase_required")

        self.place_order(self.alice, status="Packed")
        self.assertEqual(self.review(self.alice).status_code, 403)

        other = Product.objects.create(name="Other", section=self.section, price="10", stock=1)
        order = self.place_order(self.alice, status="Delivered")
        order.items.update(product=other)
        self.assertEqual(self.review(self.alice).status_code, 403)

        self.deliver_to(self.alice)
        self.assertEqual(self.review(self.alice).status_code, 201)

    def test_another_customers_order_does_not_count(self):
        self.deliver_to(self.bob)
        self.assertEqual(self.review(self.alice).status_code, 403)

    def test_author_is_set_by_the_server(self):
        self.alice.first_name = "Alice"
        self.alice.last_name = "Gurung"
        self.alice.save()
        self.deliver_to(self.alice)
        response = self.review(self.alice, author="Shikhar Official")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["author"], "Alice")
        self.assertEqual(Review.objects.get().author, "Alice")

    def test_author_never_falls_back_to_username(self):
        self.deliver_to(self.alice)
        self.assertEqual(self.review(self.alice).json()["author"], "Verified customer")

    def test_long_first_name_fits_the_author_column(self):
        self.alice.first_name = "A" * 150
        self.alice.save()
        self.deliver_to(self.alice)
        self.assertEqual(len(self.review(self.alice).json()["author"]), 100)

    def test_second_review_is_refused(self):
        self.deliver_to(self.alice)
        self.review(self.alice)
        response = self.review(self.alice)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "already_reviewed")

    def test_review_length_and_rating(self):
        self.deliver_to(self.alice)
        self.assertEqual(self.review(self.alice, text="x" * 2001).status_code, 400)
        self.assertEqual(self.review(self.alice, rating=6).status_code, 400)

    def test_review_list_is_a_capped_array(self):
        users = [CustomUser(username=f"r{i}", email=f"r{i}@example.test") for i in range(REVIEW_LIST_CAP + 5)]
        CustomUser.objects.bulk_create(users)
        Review.objects.bulk_create([
            Review(product=self.product, user=u, author="x", rating=5, text="ok")
            for u in CustomUser.objects.filter(username__startswith="r")
        ])
        data = APIClient().get(f"/api/products/{self.product.pk}/reviews/").json()
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), REVIEW_LIST_CAP)

    def test_bio_and_product_lengths(self):
        response = self.client_for(self.alice).patch("/api/profile/extended/", {"bio": "b" * 1001}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client_for(self.admin_user).patch(
            f"/api/products/{self.product.pk}/", {"description": "d" * 5001}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client_for(self.admin_user).patch(
            f"/api/products/{self.product.pk}/", {"features": "f" * 5001}, format="json")
        self.assertEqual(response.status_code, 400)


class NoMore500s(ShopTestCase):
    """L1"""

    def test_register_without_usable_email(self):
        for body in ({"password": PASSWORD}, {"email": "", "password": PASSWORD}, {"email": "nope", "password": PASSWORD}):
            response = APIClient().post("/api/register/", body, format="json")
            self.assertEqual(response.status_code, 400, body)
            self.assertIn("email", response.json())

    def test_bad_price_filters(self):
        for query in ("min_price=abc", "max_price=abc", "min_price=NaN", "max_price=Infinity", "min_price=1e999", "min_price=-1"):
            self.assertEqual(APIClient().get(f"/api/products/?{query}").status_code, 400, query)

    def test_good_price_filter(self):
        data = APIClient().get("/api/products/?min_price=999.50&max_price=1000").json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(APIClient().get("/api/products/?min_price=1001").json()["count"], 0)

    def test_cart_bad_bodies(self):
        client = self.client_for(self.alice)
        for body in ({"product_id": "abc"}, {"product_id": None}, {"product_id": [1]}, {}, [1]):
            response = client.post("/api/cart/items/", body, format="json")
            self.assertEqual(response.status_code, 400, body)
        self.assertEqual(client.post("/api/cart/items/", {"product_id": 10 ** 30}, format="json").status_code, 404)

    def test_wrong_methods_on_cart_routes(self):
        client = self.client_for(self.alice)
        self.assertEqual(client.patch("/api/cart/items/", {}, format="json").status_code, 405)
        self.assertEqual(client.delete("/api/cart/items/").status_code, 405)

    def test_google_wrong_issuer(self):
        with override_settings(GOOGLE_CLIENT_ID="x"):
            with mock.patch("shop.views.id_token.verify_oauth2_token", side_effect=GoogleAuthError("Wrong issuer")):
                response = APIClient().post("/api/google-login/", {"token": "t"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_google_wrong_issuer_through_the_real_verifier(self):
        claims = google_claims("a@example.test", iss="https://evil.test")
        with override_settings(GOOGLE_CLIENT_ID="x"):
            with mock.patch("google.oauth2.id_token.verify_token", return_value=claims):
                response = APIClient().post("/api/google-login/", {"token": "t"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_google_outage_is_a_503(self):
        with override_settings(GOOGLE_CLIENT_ID="x"):
            with mock.patch("shop.views.id_token.verify_oauth2_token", side_effect=TransportError("down")):
                response = APIClient().post("/api/google-login/", {"token": "t"}, format="json")
        self.assertEqual(response.status_code, 503)

    def test_google_unverified_email_is_refused(self):
        claims = google_claims("a@example.test", email_verified=False)
        with override_settings(GOOGLE_CLIENT_ID="x"):
            with mock.patch("shop.views.id_token.verify_oauth2_token", return_value=claims):
                response = APIClient().post("/api/google-login/", {"token": "t"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_login_list_body(self):
        self.assertEqual(APIClient().post("/api/login/", [1], format="json").status_code, 400)

    def test_product_image_delete_with_bad_id(self):
        client = self.client_for(self.admin_user)
        for body in ({"image_id": "abc"}, {"image_id": None}, {}, [1]):
            response = client.delete(f"/api/products/{self.product.pk}/images/", body, format="json")
            self.assertEqual(response.status_code, 404, body)


class Constraints(ShopTestCase):
    """L2"""

    def test_email_is_unique_ignoring_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create_user("other", "ALICE@Example.test", PASSWORD)

    def test_blank_emails_may_repeat(self):
        CustomUser.objects.create_user("blank1", "", PASSWORD)
        CustomUser.objects.create_user("blank2", "", PASSWORD)

    def test_registering_a_taken_email_in_other_case_is_a_400(self):
        response = APIClient().post("/api/register/", {"email": "ALICE@example.test", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())

    def test_register_race_is_a_400(self):
        with mock.patch("shop.serializers.CustomUser.objects.create_user", side_effect=IntegrityError):
            response = APIClient().post("/api/register/", {"email": "race@example.test", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_category_and_section_names_are_unique(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Category.objects.create(name="Men")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Section.objects.create(name="Jackets")


class UserAdminRules(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.model_admin = admin.site._registry[CustomUser]
        self.staff = self.make_user("staffer", is_staff=True)
        self.superuser = CustomUser.objects.create_superuser("root", "root@example.test", PASSWORD)

    def request_as(self, user):
        request = RequestFactory().get("/admin/")
        request.user = user
        return request

    def grant_change_user(self):
        from django.contrib.auth.models import Permission
        self.staff.user_permissions.add(Permission.objects.get(codename="change_customuser"))
        self.staff = CustomUser.objects.get(pk=self.staff.pk)

    def test_admin_is_built_on_useradmin(self):
        self.assertIsInstance(self.model_admin, CustomUserAdmin)
        names = [f for _, opts in self.model_admin.fieldsets for f in opts["fields"]]
        self.assertIn("password", names)

    def test_only_superusers_can_edit_is_superuser(self):
        self.assertIn("is_superuser", self.model_admin.get_readonly_fields(self.request_as(self.staff)))
        self.assertIn("user_permissions", self.model_admin.get_readonly_fields(self.request_as(self.staff)))
        self.assertNotIn("is_superuser", self.model_admin.get_readonly_fields(self.request_as(self.superuser)))

    def test_staff_cannot_touch_superuser_accounts(self):
        self.grant_change_user()
        request = self.request_as(self.staff)
        self.assertFalse(self.model_admin.has_change_permission(request, self.superuser))
        self.assertTrue(self.model_admin.has_change_permission(request, self.alice))

    def test_superuser_can_set_a_password_through_the_admin(self):
        client = self.client_class()
        client.force_login(self.superuser)
        url = f"/admin/shop/customuser/{self.alice.pk}/password/"
        response = client.post(url, {"password1": NEW_PASSWORD, "password2": NEW_PASSWORD, "usable_password": "true"})
        self.assertEqual(response.status_code, 302)
        self.alice.refresh_from_db()
        self.assertTrue(check_password(NEW_PASSWORD, self.alice.password))

    def test_admin_pages_render(self):
        client = self.client_class()
        client.force_login(self.superuser)
        self.assertEqual(client.get("/admin/shop/customuser/").status_code, 200)
        self.assertEqual(client.get("/admin/shop/customuser/add/").status_code, 200)
        change = client.get(f"/admin/shop/customuser/{self.alice.pk}/change/")
        self.assertEqual(change.status_code, 200)
        self.assertContains(change, "email_verified")

    def test_admin_can_add_a_user(self):
        client = self.client_class()
        client.force_login(self.superuser)
        response = client.post("/admin/shop/customuser/add/", {
            "username": "added", "usable_password": "true", "password1": NEW_PASSWORD, "password2": NEW_PASSWORD,
            "email": "added@example.test", "role": "user",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CustomUser.objects.filter(email="added@example.test").exists())

    def test_admin_form_refuses_an_email_in_use(self):
        client = self.client_class()
        client.force_login(self.superuser)
        response = client.post("/admin/shop/customuser/add/", {
            "username": "added", "usable_password": "true", "password1": NEW_PASSWORD, "password2": NEW_PASSWORD,
            "email": "ALICE@example.test", "role": "user",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username="added").exists())

    def test_changing_email_in_admin_clears_verification(self):
        self.alice.email_verified = True
        self.alice.save()
        self.alice.email = "changed@example.test"
        self.model_admin.save_model(self.request_as(self.superuser), self.alice, SimpleNamespace(changed_data=["email"]), True)
        self.alice.refresh_from_db()
        self.assertFalse(self.alice.email_verified)


class HiddenUsernameMigration(ShopTestCase):
    def test_usernames_in_old_reviews_are_replaced(self):
        import importlib
        migration = importlib.import_module("shop.migrations.0016_hide_usernames_in_reviews")
        from django.apps import apps
        leaked = Review.objects.create(product=self.product, user=self.alice, author="alice", rating=5, text="t")
        named = Review.objects.create(product=self.product, user=self.bob, author="Bob K", rating=5, text="t")
        migration.hide_usernames(apps, None)
        leaked.refresh_from_db()
        named.refresh_from_db()
        self.assertEqual(leaked.author, "Verified customer")
        self.assertEqual(named.author, "Bob K")


@override_settings(MEDIA_ROOT=tempfile.gettempdir())
class HeroImageTests(ShopTestCase):
    def admin_client(self):
        client = APIClient()
        client.force_authenticate(CustomUser.objects.create_superuser("hero-admin", "hero-admin@example.test", PASSWORD))
        return client

    def upload(self, client, *contents):
        files = [SimpleUploadedFile(f"hero{i}.png", data, "image/png") for i, data in enumerate(contents)]
        return client.post("/api/hero-images/", {"images": files}, format="multipart")

    def test_anyone_can_read_them(self):
        response = APIClient().get("/api/hero-images/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_only_admins_can_change_them(self):
        self.assertEqual(self.upload(APIClient(), image_bytes()).status_code, 401)
        client = APIClient()
        client.force_authenticate(self.alice)
        self.assertEqual(self.upload(client, image_bytes()).status_code, 403)

    def test_admin_can_add_several_and_remove_one(self):
        client = self.admin_client()
        added = self.upload(client, image_bytes(), image_bytes("JPEG"))
        self.assertEqual(added.status_code, 201)
        self.assertEqual(len(added.json()), 2)
        removed = client.delete(f"/api/hero-images/{added.json()[0]['id']}/")
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(len(removed.json()), 1)

    def test_stops_at_the_limit(self):
        client = self.admin_client()
        self.assertEqual(self.upload(client, *[image_bytes()] * 8).status_code, 201)
        response = self.upload(client, image_bytes())
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "too_many_images")

    def test_rejects_a_file_that_is_not_an_image(self):
        self.assertEqual(self.upload(self.admin_client(), b"<html></html>").status_code, 400)


class DeleteUserTests(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.boss = CustomUser.objects.create_superuser("delete-boss", "delete-boss@example.test", PASSWORD)
        self.client_as_boss = APIClient()
        self.client_as_boss.force_authenticate(self.boss)

    def test_customers_cannot_delete_anyone(self):
        client = APIClient()
        client.force_authenticate(self.alice)
        self.assertEqual(client.delete(f"/api/users/{self.boss.pk}/").status_code, 403)
        self.assertEqual(APIClient().delete(f"/api/users/{self.alice.pk}/").status_code, 401)

    def test_admin_can_delete_a_customer_and_keeps_their_orders(self):
        order = Order.objects.create(user=self.alice, order_number="SKR-KEEP", subtotal=100, total=100, estimated_delivery="2026-12-01", **{k: v for k, v in ADDRESS.items() if k in ("full_name", "phone", "address", "city")})
        self.assertEqual(self.client_as_boss.delete(f"/api/users/{self.alice.pk}/").status_code, 204)
        self.assertFalse(CustomUser.objects.filter(pk=self.alice.pk).exists())
        order.refresh_from_db()
        self.assertIsNone(order.user)
        rows = self.client_as_boss.get("/api/admin/orders/").json()["results"]
        self.assertEqual(rows[0]["user_email"], "")

    def test_cannot_delete_yourself(self):
        response = self.client_as_boss.delete(f"/api/users/{self.boss.pk}/")
        self.assertEqual(response.json()["code"], "cannot_delete_self")

    def test_staff_cannot_delete_a_super_admin(self):
        staff = CustomUser.objects.create_user("delete-staff", "delete-staff@example.test", PASSWORD, is_staff=True)
        client = APIClient()
        client.force_authenticate(staff)
        self.assertEqual(client.delete(f"/api/users/{self.boss.pk}/").status_code, 403)


@override_settings(MEDIA_ROOT=tempfile.gettempdir())
class BlogTests(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.admin = APIClient()
        self.admin.force_authenticate(CustomUser.objects.create_superuser("blog-admin", "blog-admin@example.test", PASSWORD))

    def write(self, **extra):
        data = {"title": "Packing for Thorong La", "content": "First paragraph.", "published": "true", **extra}
        return self.admin.post("/api/blog/", data, format="multipart")

    def test_admin_can_publish_and_visitors_can_read(self):
        made = self.write(cover=SimpleUploadedFile("c.png", image_bytes(), "image/png"))
        self.assertEqual(made.status_code, 201)
        self.assertEqual(made.json()["slug"], "packing-for-thorong-la")
        self.assertTrue(made.json()["cover"])
        visitor = APIClient()
        self.assertEqual(len(visitor.get("/api/blog/").json()), 1)
        self.assertEqual(visitor.get("/api/blog/packing-for-thorong-la/").status_code, 200)

    def test_drafts_stay_hidden_from_visitors(self):
        slug = self.write(published="false").json()["slug"]
        visitor = APIClient()
        self.assertEqual(visitor.get("/api/blog/").json(), [])
        self.assertEqual(visitor.get(f"/api/blog/{slug}/").status_code, 404)
        self.assertEqual(visitor.get("/api/blog/?all=1").json(), [])
        self.assertEqual(len(self.admin.get("/api/blog/?all=1").json()), 1)
        self.assertEqual(self.admin.get(f"/api/blog/{slug}/").status_code, 200)

    def test_same_title_gets_its_own_address(self):
        self.write()
        self.assertEqual(self.write().json()["slug"], "packing-for-thorong-la-2")

    def test_only_admins_can_write(self):
        for client in (APIClient(), self.client_for_alice()):
            self.assertIn(client.post("/api/blog/", {"title": "Nope", "content": "x"}, format="multipart").status_code, (401, 403))

    def client_for_alice(self):
        client = APIClient()
        client.force_authenticate(self.alice)
        return client

    def test_admin_can_edit_and_delete(self):
        slug = self.write().json()["slug"]
        self.assertEqual(self.admin.patch(f"/api/blog/{slug}/", {"title": "New name"}, format="multipart").json()["title"], "New name")
        self.assertEqual(self.admin.delete(f"/api/blog/{slug}/").status_code, 204)
        self.assertEqual(self.admin.get(f"/api/blog/{slug}/").status_code, 404)

    def test_rejects_a_cover_that_is_not_an_image(self):
        response = self.write(cover=SimpleUploadedFile("c.png", b"<html></html>", "image/png"))
        self.assertEqual(response.status_code, 400)


class PasswordStorageTests(ShopTestCase):
    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.Argon2PasswordHasher", "django.contrib.auth.hashers.PBKDF2PasswordHasher"])
    def test_new_passwords_use_argon2_and_old_hashes_upgrade_on_login(self):
        response = APIClient().post("/api/register/", {"email": "argon@example.test", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 201)
        user = CustomUser.objects.get(email="argon@example.test")
        self.assertTrue(user.password.startswith("argon2"))
        self.assertNotIn(PASSWORD, user.password)

        user.password = make_password(PASSWORD, hasher="pbkdf2_sha256")
        user.save(update_fields=["password"])
        login = APIClient().post("/api/login/", {"username": "argon@example.test", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.password.startswith("argon2"))


class CustomerMessages(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin = CustomUser.objects.create_user("boss", "boss@example.com", PASSWORD, role="admin")
        self.customer = CustomUser.objects.create_user("asha", "asha@example.com", PASSWORD)

    def start(self, text="Is the jacket warm?", contact="9812345678"):
        return self.client.post("/api/support/", {"name": "Asha", "contact": contact, "text": text}, format="json")

    def test_guest_message_reaches_admin_and_reply_comes_back(self):
        token = self.start().data["token"]
        self.client.force_authenticate(self.admin)
        thread = self.client.get("/api/admin/support/").data[0]
        self.assertTrue(thread["unread"])
        self.assertNotIn("token", thread)
        self.assertEqual(self.client.post(f"/api/admin/support/{thread['id']}/", {"text": "Yes, very."}, format="json").status_code, 201)
        self.client.force_authenticate(None)
        messages = self.client.post("/api/support/thread/", {"token": token}, format="json").data["messages"]
        self.assertEqual([m["from_admin"] for m in messages], [False, True])
        self.assertEqual(messages[1]["text"], "Yes, very.")

    def test_only_the_token_opens_a_thread(self):
        self.start()
        for token in ["wrong", "", None, 5, ["x"], {"a": 1}]:
            self.assertEqual(self.client.post("/api/support/thread/", {"token": token}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/support/", {"token": "wrong", "text": "hi"}, format="json").status_code, 404)

    def test_customers_cannot_use_the_inbox(self):
        thread = SupportThread.objects.create(name="A", contact="9812345678")
        for user in (None, self.customer):
            self.client.force_authenticate(user)
            url = f"/api/admin/support/{thread.id}/"
            self.assertIn(self.client.get("/api/admin/support/").status_code, (401, 403))
            self.assertIn(self.client.post(url, {"text": "x"}, format="json").status_code, (401, 403))
            self.assertIn(self.client.patch(url).status_code, (401, 403))
            self.assertIn(self.client.delete(url).status_code, (401, 403))
        self.assertTrue(SupportThread.objects.filter(pk=thread.pk).exists())

    def test_bad_input_is_refused(self):
        self.assertEqual(self.start(text="   ").status_code, 400)
        self.assertEqual(self.start(text="x" * 1001).status_code, 400)
        self.assertEqual(self.start(contact="not a contact").status_code, 400)
        self.assertEqual(self.client.post("/api/support/", {"contact": "9812345678", "text": "hi"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/support/", [1, 2], format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/support/", {"name": ["x"], "contact": 5, "text": "hi"}, format="json").status_code, 400)
        self.assertEqual(SupportThread.objects.count(), 0)

    def test_signed_in_customer_needs_no_form(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.post("/api/support/", {"text": "Hello"}, format="json").status_code, 201)
        thread = SupportThread.objects.get()
        self.assertEqual((thread.user, thread.contact), (self.customer, "asha@example.com"))

    def test_a_full_thread_stops_taking_messages(self):
        thread = SupportThread.objects.create(name="A", contact="9812345678")
        SupportMessage.objects.bulk_create([SupportMessage(thread=thread, text="x") for _ in range(200)])
        r = self.client.post("/api/support/", {"token": thread.token, "text": "more"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_read_and_delete(self):
        self.start()
        thread = SupportThread.objects.get()
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.patch(f"/api/admin/support/{thread.id}/").status_code, 204)
        thread.refresh_from_db()
        self.assertFalse(thread.unread)
        self.assertEqual(self.client.delete(f"/api/admin/support/{thread.id}/").status_code, 204)
        self.assertEqual(SupportMessage.objects.count(), 0)

    def test_deleting_a_customer_keeps_the_conversation(self):
        thread = SupportThread.objects.create(user=self.customer, name="A", contact="asha@example.com")
        self.customer.delete()
        thread.refresh_from_db()
        self.assertIsNone(thread.user)

    def test_sending_is_rate_limited(self):
        from .views import SupportSendView, SupportThreadView
        self.assertEqual(SupportSendView.throttle_scope, "support_send")
        self.assertEqual(SupportThreadView.throttle_scope, "support_read")
        self.assertEqual(api_settings.DEFAULT_THROTTLE_RATES["support_send"], "30/hour")


class OrdersOfDeletedCustomers(TestCase):
    def setUp(self):
        self.boss = CustomUser.objects.create_superuser("boss", "boss@example.com", PASSWORD)
        self.customer = CustomUser.objects.create_user("asha", "asha@example.com", PASSWORD)
        self.order = Order.objects.create(
            user=self.customer, order_number="SKR-GONE1", subtotal=1000, total=1000,
            estimated_delivery="2026-12-01", full_name="Asha Rai",
        )

    def test_name_falls_back_once_the_account_is_gone(self):
        self.assertEqual(str(self.order), "Order SKR-GONE1 by asha")
        self.customer.delete()
        self.order.refresh_from_db()
        self.assertEqual(str(self.order), "Order SKR-GONE1 by Asha Rai")
        self.order.full_name = ""
        self.assertEqual(str(self.order), "Order SKR-GONE1 by deleted customer")

    def test_django_admin_opens_the_order(self):
        self.customer.delete()
        self.client.force_login(self.boss)
        for url in ("/admin/shop/order/", f"/admin/shop/order/{self.order.pk}/change/", f"/admin/shop/order/{self.order.pk}/delete/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)


# ── Audit log, admin-site lockout and the newer access rules ──

from .models import AuditLog  # noqa: E402


class AuditLogTests(ShopTestCase):
    def actions(self, **filters):
        return list(AuditLog.objects.filter(**filters).values_list("action", "success"))

    def test_login_success_and_failure_are_recorded_without_the_password(self):
        self.login()
        self.login(password="wrong-password")
        self.assertIn(("auth.login", True), self.actions())
        failed = AuditLog.objects.get(action="auth.login", success=False)
        self.assertEqual(failed.actor_label, "alice@example.test")
        self.assertNotIn("wrong-password", json.dumps(failed.details))

    def test_locked_login_is_recorded(self):
        for _ in range(security.LOGIN_LOCKOUT_ATTEMPTS):
            self.login(password="nope")
        self.assertEqual(self.login().status_code, 429)
        self.assertTrue(AuditLog.objects.filter(action="auth.login", details__reason="locked").exists())

    def test_register_logout_and_password_change_are_recorded(self):
        r = APIClient().post("/api/register/", {"email": "new@example.test", "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 201)
        APIClient().post("/api/logout/", {"refresh": r.data["refresh"]}, format="json")
        client = self.client_for(self.alice)
        client.post("/api/change-password/", {"old_password": "bad", "new_password": NEW_PASSWORD,
                                              "confirm_password": NEW_PASSWORD}, format="json")
        client.post("/api/change-password/", {"old_password": PASSWORD, "new_password": NEW_PASSWORD,
                                              "confirm_password": NEW_PASSWORD}, format="json")
        got = self.actions()
        for expected in [("auth.register", True), ("auth.logout", True),
                         ("account.password_change", False), ("account.password_change", True)]:
            self.assertIn(expected, got)
        self.assertFalse(any(NEW_PASSWORD in json.dumps(e.details) for e in AuditLog.objects.all()))

    def test_admin_actions_are_recorded_with_the_actor(self):
        admin_client = self.client_for(self.admin_user)
        order = self.place_order(self.alice)
        admin_client.patch(f"/api/admin/orders/{order.pk}/", {"status": "Confirmed"}, format="json")
        admin_client.delete(f"/api/products/{self.product.pk}/")
        admin_client.delete(f"/api/users/{self.bob.pk}/")
        entry = AuditLog.objects.get(action="admin.order_status")
        self.assertEqual(entry.actor, self.admin_user)
        self.assertEqual(entry.details, {"previous": "Order Placed", "status": "Confirmed"})
        self.assertTrue(AuditLog.objects.filter(action="admin.product_delete", target__contains="Shell").exists())
        self.assertTrue(AuditLog.objects.filter(action="admin.user_delete", target__contains="bob@example.test").exists())

    def test_only_admins_can_read_the_audit_log(self):
        self.login()
        self.assertEqual(APIClient().get("/api/admin/audit/").status_code, 401)
        self.assertEqual(self.client_for(self.alice).get("/api/admin/audit/").status_code, 403)
        r = self.client_for(self.admin_user).get("/api/admin/audit/?action=auth.")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["results"][0]["action"], "auth.login")

    def test_audit_log_cannot_be_changed_in_django_admin(self):
        model_admin = admin.site._registry[AuditLog]
        request = RequestFactory().get("/")
        request.user = CustomUser.objects.create_superuser("root", "root@example.test", PASSWORD)
        self.assertFalse(model_admin.has_add_permission(request))
        self.assertFalse(model_admin.has_change_permission(request))
        self.assertFalse(model_admin.has_delete_permission(request))

    def test_client_ip_ignores_forged_forwarded_for_entries(self):
        from .audit import client_ip
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9", REMOTE_ADDR="10.0.0.1")
        with override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}):
            self.assertEqual(client_ip(request), "203.0.113.9")


class AdminSiteLockoutTests(ShopTestCase):
    def test_admin_site_login_locks_after_repeated_failures(self):
        staff = CustomUser.objects.create_superuser("root", "root@example.test", PASSWORD)
        url = f"/{settings.ADMIN_URL}login/"
        for _ in range(security.LOGIN_LOCKOUT_ATTEMPTS):
            self.client.post(url, {"username": "root", "password": "wrong"})
        # The right password no longer works while the lock lasts.
        self.client.post(url, {"username": "root", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(AuditLog.objects.filter(action="admin_site.login", success=False).exists())
        cache.clear()
        self.client.post(url, {"username": "root", "password": PASSWORD})
        self.assertEqual(self.client.session.get("_auth_user_id"), str(staff.pk))
        self.assertTrue(AuditLog.objects.filter(action="admin_site.login", success=True, actor=staff).exists())


class AdminDeletionRulesTests(ShopTestCase):
    def test_a_shop_admin_cannot_delete_another_admin(self):
        other_admin = self.make_user("deputy", role="admin")
        r = self.client_for(self.admin_user).delete(f"/api/users/{other_admin.pk}/")
        self.assertEqual(r.status_code, 403)
        self.assertTrue(CustomUser.objects.filter(pk=other_admin.pk).exists())

    def test_a_superuser_can_delete_an_admin(self):
        root = CustomUser.objects.create_superuser("root", "root@example.test", PASSWORD)
        r = self.client_for(root).delete(f"/api/users/{self.admin_user.pk}/")
        self.assertEqual(r.status_code, 204)

    def test_change_password_is_rate_limited(self):
        with mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"change_password": "5/minute"}):
            client = self.client_for(self.alice)
            codes = [client.post("/api/change-password/", {"old_password": "x", "new_password": NEW_PASSWORD,
                                                           "confirm_password": NEW_PASSWORD}, format="json").status_code
                     for _ in range(6)]
        self.assertEqual(codes[-1], 429)

    def test_overlong_sub_section_is_rejected_not_a_500(self):
        r = self.client_for(self.admin_user).patch(f"/api/products/{self.product.pk}/", {"sub_section": "x" * 300}, format="json")
        self.assertEqual(r.status_code, 400)

# ── Images kept in the database (production storage) ──

from django.test import RequestFactory as _RF  # noqa: E402

from .models import HeroImage, StoredFile  # noqa: E402
from .storage import DatabaseStorage, shrink_image  # noqa: E402
from .views import serve_media  # noqa: E402

DB_STORAGE = override_settings(STORAGES={
    "default": {"BACKEND": "shop.storage.DatabaseStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})


@DB_STORAGE
class DatabaseImageStorageTests(ShopTestCase):
    def upload(self, fmt="PNG"):
        f = SimpleUploadedFile("photo.png", image_bytes(fmt), content_type="image/png")
        return self.client_for(self.admin_user).post(f"/api/products/{self.product.pk}/images/", {"images": [f]})

    def test_uploaded_product_photo_is_stored_and_served(self):
        r = self.upload()
        self.assertEqual(r.status_code, 201)
        url = r.data[0]["image"]
        name = url.split("/media/", 1)[1]
        self.assertTrue(StoredFile.objects.filter(name=name).exists())
        resp = serve_media(_RF().get(f"/media/{name}"), name)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "image/png")
        self.assertIn("immutable", resp["Cache-Control"])
        self.assertIn("sandbox", resp["Content-Security-Policy"])
        self.assertEqual(resp.content, bytes(StoredFile.objects.get(name=name).content))

    def test_repeat_request_gets_304(self):
        name = self.upload().data[0]["image"].split("/media/", 1)[1]
        first = serve_media(_RF().get("/"), name)
        again = serve_media(_RF().get("/", HTTP_IF_NONE_MATCH=first["ETag"]), name)
        self.assertEqual(again.status_code, 304)

    def test_deleting_the_product_deletes_its_photos(self):
        self.upload()
        self.assertEqual(StoredFile.objects.count(), 1)
        self.client_for(self.admin_user).delete(f"/api/products/{self.product.pk}/")
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_hero_image_delete_removes_bytes(self):
        f = SimpleUploadedFile("h.jpg", image_bytes("JPEG"), content_type="image/jpeg")
        r = self.client_for(self.admin_user).post("/api/hero-images/", {"images": [f]})
        self.assertEqual(r.status_code, 201)
        self.client_for(self.admin_user).delete(f"/api/hero-images/{HeroImage.objects.get().pk}/")
        self.assertEqual(StoredFile.objects.count(), 0)

    def test_non_image_rows_and_missing_names_are_not_served(self):
        from django.http import Http404
        StoredFile.objects.create(name="evil.html", content=b"<script>alert(1)</script>", content_type="text/html", size=25)
        for name in ("evil.html", "nope.png"):
            with self.assertRaises(Http404):
                serve_media(_RF().get("/"), name)

    def test_big_photos_are_shrunk_small_ones_untouched(self):
        small = image_bytes("PNG")
        self.assertEqual(shrink_image(small, "a.png"), small)
        big = io.BytesIO()
        Image.effect_noise((3000, 3000), 80).convert("RGB").save(big, "JPEG", quality=95)
        out = shrink_image(big.getvalue(), "b.jpg")
        self.assertLess(len(out), len(big.getvalue()))
        with Image.open(io.BytesIO(out)) as img:
            self.assertLessEqual(max(img.size), 2000)

    def test_names_never_collide(self):
        from django.core.files.base import ContentFile
        s = DatabaseStorage()
        a = s.save("products/x.png", ContentFile(image_bytes()))
        b = s.save("products/x.png", ContentFile(image_bytes()))
        self.assertNotEqual(a, b)
        self.assertTrue(s.exists(a) and s.exists(b))


# ── Admin-managed categories, types and sub-types ──

from .models import SubSection as _Sub  # noqa: E402


class TaxonomyTests(ShopTestCase):
    def admin(self):
        return self.client_for(self.admin_user)

    def test_defaults_exist_and_list_is_public(self):
        r = APIClient().get("/api/taxonomy/")
        self.assertEqual(r.status_code, 200)
        cats = {c["name"]: c["products"] for c in r.data["categories"]}
        self.assertEqual(set(cats), {"Men", "Women", "Unisex"})
        self.assertEqual(cats["Men"], 1)
        self.assertIn("Jackets", [s["name"] for s in r.data["sections"]])

    def test_only_admins_change_the_lists(self):
        for client, code in ((APIClient(), 401), (self.client_for(self.alice), 403)):
            self.assertEqual(client.post("/api/categories/", {"name": "Kids"}, format="json").status_code, code)
            self.assertEqual(client.delete(f"/api/categories/{self.category.pk}/").status_code, code)
            self.assertEqual(client.post(f"/api/sections/{self.section.pk}/subsections/", {"name": "Down"}, format="json").status_code, code)

    def test_add_rename_delete_category(self):
        r = self.admin().post("/api/categories/", {"name": "  Kids  "}, format="json")
        self.assertEqual(r.status_code, 201)
        kid = Category.objects.get(name="Kids")
        self.assertEqual(self.admin().post("/api/categories/", {"name": "kids"}, format="json").status_code, 400)
        self.assertEqual(self.admin().patch(f"/api/categories/{kid.pk}/", {"name": "Children"}, format="json").status_code, 200)
        self.assertTrue(Category.objects.filter(name="Children").exists())
        self.assertEqual(self.admin().delete(f"/api/categories/{kid.pk}/").status_code, 200)
        self.assertFalse(Category.objects.filter(pk=kid.pk).exists())

    def test_cannot_delete_a_category_or_type_still_in_use(self):
        r = self.admin().delete(f"/api/categories/{self.category.pk}/")
        self.assertEqual(r.status_code, 409)
        r = self.admin().delete(f"/api/sections/{self.section.pk}/")
        self.assertEqual(r.status_code, 409)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())  # deleting a type must never take products with it

    def test_bad_names_are_rejected(self):
        for name in ("", "   ", "x" * 61, 5, None):
            self.assertEqual(self.admin().post("/api/sections/", {"name": name}, format="json").status_code, 400)

    def test_sub_types_belong_to_a_type(self):
        r = self.admin().post(f"/api/sections/{self.section.pk}/subsections/", {"name": "Down jackets"}, format="json")
        self.assertEqual(r.status_code, 201)
        sub = _Sub.objects.get(name="Down jackets")
        self.assertEqual(sub.section, self.section)
        self.assertEqual(self.admin().post(f"/api/sections/{self.section.pk}/subsections/", {"name": "down JACKETS"}, format="json").status_code, 400)
        # the same name is fine under another type
        other, _ = Section.objects.get_or_create(name="Fleece")
        self.assertEqual(self.admin().post(f"/api/sections/{other.pk}/subsections/", {"name": "Down jackets"}, format="json").status_code, 201)
        r = self.admin().patch(f"/api/products/{self.product.pk}/", {"sub_section": "down jackets"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["sub_section"], "Down jackets")
        # deleting a sub-type only clears it from products
        self.assertEqual(self.admin().delete(f"/api/subsections/{sub.pk}/").status_code, 409)
        self.admin().patch(f"/api/products/{self.product.pk}/", {"sub_section": ""}, format="json")
        self.assertEqual(self.admin().delete(f"/api/subsections/{sub.pk}/").status_code, 200)

    def test_products_cannot_invent_categories_by_typo(self):
        r = self.admin().post("/api/add-product/", {"name": "Typo", "section": "Jakets", "price": "10", "stock": 1}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Section.objects.filter(name="Jakets").exists())
        r = self.admin().patch(f"/api/products/{self.product.pk}/", {"category": "Mne"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Category.objects.filter(name="Mne").exists())

    def test_unknown_sub_type_leaves_other_edits_unsaved(self):
        r = self.admin().patch(f"/api/products/{self.product.pk}/", {"name": "Renamed", "sub_section": "Nope"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, "Shell")

    def test_changing_type_drops_a_sub_type_from_the_old_type(self):
        sub = _Sub.objects.create(section=self.section, name="Hardshell")
        self.product.sub_section = sub
        self.product.save()
        fleece, _ = Section.objects.get_or_create(name="Fleece")
        r = self.admin().patch(f"/api/products/{self.product.pk}/", {"section": "Fleece"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.section, fleece)
        self.assertIsNone(self.product.sub_section)

    def test_changes_are_audited(self):
        self.admin().post("/api/categories/", {"name": "Kids"}, format="json")
        self.assertTrue(AuditLog.objects.filter(action="admin.category_create", target__contains="Kids").exists())


class LookRulesTests(ShopTestCase):
    def test_a_product_can_appear_only_once_in_a_look(self):
        other = Product.objects.create(name="Fleece", section=self.section, price="500", stock=3)
        pieces = [{"product_id": self.product.pk}, {"product_id": self.product.pk}, {"product_id": other.pk}]
        r = self.client_for(self.admin_user).post("/api/looks/", {"title": "Trail", "pieces": json.dumps(pieces)})
        self.assertEqual(r.status_code, 400)
        pieces = [{"product_id": self.product.pk, "color": "Snow"}, {"product_id": other.pk}]
        r = self.client_for(self.admin_user).post("/api/looks/", {"title": "Trail", "pieces": json.dumps(pieces)})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(APIClient().get("/api/looks/").data[0]["pieces"]), 2)



# ── Two-step sign-in (authenticator app) for admins ──

import time as time_module  # noqa: E402

import pyotp  # noqa: E402

from . import mfa as mfa_mod  # noqa: E402

REQUIRE_MFA = override_settings(REQUIRE_ADMIN_MFA=True)


def code_for(secret, offset=0):
    return pyotp.TOTP(secret).at(int(time_module.time()) + offset * 30)


class TwoStepTests(ShopTestCase):
    def enable_for(self, user):
        """Set two-step up through the API and return (secret, recovery codes, two-step access token)."""
        client = self.client_for(user)
        setup = client.post("/api/mfa/setup/").data
        r = client.post("/api/mfa/enable/", {"code": code_for(setup["secret"])}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        user.refresh_from_db()
        return setup["secret"], r.data["recovery_codes"], r.data["access"]

    def pw_login(self, user):
        return APIClient().post("/api/login/", {"username": user.email, "password": PASSWORD}, format="json")

    def test_setup_gives_a_qr_and_needs_a_valid_code_to_turn_on(self):
        client = self.client_for(self.admin_user)
        setup = client.post("/api/mfa/setup/").data
        self.assertTrue(setup["qr"].startswith("data:image/svg+xml;base64,"))
        self.assertIn("otpauth://totp/", setup["otpauth_uri"])
        self.assertEqual(client.post("/api/mfa/enable/", {"code": "000000"}, format="json").status_code, 400)
        self.admin_user.refresh_from_db()
        self.assertFalse(self.admin_user.mfa_enabled)

    def test_customers_cannot_use_two_step_settings(self):
        self.assertEqual(self.client_for(self.alice).post("/api/mfa/setup/").status_code, 403)
        self.assertEqual(APIClient().get("/api/mfa/").status_code, 401)

    def test_password_login_then_code(self):
        secret, codes, _ = self.enable_for(self.admin_user)
        r = self.pw_login(self.admin_user)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["mfa_required"])
        self.assertNotIn("access", r.data)  # no tokens before the code
        bad = APIClient().post("/api/login/mfa/", {"mfa_token": r.data["mfa_token"], "code": "123456"}, format="json")
        self.assertEqual(bad.status_code, 400)
        # the code used to switch two-step on can't be replayed; the next one works
        ok = APIClient().post("/api/login/mfa/", {"mfa_token": r.data["mfa_token"], "code": code_for(secret, 1)}, format="json")
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(self.with_token(ok.data["access"]).get("/api/users/").status_code, 200)

    def test_a_code_cannot_be_used_twice(self):
        secret, _, _ = self.enable_for(self.admin_user)
        code = code_for(secret, 1)
        t1 = self.pw_login(self.admin_user).data["mfa_token"]
        self.assertEqual(APIClient().post("/api/login/mfa/", {"mfa_token": t1, "code": code}, format="json").status_code, 200)
        t2 = self.pw_login(self.admin_user).data["mfa_token"]
        self.assertEqual(APIClient().post("/api/login/mfa/", {"mfa_token": t2, "code": code}, format="json").status_code, 400)

    def test_recovery_code_works_once(self):
        _, codes, _ = self.enable_for(self.admin_user)
        for expected in (200, 400):
            t = self.pw_login(self.admin_user).data["mfa_token"]
            r = APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": codes[0].lower()}, format="json")
            self.assertEqual(r.status_code, expected)
        self.admin_user.refresh_from_db()
        self.assertEqual(len(self.admin_user.recovery_codes), 7)

    def test_google_login_also_needs_the_code(self):
        self.admin_user.email_verified = True
        self.admin_user.save()
        self.enable_for(self.admin_user)
        r = self.google_login(self.admin_user.email)
        self.assertTrue(r.data["mfa_required"])
        self.assertNotIn("access", r.data)

    def test_wrong_codes_lock_the_second_step(self):
        self.enable_for(self.admin_user)
        t = self.pw_login(self.admin_user).data["mfa_token"]
        for _ in range(mfa_mod.MAX_FAILURES):
            APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": "000000"}, format="json")
        r = APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": "000000"}, format="json")
        self.assertEqual(r.status_code, 429)

    def test_challenge_tokens_are_signed_and_expire(self):
        self.enable_for(self.admin_user)
        r = APIClient().post("/api/login/mfa/", {"mfa_token": "forged", "code": "123456"}, format="json")
        self.assertEqual(r.data["code"], "mfa_expired")
        t = self.pw_login(self.admin_user).data["mfa_token"]
        with mock.patch("shop.mfa.CHALLENGE_SECONDS", -1):
            r = APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": "123456"}, format="json")
        self.assertEqual(r.data["code"], "mfa_expired")

    def test_old_session_without_code_cannot_use_admin_after_enabling(self):
        old = self.client_for(self.admin_user)  # signed in before two-step was on
        self.enable_for(self.admin_user)
        r = old.get("/api/users/")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code"], "mfa_required")

    @REQUIRE_MFA
    def test_admin_session_without_google_cannot_use_admin(self):
        r = self.client_for(self.admin_user).get("/api/users/")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code"], "google_required")
        # the optional authenticator setup stays reachable, and customers are unaffected
        self.assertEqual(self.client_for(self.admin_user).post("/api/mfa/setup/").status_code, 200)
        self.assertEqual(self.client_for(self.alice).get("/api/orders/").status_code, 200)
        profile = self.client_for(self.admin_user).get("/api/profile/").data
        self.assertTrue(profile["mfa_required"])
        self.assertFalse(profile["session_verified"])

    @REQUIRE_MFA
    def test_full_admin_flow_when_required(self):
        _, _, access = self.enable_for(self.admin_user)
        self.assertEqual(self.with_token(access).get("/api/users/").status_code, 200)
        self.assertTrue(self.pw_login(self.admin_user).data["mfa_required"])

    def test_refresh_keeps_the_mark(self):
        secret, _, _ = self.enable_for(self.admin_user)
        t = self.pw_login(self.admin_user).data["mfa_token"]
        ok = APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": code_for(secret, 1)}, format="json").data
        new = APIClient().post("/api/token/refresh/", {"refresh": ok["refresh"]}, format="json").data
        self.assertEqual(self.with_token(new["access"]).get("/api/users/").status_code, 200)

    def test_turning_off_needs_a_code(self):
        secret, codes, access = self.enable_for(self.admin_user)
        client = self.with_token(access)
        self.assertEqual(client.post("/api/mfa/disable/", {"code": "000000"}, format="json").status_code, 400)
        self.assertEqual(client.post("/api/mfa/disable/", {"code": codes[1]}, format="json").status_code, 200)
        self.admin_user.refresh_from_db()
        self.assertFalse(self.admin_user.mfa_enabled)

    def test_new_recovery_codes_replace_old_ones(self):
        secret, codes, access = self.enable_for(self.admin_user)
        r = self.with_token(access).post("/api/mfa/recovery-codes/", {"code": code_for(secret, 1)}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["recovery_codes"]), 8)
        t = self.pw_login(self.admin_user).data["mfa_token"]
        self.assertEqual(APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": codes[0]}, format="json").status_code, 400)

    def test_users_without_two_step_sign_in_normally(self):
        r = self.login()
        self.assertIn("access", r.data)
        self.assertNotIn("mfa_required", r.data)

    def test_reset_command(self):
        from django.core.management import call_command
        self.enable_for(self.admin_user)
        call_command("reset_mfa", self.admin_user.email, stdout=io.StringIO())
        self.admin_user.refresh_from_db()
        self.assertFalse(self.admin_user.mfa_enabled)

    def test_audit_records_the_second_step(self):
        secret, _, _ = self.enable_for(self.admin_user)
        t = self.pw_login(self.admin_user).data["mfa_token"]
        APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": "000000"}, format="json")
        APIClient().post("/api/login/mfa/", {"mfa_token": t, "code": code_for(secret, 1)}, format="json")
        results = list(AuditLog.objects.filter(action="auth.mfa").order_by("id").values_list("success", flat=True))
        self.assertEqual(results, [False, True])
        self.assertTrue(AuditLog.objects.filter(action="account.mfa_enable").exists())


class DjangoAdminTwoStepTests(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.root = CustomUser.objects.create_superuser("root", "root@example.test", PASSWORD)
        self.url = f"/{settings.ADMIN_URL}login/"

    def test_admin_site_asks_for_the_code(self):
        secret = pyotp.random_base32()
        self.root.totp_secret = secret
        self.root.save()
        self.client.post(self.url, {"username": "root", "password": PASSWORD, "otp_token": "000000"})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.post(self.url, {"username": "root", "password": PASSWORD, "otp_token": code_for(secret)})
        self.assertEqual(self.client.session.get("_auth_user_id"), str(self.root.pk))

    @REQUIRE_MFA
    def test_admin_site_refuses_admins_without_two_step_when_required(self):
        r = self.client.post(self.url, {"username": "root", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(r, "needs an authenticator app")

    def test_login_page_shows_the_code_box(self):
        self.assertContains(self.client.get(self.url), 'name="otp_token"')



# ── Admins sign in with Google: Google's 2-Step Verification is the second step ──

@REQUIRE_MFA
class GoogleAdminSignInTests(ShopTestCase):
    def setUp(self):
        super().setUp()
        self.admin_user.email_verified = True
        self.admin_user.save()

    def test_google_sign_in_opens_the_admin_panel(self):
        r = self.google_login(self.admin_user.email)
        self.assertEqual(r.status_code, 200)
        admin = self.with_token(r.data["access"])
        self.assertEqual(admin.get("/api/users/").status_code, 200)
        self.assertTrue(admin.get("/api/profile/").data["session_verified"])

    def test_google_session_survives_a_token_refresh(self):
        r = self.google_login(self.admin_user.email)
        new = APIClient().post("/api/token/refresh/", {"refresh": r.data["refresh"]}, format="json").data
        self.assertEqual(self.with_token(new["access"]).get("/api/users/").status_code, 200)

    def test_admins_cannot_sign_in_with_a_password(self):
        r = APIClient().post("/api/login/", {"username": self.admin_user.email, "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code"], "google_required")
        self.assertNotIn("access", r.data)
        self.assertTrue(AuditLog.objects.filter(action="auth.login", success=False, details__reason="admin_must_use_google").exists())

    def test_wrong_password_for_an_admin_still_counts_towards_lockout(self):
        for _ in range(security.LOGIN_LOCKOUT_ATTEMPTS):
            APIClient().post("/api/login/", {"username": self.admin_user.email, "password": "nope"}, format="json")
        r = APIClient().post("/api/login/", {"username": self.admin_user.email, "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 429)

    def test_customers_still_sign_in_with_passwords(self):
        r = APIClient().post("/api/login/", {"username": self.alice.email, "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    def test_customer_google_session_gets_no_admin_power(self):
        self.alice.email_verified = True
        self.alice.save()
        r = self.google_login(self.alice.email)
        self.assertEqual(self.with_token(r.data["access"]).get("/api/users/").status_code, 403)

    def test_an_admin_with_the_authenticator_still_needs_the_code_after_google(self):
        secret = pyotp.random_base32()
        self.admin_user.totp_secret = secret
        self.admin_user.save()
        r = self.google_login(self.admin_user.email)
        self.assertTrue(r.data["mfa_required"])
        self.assertNotIn("access", r.data)

    def test_forged_token_claim_is_rejected(self):
        from rest_framework_simplejwt.tokens import AccessToken
        token = AccessToken.for_user(self.admin_user)
        token["mfa"] = True
        forged = str(token)[:-4] + ("AAAA" if not str(token).endswith("AAAA") else "BBBB")
        self.assertEqual(self.with_token(forged).get("/api/users/").status_code, 401)



# ── Resized image copies (?w=) ──

@DB_STORAGE
class ResizedImageTests(ShopTestCase):
    def upload_big(self):
        big = io.BytesIO()
        Image.effect_noise((1600, 2000), 60).convert("RGB").save(big, "JPEG", quality=90)
        f = SimpleUploadedFile("big.jpg", big.getvalue(), content_type="image/jpeg")
        r = self.client_for(self.admin_user).post(f"/api/products/{self.product.pk}/images/", {"images": [f]})
        self.assertEqual(r.status_code, 201)
        return r.data[0]["image"].split("/media/", 1)[1]

    def test_small_copy_is_webp_smaller_and_kept(self):
        name = self.upload_big()
        r = serve_media(_RF().get(f"/media/{name}?w=640"), name)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/webp")
        with Image.open(io.BytesIO(r.content)) as img:
            self.assertEqual(img.width, 640)
        self.assertLess(len(r.content), StoredFile.objects.get(name=name).size)
        serve_media(_RF().get(f"/media/{name}?w=640"), name)
        self.assertEqual(StoredFile.objects.filter(name__startswith=f"{name}@").count(), 1)  # made once

    def test_odd_sizes_and_direct_variant_names_are_refused(self):
        from django.http import Http404
        name = self.upload_big()
        for bad in ("123", "abc", "99999", "-1"):
            with self.assertRaises(Http404):
                serve_media(_RF().get(f"/media/{name}?w={bad}"), name)
        serve_media(_RF().get(f"/media/{name}?w=320"), name)
        with self.assertRaises(Http404):
            serve_media(_RF().get("/"), f"{name}@320.webp")

    def test_asking_for_a_bigger_size_returns_the_original(self):
        name = self.upload_big()
        r = serve_media(_RF().get(f"/media/{name}?w=1920"), name)
        self.assertEqual(r["Content-Type"], "image/jpeg")

    def test_copies_are_deleted_with_the_product(self):
        name = self.upload_big()
        serve_media(_RF().get(f"/media/{name}?w=320"), name)
        serve_media(_RF().get(f"/media/{name}?w=640"), name)
        self.client_for(self.admin_user).delete(f"/api/products/{self.product.pk}/")
        self.assertEqual(StoredFile.objects.count(), 0)


class QueryCountTests(ShopTestCase):
    def test_product_list_query_count_does_not_grow_with_products(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as few:
            APIClient().get("/api/products/")
        for i in range(10):
            p = Product.objects.create(name=f"P{i}", section=self.section, category=self.category, price="10", stock=1)
            ProductImage.objects.create(product=p, image=f"products/x{i}.png")
        with CaptureQueriesContext(connection) as many:
            APIClient().get("/api/products/")
        self.assertEqual(len(few), len(many))


class HealthAndDatabase(TestCase):
    def test_health_reports_database_ok(self):
        r = self.client.get("/api/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok", "database": "ok"})

    def test_health_fails_when_database_is_down(self):
        from django.db import OperationalError
        with mock.patch("shop.views.connection.cursor", side_effect=OperationalError("down")):
            r = self.client.get("/api/health/")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["database"], "unreachable")

    def test_runs_on_postgresql(self):
        self.assertEqual(settings.DATABASES["default"]["ENGINE"], "django.db.backends.postgresql")

    def test_refuses_to_start_without_postgresql(self):
        code = "import django; django.setup()"
        for url in ("", "sqlite:///db.sqlite3"):
            env = {**os.environ, "DJANGO_SETTINGS_MODULE": "shikharOutdoor.settings", "SECRET_KEY": "x" * 60,
                   "DATABASE_URL": url}
            out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                                 cwd=Path(settings.BASE_DIR))
            self.assertNotEqual(out.returncode, 0, url)
            self.assertIn("PostgreSQL", out.stderr)


class FastRateLimits(TestCase):
    """Flood limits are counted in memory; account limits stay in the database."""

    def test_public_read_does_not_touch_the_cache_table(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as q:
            r = self.client.get("/api/blog/")
        self.assertEqual(r.status_code, 200)
        cache_queries = [x["sql"] for x in q if "shikhar_cache" in x["sql"]]
        self.assertEqual(cache_queries, [])
        self.assertLessEqual(len(q), 3)

    def test_flood_limit_still_blocks(self):
        from .throttles import AnonFloodThrottle
        with mock.patch.dict(AnonFloodThrottle.THROTTLE_RATES, {"anon": "3/minute"}):
            codes = [self.client.get("/api/blog/").status_code for _ in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429])

    def test_account_limits_stay_in_the_database_cache(self):
        from .throttles import AnonFloodThrottle, UserFloodThrottle
        # Sign-in, sign-up, 2-step, checkout limits and lockouts use the default cache.
        self.assertIs(ScopedRateThrottle.cache, cache)
        self.assertIs(security.cache, cache)
        self.assertIn("DatabaseCache", settings.CACHES["default"]["BACKEND"])
        self.assertIs(AnonFloodThrottle.cache, caches["throttle"])
        self.assertIs(UserFloodThrottle.cache, caches["throttle"])

    def test_server_runs_one_process_so_counters_are_shared(self):
        backend = Path(settings.BASE_DIR)
        self.assertIn("--workers 1 ", (backend.parent / "render.yaml").read_text(encoding="utf-8"))
        self.assertIn('"--workers", "1"', (backend / "Dockerfile").read_text(encoding="utf-8"))



class EveryEndpointChecksPermissions(ShopTestCase):
    """Walks every API route, so a new endpoint is denied unless it is listed here on purpose."""

    # Anyone may send these (sign-in, sign-up, password reset, guest support chat).
    PUBLIC_WRITE = {"token/refresh/", "register/", "login/", "logout/", "google-login/", "password-reset/",
                    "password-reset/confirm/", "login/mfa/", "support/", "support/thread/"}
    # Anyone may read these (the shop catalogue).
    PUBLIC_READ = {"health/", "taxonomy/", "products/", "products/1/", "products/1/reviews/", "hero-images/",
                   "blog/", "blog/x/", "looks/"}
    # A signed-in customer may change their own things only.
    CUSTOMER_WRITE = {"profile/", "profile/extended/", "change-password/", "cart/", "cart/items/", "orders/",
                      "products/1/reviews/"}
    WRITES = ("post", "put", "patch", "delete")

    def routes(self):
        from . import urls as shop_urls
        for p in shop_urls.urlpatterns:
            yield str(p.pattern).replace("<int:pk>", "1").replace("<slug:slug>", "x")

    def setUp(self):
        super().setUp()
        rates = {k: "100000/minute" for k in api_settings.DEFAULT_THROTTLE_RATES}
        patcher = mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, rates)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, client, method, route):
        return getattr(client, method)("/api/" + route, {}, format="json").status_code

    def test_anonymous_visitors_cannot_change_anything_protected(self):
        anon = APIClient()
        for route in self.routes():
            if route in self.PUBLIC_WRITE:
                continue
            for m in self.WRITES:
                self.assertIn(self.call(anon, m, route), (401, 405), f"{m.upper()} {route}")

    def test_anonymous_visitors_cannot_read_private_data(self):
        anon = APIClient()
        for route in self.routes():
            if route not in self.PUBLIC_READ:
                self.assertIn(self.call(anon, "get", route), (401, 405), f"GET {route}")

    def test_customers_cannot_use_admin_endpoints(self):
        alice = self.client_for(self.alice)
        for route in self.routes():
            if route in self.PUBLIC_WRITE or route in self.CUSTOMER_WRITE:
                continue
            for m in self.WRITES:
                self.assertIn(self.call(alice, m, route), (403, 405), f"customer {m.upper()} {route}")
            if route not in self.PUBLIC_READ and route not in self.CUSTOMER_WRITE:
                self.assertIn(self.call(alice, "get", route), (403, 405), f"customer GET {route}")

    def test_health_only_answers_reads(self):
        for m in self.WRITES:
            self.assertEqual(self.call(APIClient(), m, "health/"), 405, m)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PasswordReset(ShopTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES,
                                  {"password_reset": "100000/minute", "password_reset_confirm": "100000/minute"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, email):
        return APIClient().post("/api/password-reset/", {"email": email}, format="json")

    def link_parts(self):
        from django.core import mail
        import re
        body = mail.outbox[-1].body
        uid, token = re.search(r"reset-password\?uid=([\w-]+)&token=([\w-]+)", body).groups()
        return uid, token

    def confirm(self, uid, token, pw="Fresh!summit-trail42"):
        return APIClient().post("/api/password-reset/confirm/", {"uid": uid, "token": token, "new_password": pw}, format="json")

    def test_same_answer_for_known_and_unknown_emails(self):
        from django.core import mail
        known, unknown = self.ask(self.alice.email), self.ask("nobody@example.test")
        self.assertEqual((known.status_code, unknown.status_code), (200, 200))
        self.assertEqual(known.json(), unknown.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.alice.email])

    def test_reset_sets_password_signs_out_everywhere_and_link_works_once(self):
        old_refresh = APIClient().post("/api/login/", {"username": self.alice.email, "password": PASSWORD},
                                       format="json").json()["refresh"]
        self.ask(self.alice.email)
        uid, token = self.link_parts()
        self.assertEqual(self.confirm(uid, token).status_code, 200)
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.check_password("Fresh!summit-trail42"))
        refreshed = APIClient().post("/api/token/refresh/", {"refresh": old_refresh}, format="json")
        self.assertEqual(refreshed.status_code, 401)
        self.assertEqual(self.confirm(uid, token, "Another!ridge-walk77").status_code, 400)

    def test_bad_tokens_weak_passwords_and_admins_are_refused(self):
        self.ask(self.alice.email)
        uid, token = self.link_parts()
        self.assertEqual(self.confirm(uid, token[:-2] + "zz").status_code, 400)
        self.assertEqual(self.confirm("not-base64!", token).status_code, 400)
        weak = self.confirm(uid, token, "password")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("new_password", weak.json())
        from django.core import mail
        sent = len(mail.outbox)
        self.ask(self.admin_user.email)
        self.assertEqual(len(mail.outbox), sent)  # admins sign in with Google only

    def test_one_address_gets_at_most_three_emails_an_hour(self):
        from django.core import mail
        for _ in range(5):
            self.assertEqual(self.ask(self.alice.email).status_code, 200)
        self.assertEqual(len(mail.outbox), 3)

    def test_ip_limit_applies(self):
        with mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"password_reset": "2/hour"}):
            codes = [self.ask("x%d@example.test" % i).status_code for i in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class NullBytes(TestCase):
    def test_nul_in_query_or_path_is_a_clean_400(self):
        for url in ("/api/products/?category=%00", "/api/products/?section=a%00b", "/api/products/?q=%00",
                    "/api/products/?%00=1", "/api/blog/a%00b/"):
            self.assertEqual(self.client.get(url).status_code, 400, url)

    def test_nul_in_body_text_is_refused(self):
        r = APIClient().post("/api/login/", {"username": "a\x00b", "password": "x"}, format="json")
        self.assertEqual(r.status_code, 400)
