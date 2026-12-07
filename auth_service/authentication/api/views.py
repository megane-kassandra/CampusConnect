import html

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from rest_framework.response import Response

from authentication.domain.dto import AuthRequest
from authentication.domain.enums import AuthMethod, UserStatus
from authentication.domain.exceptions import DomainError
from authentication.models import AuthEvent, User

from . import serializers as s
from .common import (AdminView, AuthenticatedView, BaseView, client_ip, cmm_url, make_context, public_base_url)


def paginate(request, queryset, mapper):
    try:
        page = max(1, int(request.query_params.get("page", 1)))
        size = min(100, max(1, int(request.query_params.get("pageSize", 20))))
    except ValueError:
        page, size = 1, 20
    total = queryset.count()
    items = [mapper(o) for o in queryset[(page - 1) * size: page * size]]
    return Response({"items": items, "page": page, "pageSize": size, "total": total})


def registration_json(result):
    return {"registrationId": str(result.user.id), "status": result.user.status,
            "requiredSteps": result.required_steps, "completedSteps": result.completed_steps,
            "registrationToken": result.registration_token, "expiresAt": result.expires_at}


class HealthView(BaseView):
    def get(self, request):
        return Response({"status": "UP"})


# ----------------------------------------------------------------------- inscription
class RegisterView(BaseView):
    def post(self, request):
        self.c.limiter.hit("register", client_ip(request), settings.THROTTLE_REGISTER_PER_HOUR, 3600)
        ser = s.RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        result = self.c.registration.start(ser.validated_data, make_context(request))
        return Response(registration_json(result), status=201)


class RegisterResumeView(BaseView):
    def post(self, request):
        self.throttle_public(request, "resume")
        ser = s.ResumeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        result = self.c.registration.resume(ser.validated_data["identifier"], ser.validated_data["password"], make_context(request))
        return Response(registration_json(result))


class RegisterStatusView(AuthenticatedView):
    tokens = ("registration",)

    def get(self, request):
        return Response(self.c.registration.status(request.account))


class RegisterCompleteView(AuthenticatedView):
    tokens = ("registration",)

    def post(self, request):
        done = self.c.registration.complete(request.account, public_base_url(request), make_context(request))
        body = {"status": done.status}
        if done.matricule:
            body["matricule"] = done.matricule
        if done.qr:
            body["qr"] = s.qr_json(done.qr)
        return Response(body)


class ConsentView(AuthenticatedView):
    """Consentement biométrique : pendant l'inscription (jeton d'inscription) ou connecté."""
    tokens = ("registration", "access")

    def post(self, request):
        ser = s.ConsentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if not ser.validated_data["accepted"]:
            raise DomainError("CONSENT_REQUIRED", 403, "Consentement explicite requis.")
        self.c.registration.record_consent(request.account, ser.validated_data["kind"], make_context(request))
        return Response({"status": "accepted", "kind": ser.validated_data["kind"],
                         "policyVersion": settings.BIOMETRIC_POLICY_VERSION})

    def delete(self, request):
        kind = request.query_params.get("kind") or (request.data or {}).get("kind")
        if kind not in ("FINGERPRINT", "FACE"):
            raise DomainError("VALIDATION_ERROR", 400, "Paramètre kind requis (FINGERPRINT ou FACE).")
        self.c.registration.withdraw(request.account, kind, make_context(request))
        return Response(status=204)


# ----------------------------------------------------------------------- connexion
class LoginView(BaseView):
    def post(self, request):
        ser = s.LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        pair = self.c.authentication.authenticate(
            AuthMethod.PASSWORD, AuthRequest(payload=dict(ser.validated_data), context=make_context(request)))
        return Response(s.token_json(pair))


class RefreshView(BaseView):
    def post(self, request):
        self.throttle_public(request, "refresh", limit=60)
        ser = s.RefreshSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        pair = self.c.tokens.refresh(ser.validated_data["refreshToken"], make_context(request))
        return Response(s.token_json(pair))


class LogoutView(AuthenticatedView):
    def post(self, request):
        ser = s.RefreshSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        self.c.tokens.revoke(ser.validated_data["refreshToken"])
        self.c.audit.log("LOGOUT", user=request.account, ctx=make_context(request))
        return Response(status=204)


