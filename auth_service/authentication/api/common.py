from django.conf import settings
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.views import APIView

from authentication.container import get_container
from authentication.domain.dto import AuthContext
from authentication.domain.enums import UserStatus
from authentication.domain.exceptions import Forbidden, Unauthorized
from authentication.models import User


def client_ip(request):
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "-")


def request_origin(request):
    return f"{'https' if request.is_secure() else 'http'}://{request.get_host()}"


def public_base_url(request):
    """URL publique pour les QR codes : réglage de production, sinon déduite de la requête."""
    return settings.QR_PUBLIC_BASE_URL or request_origin(request)


def make_context(request):
    host = request.get_host()
    hostname = host[1:host.index("]")] if host.startswith("[") else host.split(":")[0]
    return AuthContext(
        ip=client_ip(request), user_agent=request.META.get("HTTP_USER_AGENT", ""),
        request_id=getattr(request, "request_id", "-"),
        rp_id=settings.WEBAUTHN_RP_ID or hostname,
        origin=settings.WEBAUTHN_ORIGIN or request_origin(request))


def cmm_url(request, user_id):
    base = settings.CMM_PAGE_URL
    if base.startswith("/"):
        base = request_origin(request) + base
    return f"{base}/{user_id}"


def bearer_token(request):
    header = request.META.get("HTTP_AUTHORIZATION", "")
    parts = header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise Unauthorized()
    return parts[1]


class AlwaysJSON(DefaultContentNegotiation):
    """Réponse JSON quel que soit l'en-tête Accept (un navigateur qui scanne un QR envoie text/html)."""

    def select_renderer(self, request, renderers, format_suffix=None):
        return renderers[0], renderers[0].media_type


class BaseView(APIView):
    content_negotiation_class = AlwaysJSON
    authentication_classes = []
    permission_classes = []

    @property
    def c(self):
        return get_container()

    def throttle_public(self, request, scope, limit=None, window=60):
        self.c.limiter.hit(f"{scope}", client_ip(request), limit or settings.THROTTLE_PUBLIC_PER_MINUTE, window)


class AuthenticatedView(BaseView):
    """Authentifie par jeton portant : 'access' et/ou 'registration' (matrice des droits §10)."""
    tokens = ("access",)
    roles = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        raw = bearer_token(request)
        claims = kind = None
        if "registration" in self.tokens:
            try:
                claims, kind = self.c.tokens.decode_registration(raw), "registration"
            except Unauthorized:
                pass
        if claims is None and "access" in self.tokens:
            try:
                claims, kind = self.c.tokens.decode_access(raw), "access"
            except Unauthorized:
                pass
        if claims is None:
            raise Unauthorized()
        user = User.objects.filter(pk=claims["sub"]).first()
        if user is None:
            raise Unauthorized()
        if kind == "access" and user.status != UserStatus.ACTIVE.value:
            raise Unauthorized()
        if kind == "registration" and user.status != UserStatus.REGISTERING.value:
            raise Unauthorized()
        if self.roles and user.role not in self.roles:
            raise Forbidden()
        request.account, request.token_kind = user, kind


class AdminView(AuthenticatedView):
    roles = ("ADMIN",)
