"""
Django settings for the Rescue Dog API.

All environment-specific values come from environment variables (or a local
`.env` file). See `.env.example` for the full list.
"""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
)
# The local .env file (never committed). READ_DOT_ENV=0 ignores it, e.g. to test settings from a clean slate.
if env.bool("READ_DOT_ENV", default=True):
    environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# On Vercel the site and the API share one origin (vercel.json routes /api, the admin and /static
# to Django). Vercel tells each deployment its own addresses, so they don't have to be typed in.
ON_VERCEL = env.bool("VERCEL", default=False)
VERCEL_HOSTS = [
    h for h in (env(k, default="") for k in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL", "VERCEL_URL")) if h
]
ALLOWED_HOSTS = [*ALLOWED_HOSTS, *(h for h in VERCEL_HOSTS if h not in ALLOWED_HOSTS)]

FRONTEND_URL = env(
    "FRONTEND_URL",
    default=f"https://{VERCEL_HOSTS[0]}" if VERCEL_HOSTS else "http://localhost:5173",
)
# Use a non-default admin path in production, e.g. ADMIN_URL=manage-8f3k2/
ADMIN_URL = env("ADMIN_URL", default="admin/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "drf_spectacular_sidecar",  # Swagger UI files served locally (no CDN), so a strict CSP works
    "axes",  # locks out repeated failed logins
    # local
    "accounts",
    "reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",  # must be last
]

ROOT_URLCONF = "config.urls"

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

WSGI_APPLICATION = "config.wsgi.application"

# SQLite by default; set DATABASE_URL=postgres://user:pass@host:5432/db for PostgreSQL
# (docker-compose.yml at the repo root starts one locally; production should always use PostgreSQL).
if env("DATABASE_URL", default=""):
    DATABASES = {"default": env.db("DATABASE_URL")}
    DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
    # A transaction-mode pooler (Supabase/Supavisor on port 6543, PgBouncer) hands each transaction
    # to any server connection, so connections can't be kept and server-side cursors can't be used.
    if env.bool("DB_TRANSACTION_POOLER", default=str(DATABASES["default"].get("PORT")) == "6543"):
        DATABASES["default"]["CONN_MAX_AGE"] = 0
        DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
    if env.bool("DB_SSL_REQUIRE", default=not DEBUG):
        DATABASES["default"].setdefault("OPTIONS", {})["sslmode"] = "require"
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # first, so locked-out logins stop here
    "django.contrib.auth.backends.ModelBackend",
]

# Argon2 is the strongest hasher Django supports; older hashes are upgraded on next login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("TIME_ZONE", default="UTC")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# Static files are served straight from the app folders (no collectstatic) in development and on
# serverless hosts, where there is no build step for Django. Otherwise collectstatic is expected.
STATIC_FROM_APPS = env.bool("STATIC_FROM_APPS", default=DEBUG or ON_VERCEL)

# Uploaded photos: local disk, or a Vercel Blob store when one is connected (serverless disks don't last).
from config.storage import blob_public_origin  # noqa: E402

BLOB_ORIGIN = blob_public_origin()
STORAGES = {
    "default": {
        "BACKEND": "config.storage.VercelBlobStorage" if BLOB_ORIGIN else "django.core.files.storage.FileSystemStorage"
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if STATIC_FROM_APPS
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
WHITENOISE_USE_FINDERS = STATIC_FROM_APPS
WHITENOISE_AUTOREFRESH = DEBUG

# Number of reverse proxies (load balancer, Render/Railway router...) in front of Django.
# Used to read the real client IP for rate limits and lockouts. 0 = trust REMOTE_ADDR only.
# Vercel puts one proxy in front and writes the real client IP into X-Forwarded-For itself.
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=1 if ON_VERCEL else 0)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Rate limits are counted in the cache. Serverless runs many short-lived copies of the app, so
# there the counts live in the database (`manage.py createcachetable`) where every copy sees them.
if env.bool("DB_CACHE", default=ON_VERCEL):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "django_cache"}}

