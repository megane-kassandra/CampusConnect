from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView
from core.views import health

from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("web/", include("webui.urls")),
    path("health", health, name="health"),
    path("api/library/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/library/", include("core.urls")),
    path("api/library/", include("catalog.urls")),
    path("api/library/", include("loans.urls")),
    path("api/library/", include("reservations.urls")),
    path("", include("django_prometheus.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
