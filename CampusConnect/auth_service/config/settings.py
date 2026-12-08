"""Réglages du service d'authentification CampusConnect.

Ordre de priorité d'une valeur non secrète : variable d'environnement > Config Server
(auth-service.yml) > valeur par défaut. Les secrets viennent UNIQUEMENT de l'environnement.
"""
import logging
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from .config_client import load_remote_config

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
REMOTE = load_remote_config()


def _bool(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _list(value):
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [v.strip() for v in str(value or "").split(",") if v.strip()]


def conf(env_name, remote_key, default=""):
    """env > Config Server > défaut."""
    if env_name in os.environ:
        return os.environ[env_name]
    if remote_key and remote_key in REMOTE:
        return REMOTE[remote_key]
    return default


DEBUG = _bool(os.getenv("DJANGO_DEBUG", "true"))

# ---------------------------------------------------------------- secrets
_DEV_SECRETS = {
    "DJANGO_SECRET_KEY": "dev-only-django-secret-key-change-me-0123456789",
    "JWT_SECRET": "dev-only-jwt-secret-change-me-0123456789abcdef",
    "QR_SIGNING_KEY": "dev-only-qr-signing-key-change-me-0123456789abcdef",
    # Clé Fernet de développement (32 octets en base64 urlsafe). NE JAMAIS l'utiliser en production.
    "BIOMETRIC_KEY": "ZGV2LW9ubHktYmlvbWV0cmljLWtleS0wMTIzNDU2Nzg=",
}


def secret(name):
    value = os.getenv(name)
    if value:
        return value
    if DEBUG:
        logging.getLogger(__name__).warning("SECRET_DEV_DEFAULT %s (génère un .env : python scripts/generate_env.py)", name)
        return _DEV_SECRETS[name]
    raise ImproperlyConfigured(f"{name} est obligatoire quand DJANGO_DEBUG=false")


SECRET_KEY = secret("DJANGO_SECRET_KEY")
JWT_SECRET = secret("JWT_SECRET")
QR_SIGNING_KEY = secret("QR_SIGNING_KEY").encode()
BIOMETRIC_KEY = secret("BIOMETRIC_KEY")
if len(JWT_SECRET) < 32:
    raise ImproperlyConfigured("JWT_SECRET doit faire au moins 32 caractères")
if len(QR_SIGNING_KEY) < 32:
    raise ImproperlyConfigured("QR_SIGNING_KEY doit faire au moins 32 octets")

# ---------------------------------------------------------------- hôtes / proxy
_default_hosts = "localhost,127.0.0.1,.trycloudflare.com,.ngrok-free.app,.ngrok-free.dev,.ngrok.app,.loca.lt,auth-service,auth_service" if DEBUG else "localhost"
ALLOWED_HOSTS = _list(os.getenv("DJANGO_ALLOWED_HOSTS", _default_hosts))
# Derrière un tunnel HTTPS ou la Gateway : faire confiance à X-Forwarded-Host / -Proto.
TRUST_PROXY_HEADERS = _bool(os.getenv("TRUST_PROXY_HEADERS", "true" if DEBUG else "false"))
if TRUST_PROXY_HEADERS:
    USE_X_FORWARDED_HOST = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = _list(os.getenv("CSRF_TRUSTED_ORIGINS", "https://*.trycloudflare.com,https://*.ngrok-free.app,https://*.ngrok-free.dev,https://*.loca.lt"))

# ---------------------------------------------------------------- applications
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "authentication.apps.AuthenticationConfig",
    "facial_auth.apps.FacialAuthConfig",
    "fingerprint_auth.apps.FingerprintAuthConfig",
    "webui.apps.WebUIConfig",
]
AUTH_USER_MODEL = "authentication.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "authentication.middleware.RequestIdMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

# ---------------------------------------------------------------- base de données
DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").lower()
if DB_ENGINE == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.getenv("SQLITE_PATH", BASE_DIR / "db.sqlite3")}}
elif DB_ENGINE in ("postgresql", "postgres"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "auth_db"),
        "USER": os.getenv("DB_USER", "auth_user"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }}
else:
    raise ImproperlyConfigured(f"DB_ENGINE non supporté : {DB_ENGINE}")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- mots de passe (NFR-01 : Argon2id)
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

# ---------------------------------------------------------------- i18n / statiques
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_AUTOREFRESH = DEBUG