# ---------------------------------------------------------------------------
# Uploads
# ---------------------------------------------------------------------------
MAX_PHOTO_BYTES = 8 * 1024 * 1024  # per photo
MAX_PHOTOS_PER_REPORT = 5
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = MAX_PHOTOS_PER_REPORT

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "NUM_PROXIES": TRUSTED_PROXY_COUNT or None,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="120/min"),
        "login": env("THROTTLE_LOGIN", default="5/min"),
        "register": env("THROTTLE_REGISTER", default="10/hour"),
        "password_reset": env("THROTTLE_PASSWORD_RESET", default="5/hour"),
        "report_create": env("THROTTLE_REPORT_CREATE", default="10/hour"),
        "flag": env("THROTTLE_FLAG", default="30/hour"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,  # LoginView sends user_logged_in, which updates last_login
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# The refresh token lives in an httpOnly cookie so page JavaScript can never read it.
REFRESH_COOKIE_NAME = "rd_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SECURE = not DEBUG
REFRESH_COOKIE_SAMESITE = "Lax"

SPECTACULAR_SETTINGS = {
    "TITLE": "Rescue Dog API",
    "DESCRIPTION": "Report dogs that need rescue and coordinate rescuers.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    # In production only staff (logged in through the admin) can read the API docs.
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"]
    if DEBUG
    else ["rest_framework.permissions.IsAdminUser"],
    "SERVE_AUTHENTICATION": ["rest_framework.authentication.SessionAuthentication"],
    "ENUM_NAME_OVERRIDES": {
        "ReportStatusEnum": "reports.models.DogReport.Status",
        "ApplicationStatusEnum": "accounts.models.RescuerApplication.Status",
    },
}

# ---------------------------------------------------------------------------
# CORS / CSRF (only needed when the frontend is served from another origin;
# in development the Vite dev server proxies /api to Django, so it is same-origin)
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = [*env("CSRF_TRUSTED_ORIGINS"), *(f"https://{h}" for h in VERCEL_HOSTS)]

# ---------------------------------------------------------------------------
# Email (console in development: emails are printed to the runserver terminal)
# ---------------------------------------------------------------------------
_mail_backend = env("MAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
_mail_options = {}
if _mail_backend.endswith("smtp.EmailBackend"):
    _mail_options = {
        "host": env("MAIL_HOST"),
        "port": env.int("MAIL_PORT", default=587),
        "username": env("MAIL_USER", default=""),
        "password": env("MAIL_PASSWORD", default=""),
        "use_tls": env.bool("MAIL_USE_TLS", default=True),
        "timeout": 10,
    }
MAILERS = {"default": {"BACKEND": _mail_backend, "OPTIONS": _mail_options}}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Rescue Dog <no-reply@rescuedog.local>")

# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
# Number of distinct flags that hides a report until a moderator reviews it.
FLAG_AUTO_HIDE_THRESHOLD = 3
# Guests and non-rescuers see locations snapped to this grid (degrees, ~550 m).
PUBLIC_LOCATION_GRID = 0.005
# How many reports one rescuer may have claimed / en route at once.
MAX_ACTIVE_CLAIMS_PER_RESCUER = 5

# ---------------------------------------------------------------------------
# Login lockout (django-axes): 5 failures for the same email from the same IP
# locks that combination for 1 hour. Works alongside the DRF "login" throttle.
# ---------------------------------------------------------------------------
AXES_FAILURE_LIMIT = env.int("AXES_FAILURE_LIMIT", default=5)
AXES_COOLOFF_TIME = timedelta(hours=1)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_USERNAME_FORM_FIELD = "email"
AXES_RESET_ON_SUCCESS = True
AXES_IPWARE_PROXY_COUNT = TRUSTED_PROXY_COUNT or None
AXES_LOCKOUT_CALLABLE = "accounts.lockout.lockout_response"

# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# Content-Security-Policy for everything Django serves (API, admin, API docs).
# No inline scripts, no third-party scripts, cannot be framed.
from django.utils.csp import CSP  # noqa: E402

SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:", *([BLOB_ORIGIN] if BLOB_ORIGIN else [])],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.NONE],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

# Browser features the API never needs.
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=60 * 60 * 24 * 30)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        # Lockouts, permission denials and suspicious requests (bad Host header, etc.)
        "axes": {"level": "WARNING"},
        "django.security": {"level": "WARNING"},
        "rescuedog.security": {"level": "INFO"},
    },
}
