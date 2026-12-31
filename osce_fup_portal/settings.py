"""Django settings. Everything that varies comes from the environment (or .env)."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    if value not in ("true", "false"):
        raise ImproperlyConfigured(f"{name} must be True or False")
    return value == "true"


def env_int(name: str, default: int, low: int, high: int) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    if not value.isdigit() or not low <= int(value) <= high:
        raise ImproperlyConfigured(f"{name} must be a whole number from {low} to {high}")
    return int(value)


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
if len(SECRET_KEY) < 32 or SECRET_KEY.startswith(("django-insecure", "your-secret", "replace-")):
    raise ImproperlyConfigured(
        "Set DJANGO_SECRET_KEY (at least 32 random characters) in the environment or .env. "
        'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(50))"'
    )

DEBUG = env_bool("DJANGO_DEBUG", False)


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# Origins with scheme, for example https://fup.example.org
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# Only behind a proxy that always overwrites X-Forwarded-Proto.
SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https")
    if env_bool("DJANGO_TRUST_X_FORWARDED_PROTO", False)
    else None
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "fup_consult",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "fup_consult.csp.ContentSecurityPolicyMiddleware",
    "fup_consult.request_size.RequestSizeLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "osce_fup_portal.urls"
WSGI_APPLICATION = "osce_fup_portal.wsgi.application"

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

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("DJANGO_DB_PATH") or BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20},  # the web process and the batch worker share the file
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Result files are never served from a URL; only the download view reads them.
MEDIA_ROOT = Path(os.getenv("DJANGO_MEDIA_ROOT") or BASE_DIR / "media")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "admin:login"

# Turn on when the site is served over HTTPS.
_https = env_bool("DJANGO_HTTPS", False)
SESSION_COOKIE_SECURE = _https
CSRF_COOKIE_SECURE = _https
SECURE_SSL_REDIRECT = _https
SECURE_HSTS_SECONDS = env_int("DJANGO_HSTS_SECONDS", 3600, 0, 63_072_000) if _https else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_HSTS_PRELOAD", False)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

# Requests from 127.0.0.1 need no login. Set False behind any reverse proxy.
OSCE_ALLOW_LOOPBACK = env_bool("OSCE_ALLOW_LOOPBACK", True)

OSCE_PERFILPROV_BASE = os.getenv(
    "OSCE_PERFILPROV_BASE", "https://eap.oece.gob.pe/perfilprov-bus/1.0"
)
OSCE_FUP_BASE = os.getenv("OSCE_FUP_BASE", "https://eap.oece.gob.pe/ficha-proveedor-cns/1.0")
OSCE_API_TIMEOUT = env_int("OSCE_API_TIMEOUT", 30, 1, 300)
OSCE_API_MAX_RETRIES = env_int("OSCE_API_MAX_RETRIES", 3, 0, 5)

BATCH_CONCURRENCY = env_int("BATCH_CONCURRENCY", 4, 1, 20)
BATCH_MAX_UPLOAD_BYTES = env_int("BATCH_MAX_UPLOAD_KB", 2048, 1, 20480) * 1024
BATCH_MAX_ROWS = env_int("BATCH_MAX_ROWS", 50_000, 1, 200_000)
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024  # non-file form data

# Request limits per user or address, per minute and per web process. 0 turns one off.
LOOKUP_RATE_PER_MINUTE = env_int("LOOKUP_RATE_PER_MINUTE", 30, 0, 10_000)
UPLOAD_RATE_PER_MINUTE = env_int("UPLOAD_RATE_PER_MINUTE", 10, 0, 10_000)
LOGIN_RATE_PER_MINUTE = env_int("LOGIN_RATE_PER_MINUTE", 10, 0, 10_000)
# Pending or running batches one user may have.
MAX_ACTIVE_BATCHES = env_int("MAX_ACTIVE_BATCHES", 5, 1, 100)
# Outbound requests to the provider, per process. 0 turns the pause off.
OSCE_MAX_REQUESTS_PER_SECOND = env_int("OSCE_MAX_REQUESTS_PER_SECOND", 5, 0, 100)
# Finished batches and their files are deleted after this many days. 0 keeps them.
BATCH_RETENTION_DAYS = env_int("BATCH_RETENTION_DAYS", 30, 0, 3650)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "fup_consult.redaction.RedactingFilter"}},
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "simple",
            "filters": ["redact"],
        },
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "fup_consult": {"level": "INFO"},
        # Request paths contain RUC numbers, so these go through the filter too.
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
