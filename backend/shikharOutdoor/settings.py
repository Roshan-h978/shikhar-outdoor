"""Django settings for the Shikhar Outdoor API.

Everything environment-specific comes from environment variables (see .env.example).
Local development: copy .env.example to .env and set DEBUG=True.
Production (Render): DEBUG is off by default and SECRET_KEY must be set.
"""
from pathlib import Path
from datetime import timedelta
import os

from dotenv import load_dotenv
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


DEBUG = os.getenv("DEBUG", "False").lower() == "true"

SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = get_random_secret_key()  # new key each process: dev logins end on restart
    else:
        raise ImproperlyConfigured("Set the SECRET_KEY environment variable.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "storages",
    "shop",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "shop.middleware.RejectNullBytesMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "shop.middleware.PermissionsPolicyMiddleware",
]

ROOT_URLCONF = "shikharOutdoor.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "shikharOutdoor.wsgi.application"

# Database: PostgreSQL only, everywhere (your computer, tests and live), via DATABASE_URL.
# Local:  postgresql://shikhar:PASSWORD@127.0.0.1:5432/shikhar
# Live:   the postgresql:// URL from the database host (Neon, Render, Supabase, ...).
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL.startswith(("postgres://", "postgresql://")):
    raise ImproperlyConfigured(
        "Set DATABASE_URL to a PostgreSQL address (postgresql://user:PASSWORD@host:5432/name). "
        "See backend/.env.example."
    )
DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=600, conn_health_checks=True)}

# Argon2 for every new password. PBKDF2 stays only to read older hashes, which
# Django upgrades to Argon2 the next time that person signs in.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

# Same per-account lockout as the API login, applied to the /admin/ sign-in page.
AUTHENTICATION_BACKENDS = ["shop.security.LockoutModelBackend"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kathmandu"
USE_I18N = True
USE_TZ = True

# Static files (Django admin CSS/JS) are served by WhiteNoise.
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Media (product photos, look photos, blog covers, home slider).
# Where uploads live:
#   R2_* set   -> Cloudflare R2 (best for many photos)
#   otherwise  -> the PostgreSQL database (shop/storage.py), locally and live alike,
#                 so nothing depends on files on one computer or on Render's wiped disk.
# MEDIA_STORAGE=files keeps them in ./media instead (not recommended).
MEDIA_STORAGE = os.getenv("MEDIA_STORAGE", "").strip() or "db"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

if os.getenv("R2_BUCKET"):
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": os.environ["R2_BUCKET"],
                "endpoint_url": f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                "access_key": os.environ["R2_ACCESS_KEY_ID"],
                "secret_key": os.environ["R2_SECRET_ACCESS_KEY"],
                "region_name": "auto",
                "signature_version": "s3v4",
                "custom_domain": os.getenv("R2_PUBLIC_DOMAIN") or None,  # e.g. media.shikharoutdoor.com
                "querystring_auth": not bool(os.getenv("R2_PUBLIC_DOMAIN")),
                "file_overwrite": False,
                "object_parameters": {"CacheControl": "public, max-age=31536000"},
            },
        },
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
else:
    STORAGES = {
        "default": {"BACKEND": "shop.storage.DatabaseStorage" if MEDIA_STORAGE == "db" else "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage" if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# CORS: only the shop's own frontend may call the API.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", ",".join(CORS_ALLOWED_ORIGINS))
if DEBUG:  # Vite moves to the next free port when 5173 is taken
    CORS_ALLOWED_ORIGIN_REGEXES = [r"^http://(localhost|127\.0\.0\.1):\d+$"]
# Auth travels in the Authorization header, never in cookies, so browsers must not send credentials.
CORS_ALLOW_CREDENTIALS = False
CORS_EXPOSE_HEADERS = ["Retry-After"]  # lets the frontend say how long a rate limit lasts

# Admins must use two-step sign-in (authenticator app). On by default in production.
# Emergency switch: set REQUIRE_ADMIN_MFA=False on Render if every admin lost their phone
# and recovery codes, sign in, set it up again, then remove the setting.
REQUIRE_ADMIN_MFA = os.getenv("REQUIRE_ADMIN_MFA", "False" if DEBUG else "True").lower() == "true"

# The Django admin path. Set ADMIN_URL to something unguessable in production to cut bot noise.
ADMIN_URL = os.getenv("ADMIN_URL", "admin/").strip("/") + "/"

# Cookies are only used by the Django admin pages. Keep them out of reach of scripts.
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 8  # an admin session lasts a working day, not two weeks
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")

AUTH_USER_MODEL = "shop.CustomUser"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SIMPLE_JWT = {
    "ALGORITHM": "HS256",
    "SIGNING_KEY": os.getenv("JWT_SIGNING_KEY", "") or SECRET_KEY,
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    # Tokens carry a hash of the password field, so changing or removing a password
    # also ends access tokens. Blacklisting only reaches refresh tokens.
    "CHECK_REVOKE_TOKEN": True,
}

# Throttle counts and login lockouts must be shared by every gunicorn worker, so they
# live in the database. Needs `manage.py createcachetable` (see render.yaml).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "shikhar_cache",
        # The default of 300 would let a burst of new IPs evict live throttle counts.
        "OPTIONS": {"MAX_ENTRIES": 100000},
    },
    # General flood limits only (shop/throttles.py): memory is instant, while the
    # database cache costs about 6 queries per counter on every request.
    "throttle": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "shikhar-throttle",
        "OPTIONS": {"MAX_ENTRIES": 50000},
    },
}