# ----------------------------------------------------------------------- compte courant
class MeView(AuthenticatedView):
    def get(self, request):
        return Response(s.user_json(request.account))


class MyQRView(AuthenticatedView):
    def get(self, request):
        return Response(s.qr_json(self.c.qr.current_for(request.account, public_base_url(request))))


class MyQRImageView(AuthenticatedView):
    def get(self, request):
        return HttpResponse(self.c.qr.image_png(request.account, public_base_url(request)), content_type="image/png")


# ----------------------------------------------------------------------- scan du QR (public)
_ERROR_PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CampusConnect</title><body style="font:16px system-ui;max-width:30rem;margin:15vh auto;padding:0 1rem;text-align:center">
<h1>CampusConnect</h1><p><strong>{title}</strong></p><p>{message}</p></body></html>"""


class QRScanView(BaseView):
    def get(self, request, token):
        wants_json = "application/json" in request.META.get("HTTP_ACCEPT", "")
        try:
            self.c.limiter.hit("qr-scan", client_ip(request), settings.THROTTLE_QR_SCAN_PER_MINUTE, 60)
            target = self.c.qr.resolve(token, make_context(request))
        except DomainError as exc:
            if wants_json or "text/html" not in request.META.get("HTTP_ACCEPT", ""):
                raise
            page = _ERROR_PAGE.format(title=html.escape(exc.code), message=html.escape(exc.message))
            return HttpResponse(page, status=exc.http_status)
        url = cmm_url(request, target.user_id)
        if wants_json:
            return Response({"redirectUrl": url})
        return HttpResponseRedirect(url)  # 302


# ----------------------------------------------------------------------- administration
class RegistrationsView(AdminView):
    def get(self, request):
        status = request.query_params.get("status", UserStatus.PENDING_APPROVAL.value)
        return paginate(request, User.objects.filter(status=status).order_by("created_at"), s.user_json)


class UsersView(AdminView):
    def get(self, request):
        qs = User.objects.all().order_by("created_at")
        for field in ("role", "status"):
            if request.query_params.get(field):
                qs = qs.filter(**{field: request.query_params[field]})
        return paginate(request, qs, s.user_json)


class ApproveView(AdminView):
    def post(self, request, user_id):
        ser = s.ApproveSerializer(data=request.data or {})
        ser.is_valid(raise_exception=True)
        user = self.c.registration.approve(user_id, request.account, public_base_url(request),
                                           ser.validated_data.get("role"), make_context(request))
        return Response(s.user_json(user))


class RejectView(AdminView):
    def post(self, request, user_id):
        ser = s.ReasonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        self.c.registration.reject(user_id, request.account, ser.validated_data["reason"], make_context(request))
        return Response({"status": UserStatus.REJECTED.value})


class UserRoleView(AdminView):
    def patch(self, request, user_id):
        ser = s.RoleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = self.c.registration.change_role(user_id, request.account, ser.validated_data["role"], make_context(request))
        return Response(s.user_json(user))


class QRRevokeView(AdminView):
    def post(self, request, user_id):
        ser = s.ReasonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        self.c.qr.revoke(user_id, request.account, ser.validated_data["reason"], make_context(request))
        return Response(status=204)


class QRRegenerateView(AdminView):
    def post(self, request, user_id):
        ser = s.ReasonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        info = self.c.qr.regenerate(user_id, request.account, ser.validated_data["reason"],
                                    public_base_url(request), make_context(request))
        return Response(s.qr_json(info))


class AuditView(AdminView):
    def get(self, request):
        qs = AuthEvent.objects.all()
        p = request.query_params
        if p.get("userId"):
            qs = qs.filter(user_id=p["userId"])
        if p.get("method"):
            qs = qs.filter(method=p["method"])
        if p.get("eventType"):
            qs = qs.filter(event_type=p["eventType"])
        if p.get("from"):
            qs = qs.filter(created_at__gte=p["from"])
        if p.get("to"):
            qs = qs.filter(created_at__lte=p["to"])
        return paginate(request, qs, lambda e: {
            "id": e.id, "userId": str(e.user_id) if e.user_id else None, "eventType": e.event_type,
            "method": e.method, "success": e.success, "reason": e.reason, "ip": e.ip, "createdAt": e.created_at})
