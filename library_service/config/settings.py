"""Réglages. Valeur non secrète : variable d'environnement > Config Server > défaut."""
import os
from pathlib import Path

from dotenv import load_dotenv

from config.config_client import load_remote_config

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

REMOTE = load_remote_config(os.environ)


def env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(f"Variable d'environnement manquante : {name}")
    return value


def cfg(env_name, remote_key, default=""):
    if env_name in os.environ:
        return os.environ[env_name]
    if remote_key in REMOTE:
        return str(REMOTE[remote_key])
    return default


SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
# On force DEBUG à True pour voir les erreurs en détail
DEBUG = env("DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "*").split(",") if h.strip()]
APPEND_SLASH = False

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "django_prometheus",
    "core",
    "catalog",
    "loans",
    "reservations",
    "webui",  # <--- Ajout de l'application frontend
]

MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.RequestIdMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# <--- Ajout de la configuration TEMPLATES
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
            ],
        },
    },
]

if env("DB_ENGINE", "postgres") == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": cfg("DB_NAME", "database.name", "library_db"),
            "USER": env("DB_USER", "library_user"),
            "PASSWORD": env("DB_PASSWORD", required=True),
            "HOST": cfg("DB_HOST", "database.host", "localhost"),
            "PORT": cfg("DB_PORT", "database.port", "5436"),
        }
    }

LANGUAGE_CODE = "fr"
TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.authentication.CampusConnectJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.ContractPagination",
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.exception_handler",
}

JWT_SECRET = env("JWT_SECRET", required=True)
JWT_ALGORITHM = "HS256"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Configuration pour les fichiers uploadés (images)
import os
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