# How many proxies sit in front of the app. The client IP used for throttling is the
# entry this far from the end of X-Forwarded-For; anything earlier can be forged.
_num_proxies = os.getenv("NUM_PROXIES", "").strip()
NUM_PROXIES = int(_num_proxies) if _num_proxies else (None if DEBUG else 1)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework_simplejwt.authentication.JWTAuthentication",),
    # Secure by default: views must opt in to public access.
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticatedOrReadOnly",),
    # ScopedRateThrottle only acts on views that set throttle_scope.
    "DEFAULT_THROTTLE_CLASSES": (
        "shop.throttles.AnonFloodThrottle",   # in memory
        "shop.throttles.UserFloodThrottle",   # in memory
        # Account-guarding limits stay in the database cache.
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/minute",
        "user": "600/minute",
        "login": "5/minute",
        "register": "10/hour",
        "google_login": "10/minute",
        "token_refresh": "30/minute",
        "change_password": "5/minute",
        "mfa": "10/minute",
        "checkout": "10/hour",
        "support_send": "30/hour",
        "support_read": "30/minute",
        "password_reset": "5/hour",           # per IP; plus 3 emails an hour per address
        "password_reset_confirm": "10/hour",  # per IP
    },
    "NUM_PROXIES": NUM_PROXIES,
}
if not DEBUG:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = ("rest_framework.renderers.JSONRenderer",)

# Production hardening
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "True").lower() == "true"
    # Only Docker on this computer (plain http://localhost) turns this off.
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.getenv("SECURE_COOKIES", "True").lower() == "true"
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", str(60 * 60 * 24 * 365)))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = os.getenv("SECURE_HSTS_PRELOAD", "False").lower() == "true"
    SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO" if not DEBUG else "WARNING"},
    # Audit events always reach the console (Render keeps these logs) as well as the database.
    "loggers": {"shop.audit": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}


# ── Content-Security-Policy for everything this server sends ──────────────
# The API returns JSON and the hidden Django admin uses only its own files, so
# nothing from other sites may load. (The shop website has its own policy in
# frontend/vercel.json and frontend/nginx.conf.)
from django.utils.csp import CSP  # noqa: E402

SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],  # Django admin widgets set inline styles
    "img-src": [CSP.SELF, "data:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}


# ── Password reset email ──────────────────────────────────────────────────
# Where reset links point (the shop website).
FRONTEND_URL = os.getenv("FRONTEND_URL", "https://shikharoutdoor.vercel.app").strip().rstrip("/")
PASSWORD_RESET_TIMEOUT = 60 * 60  # links work for 1 hour, once

# Email goes out through any SMTP server, e.g. Gmail with an app password:
#   EMAIL_HOST=smtp.gmail.com  EMAIL_HOST_USER=shop@gmail.com  EMAIL_HOST_PASSWORD=<app password>
# Without EMAIL_HOST, emails are only printed to the server log.
EMAIL_HOST = os.getenv("EMAIL_HOST", "").strip()
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()
    EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() == "true"
    EMAIL_TIMEOUT = 15
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "").strip() or (
    f"Shikhar Outdoor <{os.getenv('EMAIL_HOST_USER', '').strip()}>" if os.getenv("EMAIL_HOST_USER") else "Shikhar Outdoor <no-reply@localhost>"
)
