import os
from django.core.wsgi import get_wsgi_application
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

from django.conf import settings
from config.eureka import register
register(
    enabled=getattr(settings, "EUREKA_ENABLED", False),
    server_url=getattr(settings, "EUREKA_SERVER_URL", "http://localhost:8761/eureka/"),
    app_name=getattr(settings, "SERVICE_NAME", "library-service"),
    host=getattr(settings, "EUREKA_INSTANCE_HOST", "localhost"),
    port=getattr(settings, "SERVICE_PORT", 8087),
)
