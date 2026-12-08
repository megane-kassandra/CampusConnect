"""API WebAuthn (empreinte). Authentification par jeton Bearer : pas de session ni de CSRF."""
from django.http import HttpResponse
from rest_framework.response import Response

from authentication.api import serializers as base_serializers
from authentication.api.common import AuthenticatedView, BaseView, make_context
from authentication.domain.dto import AuthRequest
from authentication.domain.enums import AuthMethod, RegistrationStep
from authentication.models import FingerprintCredential

from .serializers import VerificationSerializer


class RegisterOptionsView(AuthenticatedView):
    tokens = ('registration', 'access')

    def post(self, request):
        return Response(self.c.registration.begin_step(request.account, RegistrationStep.FINGERPRINT, make_context(request)))


class RegisterVerifyView(AuthenticatedView):
    tokens = ('registration', 'access')

    def post(self, request):
        ser = VerificationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        result, completed = self.c.registration.enroll_step(
            request.account, RegistrationStep.FINGERPRINT, dict(ser.validated_data), make_context(request))
        return Response({'status': 'enrolled', 'id': int(result.reference_id), 'completedSteps': completed})


class LoginOptionsView(BaseView):
    def post(self, request):
        self.throttle_public(request, 'webauthn-options')
        ctx = make_context(request)
        strategy = self.c.factory.create(AuthMethod.FINGERPRINT)  # 403 METHOD_DISABLED si désactivée
        return Response(strategy.service.login_options('login', ctx.rp_id, ctx.origin))


class LoginVerifyView(BaseView):
    def post(self, request):
        ser = VerificationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        pair = self.c.authentication.authenticate(
            AuthMethod.FINGERPRINT, AuthRequest(payload=dict(ser.validated_data), context=make_context(request)))
        return Response(base_serializers.token_json(pair))


class CredentialsView(AuthenticatedView):
    def get(self, request):
        items = FingerprintCredential.objects.filter(user=request.account).order_by('created_at')
        return Response({'credentials': [
            {'id': c.id, 'createdAt': c.created_at, 'lastUsedAt': c.last_used_at} for c in items]})


class CredentialRevokeView(AuthenticatedView):
    def delete(self, request, pk):
        self.c.factory.create(AuthMethod.FINGERPRINT).revoke(request.account, pk)
        self.c.audit.log('PASSKEY_REVOKED', user=request.account, method=AuthMethod.FINGERPRINT, ctx=make_context(request))
        return HttpResponse(status=204)
