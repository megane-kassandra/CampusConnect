import os
import sys

from django.apps import AppConfig


def _is_serving_process():
    """Vrai pour gunicorn / runserver (processus enfant), faux pour migrate, test, shell…"""
    argv = " ".join(sys.argv)
    if "gunicorn" in argv or "uvicorn" in argv:
        return True
    if "runserver" in sys.argv:
        return os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv
    return False


class AuthenticationConfig(AppConfig):
    name = "authentication"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings
        if settings.EUREKA_ENABLED and _is_serving_process():
            from .discovery import EurekaClient
            EurekaClient(settings.EUREKA_URL, settings.EUREKA_APP_NAME, settings.EUREKA_INSTANCE_HOST,
                         settings.EUREKA_INSTANCE_PORT).start()
