import os
import secrets
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
VAR = Path(os.getenv("STATE_DIR", BASE_DIR / "var"))
VAR.mkdir(exist_ok=True, parents=True)
PRODUCTION = os.getenv("ENVIRONMENT", "preview") == "production"
DEBUG = False
VERCEL_HOSTS = []
if PRODUCTION:
    SECRET_KEY = os.environ["SECRET_KEY"]
    ORIGIN = os.environ["SITE_ORIGIN"].rstrip("/")
    if (
        len(SECRET_KEY) < 50
        or not ORIGIN.startswith("https://")
        or not os.environ["DATABASE_URL"].startswith(("postgres://", "postgresql://"))
    ):
        raise ImproperlyConfigured(
            "Production requires a long secret, HTTPS origin and PostgreSQL."
        )
else:
    key = VAR / "dev.key"
    try:
        with key.open("x") as f:
            key.chmod(0o600)
            f.write(secrets.token_urlsafe(64))
    except FileExistsError:
        pass
    SECRET_KEY = key.read_text()
    VERCEL_ORIGIN = (
        os.getenv("VERCEL_PROJECT_PRODUCTION_URL") or os.getenv("VERCEL_URL")
    )
    if os.getenv("CODEX_PREVIEW_HOST"):
        ORIGIN = "https://" + os.environ["CODEX_PREVIEW_HOST"]
    elif VERCEL_ORIGIN:
        ORIGIN = "https://" + VERCEL_ORIGIN
    else:
        ORIGIN = "http://localhost:3000"
    VERCEL_HOSTS = [
        urlsplit("//" + host).hostname
        for host in (
            os.getenv("VERCEL_URL"),
            os.getenv("VERCEL_PROJECT_PRODUCTION_URL"),
        )
        if host
    ]
ALLOWED_HOSTS = [urlsplit(ORIGIN).hostname]
if not PRODUCTION:
    ALLOWED_HOSTS.extend(VERCEL_HOSTS)
    ALLOWED_HOSTS.extend(["localhost", "127.0.0.1", "[::1]", "testserver"])
ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS))
CSRF_TRUSTED_ORIGINS = [ORIGIN] + (
    []
    if PRODUCTION
    else [
        f"https://{host}"
        for host in VERCEL_HOSTS
        if f"https://{host}" != ORIGIN
    ]
)
INSTALLED_APPS = [
    "desk.apps.ConsoleConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "axes",
    "reversion",
    "desk.apps.DeskConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "desk.middleware.Protection",
    "axes.middleware.AxesMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{VAR}/app.sqlite3", conn_max_age=60, conn_health_checks=True
    )
}
if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    DATABASES["default"]["OPTIONS"] = {"transaction_mode": "IMMEDIATE", "timeout": 20}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + i + "Validator"}
    for i in ["UserAttributeSimilarity", "CommonPassword", "NumericPassword"]
] + [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 14},
    }
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=20)
AXES_LOCKOUT_PARAMETERS = ["ip_address", "username"]
AXES_RESET_ON_SUCCESS = True
AXES_SENSITIVE_PARAMETERS = ["username", "password", "otp_token", "csrfmiddlewaretoken"]
AXES_ENABLE_ACCESS_FAILURE_LOG = False
OTP_TOTP_ISSUER = "Nyay Dwaar"
REQUIRE_MFA = PRODUCTION or os.getenv("MFA") == "1"
PASSWORD_RESET_TIMEOUT = 3600
SESSION_COOKIE_AGE = 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = PRODUCTION
SECURE_HSTS_SECONDS = 31536000 if PRODUCTION else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("HSTS_SUBDOMAINS") == "1"
SECURE_HSTS_PRELOAD = os.getenv("HSTS_PRELOAD") == "1"
SECURE_REFERRER_POLICY = "same-origin"
TRUST_PROXY = os.getenv("TRUST_PROXY") == "1"
if TRUST_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = not PRODUCTION
MEDIA_ROOT = VAR / "public"
MEDIA_URL = "/images/"
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 2
FILE_UPLOAD_PERMISSIONS = 0o600
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if PRODUCTION
    else "django.core.mail.backends.filebased.EmailBackend"
)
EMAIL_FILE_PATH = VAR / "mail"
EMAIL_HOST = os.getenv("SMTP_HOST", "")
EMAIL_PORT = int(os.getenv("SMTP_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv("FROM_ADDRESS", "preview@nyay.invalid")
STRIPE_KEY = os.getenv("STRIPE_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
LIVE_PAYMENTS_APPROVED = PRODUCTION and os.getenv("LIVE_PAYMENTS_APPROVED") == "yes"
if STRIPE_KEY and not STRIPE_KEY.startswith("sk_live_" if LIVE_PAYMENTS_APPROVED else "sk_test_"):
    raise ImproperlyConfigured("Check payment mode.")
# Keep request bodies, search terms, reset URLs and stack traces out of server logs.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"quiet": {"class": "logging.NullHandler"}},
    "loggers": {
        key: {"handlers": ["quiet"], "propagate": False}
        for key in ("django.request", "django.security", "django.server", "axes", "stripe")
    },
}
OTP_ADMIN_HIDE_SENSITIVE_DATA = True
CSRF_FAILURE_VIEW = "desk.views.csrf_failure"