# ---------------------------------------------------------------- DRF / CORS
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser", "rest_framework.parsers.MultiPartParser"],
    "EXCEPTION_HANDLER": "authentication.api.exception_handler.api_exception_handler",
    "UNAUTHENTICATED_USER": None,
}
CORS_ALLOWED_ORIGINS = _list(os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173,http://localhost:8080"))
CORS_ALLOW_HEADERS = ["authorization", "content-type", "accept", "x-request-id"]

# ---------------------------------------------------------------- JWT (D3)
JWT_ISSUER = "campusconnect-auth"
JWT_REGISTRATION_AUDIENCE = "campusconnect-registration"
JWT_ACCESS_TTL_MINUTES = int(os.getenv("JWT_ACCESS_TTL_MINUTES", "15"))
JWT_REFRESH_TTL_DAYS = int(os.getenv("JWT_REFRESH_TTL_DAYS", "7"))
JWT_REGISTRATION_TTL_MINUTES = 30

# ---------------------------------------------------------------- configuration métier (D12, D13, D15, D16)
AUTH_ENABLED_METHODS = [m.upper() for m in _list(conf("AUTH_ENABLED_METHODS", "app.auth.enabled-methods", "PASSWORD,FINGERPRINT,FACE"))]
REGISTRATION_REQUIRED_STEPS = [s.upper() for s in _list(conf("REGISTRATION_REQUIRED_STEPS", "app.auth.registration.required-steps", "FINGERPRINT,FACE"))]
REGISTRATION_EXPIRES_HOURS = int(conf("REGISTRATION_EXPIRES_HOURS", "app.auth.registration.expires-hours", 24))
ADMIN_APPROVAL_ROLES = [r.upper() for r in _list(conf("ADMIN_APPROVAL_ROLES", "app.auth.admin-approval-roles", "LECTURER,ADMIN"))]
MAX_FINGERPRINTS = int(conf("MAX_FINGERPRINTS", "app.auth.max-fingerprints", 5))
# URL publique du QR. Vide = déduite de la requête (pratique avec un tunnel HTTPS dont l'URL change).
QR_PUBLIC_BASE_URL = str(conf("QR_PUBLIC_BASE_URL", "app.auth.qr.base-url", "")).rstrip("/")
# Page CMM : URL absolue, ou chemin relatif (page provisoire servie par ce service).
CMM_PAGE_URL = str(conf("CMM_PAGE_URL", "app.auth.qr.cmm-page-url", "/cmm")).rstrip("/")
for _m in AUTH_ENABLED_METHODS:
    if _m not in ("PASSWORD", "FINGERPRINT", "FACE"):
        raise ImproperlyConfigured(f"Méthode inconnue dans AUTH_ENABLED_METHODS : {_m}")
for _s in REGISTRATION_REQUIRED_STEPS:
    if _s not in ("FINGERPRINT", "FACE") or _s not in AUTH_ENABLED_METHODS:
        raise ImproperlyConfigured(f"Étape d'inscription obligatoire {_s} : méthode absente de AUTH_ENABLED_METHODS")

# Limitation (AUTH-10, NFR-03)
THROTTLE_LOGIN_MAX_FAILURES = int(conf("THROTTLE_LOGIN_MAX_FAILURES", "app.auth.throttle.login-max-failures", 5))
THROTTLE_LOGIN_WINDOW_SECONDS = 15 * 60
THROTTLE_LOGIN_LOCK_SECONDS = 15 * 60
THROTTLE_REGISTER_PER_HOUR = int(conf("THROTTLE_REGISTER_PER_HOUR", "app.auth.throttle.register-per-hour", 10))
THROTTLE_QR_SCAN_PER_MINUTE = int(conf("THROTTLE_QR_SCAN_PER_MINUTE", "app.auth.throttle.qr-scan-per-minute", 30))
THROTTLE_PUBLIC_PER_MINUTE = int(conf("THROTTLE_PUBLIC_PER_MINUTE", "app.auth.throttle.public-per-minute", 20))

# ---------------------------------------------------------------- biométrie
BIOMETRIC_POLICY_VERSION = "1.0"
WEBAUTHN_RP_NAME = "CampusConnect"
# Vides = déduits de l'hôte de la requête (tunnel HTTPS). À fixer en production.
WEBAUTHN_RP_ID = os.getenv("WEBAUTHN_RP_ID", "")
WEBAUTHN_ORIGIN = os.getenv("WEBAUTHN_ORIGIN", "")
WEBAUTHN_POLICY_VERSION = BIOMETRIC_POLICY_VERSION
WEBAUTHN_MAX_CREDENTIALS = MAX_FINGERPRINTS

FACE_ENGINE = os.getenv("FACE_ENGINE", "onnx").lower()          # onnx | fake (tests)
FACE_MODELS_DIR = Path(os.getenv("FACE_MODELS_DIR", BASE_DIR / "models"))
FACE_THRESHOLD = float(os.getenv("FACE_THRESHOLD", "0.40"))      # similarité cosinus à calibrer (D5)
FACE_CONSISTENCY_THRESHOLD = float(os.getenv("FACE_CONSISTENCY_THRESHOLD", "0.20"))
FACE_MIN_DET_SCORE = float(os.getenv("FACE_MIN_DET_SCORE", "0.60"))
FACE_MIN_SIZE_PX = int(os.getenv("FACE_MIN_SIZE_PX", "80"))
FACE_LIVENESS_TURN = float(os.getenv("FACE_LIVENESS_TURN", "0.20"))   # amplitude de rotation de la tête exigée
FACE_LIVENESS_NEUTRAL_MAX = float(os.getenv("FACE_LIVENESS_NEUTRAL_MAX", "0.16"))
FACE_CHALLENGE_TTL_SECONDS = 60
FACE_MIN_FRAMES, FACE_MAX_FRAMES = 3, 6
FACE_MAX_FRAME_BYTES = 2 * 1024 * 1024

# ---------------------------------------------------------------- découverte de services (Eureka)
EUREKA_ENABLED = _bool(os.getenv("EUREKA_ENABLED", "false"))
EUREKA_URL = os.getenv("EUREKA_URL", "http://localhost:8761/eureka").rstrip("/")
EUREKA_APP_NAME = os.getenv("EUREKA_APP_NAME", "AUTH-SERVICE")
EUREKA_INSTANCE_HOST = os.getenv("EUREKA_INSTANCE_HOST", "")      # nom ou IP joignable par la Gateway
EUREKA_INSTANCE_PORT = int(os.getenv("EUREKA_INSTANCE_PORT", os.getenv("PORT", "8081")))

# ---------------------------------------------------------------- interface de test (téléphone)
ENABLE_TEST_UI = _bool(os.getenv("ENABLE_TEST_UI", "true" if DEBUG else "false"))

# ---------------------------------------------------------------- durcissement hors développement
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

# ---------------------------------------------------------------- journaux JSON (NFR-05, NFR-08)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "authentication.middleware.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
    "loggers": {"django.server": {"level": "WARNING"}},
}
