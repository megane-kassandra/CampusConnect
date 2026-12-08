"""Détection de l'origine publique derrière la Gateway et un tunnel HTTPS (Cloudflare).

Le tunnel envoie X-Forwarded-Proto: https ; la Gateway y ajoute « http » (`https,http`). Django doit retenir
le premier élément, sinon l'origine WebAuthn et l'URL des QR codes restent en http:// et échouent sur HTTPS.
"""
import pytest
from django.test import RequestFactory

from authentication.api.common import make_context, public_base_url, request_origin

HOST = "demo-campus.trycloudflare.com"


@pytest.fixture
def behind_proxy(settings):
    settings.ALLOWED_HOSTS = [HOST, "localhost", "testserver"]
    settings.TRUST_PROXY_HEADERS = True
    settings.USE_X_FORWARDED_HOST = True
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    settings.WEBAUTHN_RP_ID = ""
    settings.WEBAUTHN_ORIGIN = ""
    settings.QR_PUBLIC_BASE_URL = ""


def _request(**headers):
    return RequestFactory().get("/api/auth/me", **headers)


def test_origin_is_https_when_gateway_appends_http(behind_proxy):
    request = _request(HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO="https,http")
    assert request_origin(request) == f"https://{HOST}"
    assert public_base_url(request) == f"https://{HOST}"
    context = make_context(request)
    assert context.origin == f"https://{HOST}"
    assert context.rp_id == HOST


def test_origin_is_https_with_single_header_value(behind_proxy):
    assert request_origin(_request(HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO="https")) == f"https://{HOST}"


def test_origin_stays_http_without_forwarded_proto(behind_proxy):
    """Régression : une Gateway qui supprime X-Forwarded-Proto fait retomber l'origine en http://."""
    assert request_origin(_request(HTTP_HOST=HOST)) == f"http://{HOST}"


def test_forwarded_proto_ignored_when_proxy_not_trusted(settings):
    settings.ALLOWED_HOSTS = [HOST]
    settings.SECURE_PROXY_SSL_HEADER = None
    assert request_origin(_request(HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO="https")) == f"http://{HOST}"


def test_portal_reports_server_origin(behind_proxy, settings, client):
    settings.ENABLE_TEST_UI = True
    response = client.get("/app/", HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO="https,http")
    assert response.status_code == 200
    assert response.context["config"]["serverOrigin"] == f"https://{HOST}"
    assert b'id="origin-warning"' in response.content
