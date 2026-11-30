from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", RedirectView.as_view(url="/app/", permanent=False)),
    path("app/", views.app, name="app"),
    path("cmm/<uuid:user_id>", views.cmm, name="cmm"),
]
