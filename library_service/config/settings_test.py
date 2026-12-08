import os
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-django-secret-key-not-for-production-0001")
os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-with-at-least-32-characters")
os.environ["DB_ENGINE"] = "sqlite"

from .settings import *  # noqa

# Indique qu'on est en mode test
TESTING = True

# Désactiver l'authentification et les permissions globales pour les tests API
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.ContractPagination",
    "PAGE_SIZE": 20
}
