import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load secrets (e.g. oneID_CLIENT_SECRET) from backend/.env if present. Real env
# vars already in the environment take precedence and are never overwritten.
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', "my_super_secret_key")

# Default True for local dev. Production sets DJANGO_DEBUG=False in the container
# env so tracebacks/internals are never exposed.
DEBUG = os.getenv("DJANGO_DEBUG", "True").strip().lower() not in ("false", "0", "no")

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
    'corsheaders',
    'api.apps.ApiConfig',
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
        'DIRS': [BASE_DIR.parent / 'frontend' / 'templates'],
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
    # Bearer (MyID) auth is applied per-view on the SSO endpoints, not globally,
    # so the team's existing AllowAny endpoints are unaffected.
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
    ],
}

# Token-based SSO uses the Authorization header (no cookies), so plain allow-all
# CORS is sufficient — no credentialed CORS needed. Matches the team's setup.
from corsheaders.defaults import default_methods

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

# ─── MyID / DHP SSO (OAuth2 Authorization Code + PKCE, OIDC) ──────────
# Confidential client. REDIRECT_URI must match the SSO console EXACTLY.
MYID_SSO = {
    # Must equal the SSO "issuer" from /.well-known/openid-configuration.
    # Playground keeps everything under a /sso prefix; production does not.
    #   playground → https://playground.dhp.uz/sso
    #   production → https://sso.dhp.uz
    "BASE_URL": "https://playground.dhp.uz/sso",
    "CLIENT_ID": "ai-bi.conf.web",
    # Real secret is supplied via the oneID_CLIENT_SECRET env var (never
    # committed). The variable name is just a label — it does not change which
    # SSO is contacted (that is BASE_URL above).
    "CLIENT_SECRET": os.getenv("oneID_CLIENT_SECRET", ""),
    # Must match the SSO console EXACTLY: port 8081, NO trailing slash. So run the
    # backend on :8081 (`python manage.py runserver 8081`) for the callback to land.
    "REDIRECT_URI": "http://localhost:8081/auth/callback",
    # Space-separated OIDC scopes. openid required; profile = name claims.
    # practitioner is RESTRICTED (clinician accounts only) and caused access_denied
    # on a non-practitioner account — add it back once you have such an account.
    "SCOPE": "openid profile",
}

# DEV ONLY: enables /auth/dev-login/ (fake MyID, no real SSO). The view also
# requires DEBUG, so this can never take effect in production.
MYID_DEV_LOGIN = True

# Where to send users after login / where login lives.
# In DEV the SPA lives on the frontend dev server (:3000, see frontend
# vite.config.ts), so the post-login redirect must be an ABSOLUTE URL to that
# origin — a relative "/chat" would resolve against Django (:8000), where
# APPEND_SLASH turns it into the "/chat/" API endpoint (405). In production
# Django serves the SPA itself, so a relative path is fine.
LOGIN_URL = "/auth/login/"
if DEBUG:
    LOGIN_REDIRECT_URL = "http://localhost:8082/chat"
    LOGOUT_REDIRECT_URL = "http://localhost:8082/"
else:
    LOGIN_REDIRECT_URL = "/chat"
    LOGOUT_REDIRECT_URL = "/"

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
