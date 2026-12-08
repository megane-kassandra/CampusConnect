from django.conf import settings
from django.http import Http404
from django.shortcuts import render

from authentication.api.common import request_origin


def _enabled():
    if not settings.ENABLE_TEST_UI:
        raise Http404


def app(request):
    _enabled()
    config = {
        "required": settings.REGISTRATION_REQUIRED_STEPS,
        "methods": settings.AUTH_ENABLED_METHODS,
        # Origine telle que le serveur la reconstruit (WebAuthn, QR) : comparée à celle du navigateur par app.js.
        "serverOrigin": request_origin(request),
    }
    return render(request, "webui/index.html", {"config": config})


def cmm(request, user_id):
    _enabled()
    return render(request, "webui/cmm.html", {"user_id": user_id})
