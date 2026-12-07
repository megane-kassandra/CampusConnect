from django.contrib import admin
from django.urls import include, path

from authentication.api.views import HealthView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health", HealthView.as_view()),
    path("api/auth/", include("authentication.api.urls")),
    path("api/auth/", include("facial_auth.urls")),
    path("api/auth/", include("fingerprint_auth.urls")),
    path("", include("webui.urls")),
]
