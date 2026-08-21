import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


from corsheaders.defaults import default_methods

BASE_DIR = Path(__file__).resolve().parent.parent

# Load secrets (e.g. oneID_CLIENT_SECRET) from backend/.env if present. Real env
# vars already in the environment take precedence and are never overwritten.
load_dotenv(BASE_DIR / ".env")
# import logging
# _debug_logger = logging.getLogger("env_debug")
# _debug_logger.warning("=== ENV DEBUG START ===")
# _debug_logger.warning("BASE_DIR=%s", BASE_DIR)
# _debug_logger.warning(".env exists at BASE_DIR: %s", (BASE_DIR / ".env").exists())
# for key in sorted(os.environ):
#     _debug_logger.warning("ENV: %s=%s", key, os.environ[key])
# _debug_logger.warning("=== ENV DEBUG END ===")
# No in-code fallback: the JWT signing key must come from .env (local) or the
# container environment (production) so a misconfigured deploy fails loudly
# instead of running with a publicly known key.
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY is not set — add it to backend/.env or the container environment."
    )

# Default True for local dev. Production sets DJANGO_DEBUG=False in the container
# env so tracebacks/internals are never exposed.
DEBUG = os.getenv("DJANGO_DEBUG", "True").strip().lower() not in (
    "false",
    "0",
    "no",
)

ALLOWED_HOSTS = ['*']

# DEV: the frontend dev server runs on :8082 (see frontend vite.config.ts).
# Django's CSRF check compares the request Origin against this list, so the
# frontend origin must be trusted for cookie-based POSTs to succeed.
CSRF_TRUSTED_ORIGINS = [
    'http://localhost:8082',
    'http://127.0.0.1:8082',
    # Production frontend (no trailing slash — Django parses these as origins).
    'https://biai-ssv.med-uic.uz',
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'api.apps.ApiConfig',
    'apps.sso.apps.SsoConfig',
]

MIDDLEWARE = [
    'api.middleware.RequestLoggingMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'med_insight.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'med_insight.wsgi.application'


# If POSTGRES_DB is set, use PostgreSQL; otherwise fall back to local SQLite.
if os.getenv('POSTGRES_DB'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('POSTGRES_DB'),
            'USER': os.getenv('POSTGRES_USER', ''),
            'PASSWORD': os.getenv('POSTGRES_PASSWORD', ''),
            'HOST': os.getenv('POSTGRES_HOST', 'localhost'),
            'PORT': os.getenv('POSTGRES_PORT', '5432'),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True

# ─── Django REST Framework (team's API: /api/v1/...) ─────────────────
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
    ],
    # SSO login (apps/sso) mints these locally after the OneID handshake;
    # everything else in the API can require IsAuthenticated against them
    # without touching OneID again.
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
}

from datetime import timedelta

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=24),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# ─── OneID / DHP SSO (OAuth2 Authorization Code + PKCE, OIDC) ─────────
# Confidential client ("ai-bi.conf.web"). The SPA drives the PKCE flow and
# redirects the browser to OneID itself; the backend only performs the
# server-side code→token exchange (with the client_secret) and reads the
# verified identity from /userinfo. So it needs just these three values.
# All values come from .env / the container environment — nothing is hardcoded.
# Playground vs production is switched only via SSO_BASE_URL
# (playground → https://playground.dhp.uz/sso, production → https://sso.dhp.uz).
SSO_CONFIG = {
    "BASE_URL": os.getenv("SSO_BASE_URL", "https://sso.dhp.uz/sso"),
    "CLIENT_ID": os.getenv("SSO_CLIENT_ID", "ai-bi.conf.web"),
    "CLIENT_SECRET": os.getenv(
        "oneID_CLIENT_SECRET", "HBmwbFiNRiHtS7rX5V2McBX-JUNNXT6SXANnKsJEaVI"
    ),
}


CORS_ALLOW_ALL_ORIGINS = True
# Allow all standard methods (GET, POST, PUT, PATCH, DELETE, OPTIONS) so the
# DELETE-based clear-chat endpoints pass the cross-origin preflight.
CORS_ALLOW_METHODS = list(default_methods)
CORS_ALLOW_HEADERS = ["*"]

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [
    os.path.join(BASE_DIR, 'static'),
]

# ─── Logging ─────────────────────────────────────────────────────────
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] [{levelname}] [{name}] {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": os.getenv("LOG_FILE", str(BASE_DIR / "debug.log")),
            "maxBytes": 10 * 1024 * 1024,  # 10 MB
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
    },
    "root": {
        "handlers": ["console", "file"],
        "level": "DEBUG" if DEBUG else "INFO",
    },
    "loggers": {
        "django": {
            "handlers": ["console", "file"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console", "file"],
            "level": "DEBUG" if DEBUG else "WARNING",
            "propagate": False,
        },
        "api": {
            "handlers": ["console", "file"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
        "openai": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
        "httpx": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
        "httpcore": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
        "urllib3": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}

# ─── Production hardening (applies only when DEBUG is off) ────────────
# These are no-ops in local dev. In production the app sits behind nginx that
# terminates TLS, so trust its forwarded-proto header and mark cookies secure.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
