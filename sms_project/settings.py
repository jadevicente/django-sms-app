# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_project/settings.py
# What:  Django project settings. Secrets and TextBee config are read from
#        the .env file (never hard-coded, never committed to GitHub).
# =============================================================================

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load variables from the .env file in the project root (next to manage.py).
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    """Read a True/False value from the environment."""
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_int(name, default):
    """Read a whole number from the environment, falling back to a default."""
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# -----------------------------------------------------------------------------
# Core security settings
# -----------------------------------------------------------------------------
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
DEBUG = env_bool("DJANGO_DEBUG", False)

if not SECRET_KEY:
    if DEBUG:
        # Only for local development when no key is set yet.
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise RuntimeError(
            "DJANGO_SECRET_KEY is missing. Copy .env.example to .env and fill it in."
        )

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]

# -----------------------------------------------------------------------------
# Applications
# -----------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "sms_app",  # our SMS application
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves CSS/JS when DEBUG=False
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # CSRF protection for all forms
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "sms_project.urls"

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
                # M3: adds the green/red TextBee connection dot to every page
                "sms_app.context_processors.textbee_status",
            ],
        },
    },
]

WSGI_APPLICATION = "sms_project.wsgi.application"

# -----------------------------------------------------------------------------
# Database (SQLite file, ignored by Git)
# -----------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# -----------------------------------------------------------------------------
# Language and time (Philippines)
# -----------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

# -----------------------------------------------------------------------------
# Static files (CSS, JavaScript)
# -----------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_USE_FINDERS = True  # lets runserver serve static files without collectstatic

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# -----------------------------------------------------------------------------
# Login, logout and sessions
# -----------------------------------------------------------------------------
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "send_sms"
LOGOUT_REDIRECT_URL = "login"

SESSION_COOKIE_AGE = 30 * 60      # log out after 30 minutes...
SESSION_SAVE_EVERY_REQUEST = True  # ...of inactivity (timer resets on each page)
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True

# Bootstrap alert colors for Django messages (error -> red "danger")
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "danger"}

# -----------------------------------------------------------------------------
# TextBee SMS gateway (values come from .env)
# -----------------------------------------------------------------------------
TEXTBEE_BASE_URL = os.getenv("TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1").rstrip("/")
TEXTBEE_API_KEY = os.getenv("TEXTBEE_API_KEY", "")
TEXTBEE_DEVICE_ID = os.getenv("TEXTBEE_DEVICE_ID", "")
TEXTBEE_SIM_SLOT = os.getenv("TEXTBEE_SIM_SLOT", "").strip()  # blank = phone's default SIM
TEXTBEE_TIMEOUT = env_int("TEXTBEE_TIMEOUT", 10)              # seconds

# App rules
SMS_DAILY_LIMIT = env_int("SMS_DAILY_LIMIT", 15)                # per user, per day
SMS_PENDING_WARNING_MINUTES = env_int("SMS_PENDING_WARNING_MINUTES", 5)

# Cache (used to remember the TextBee connection check for 60 seconds)
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Keep server logs readable; keys are never logged.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"sms_app": {"handlers": ["console"], "level": "INFO"}},
}
