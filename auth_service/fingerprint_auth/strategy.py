from authentication.domain.dto import AuthContext, AuthRequest, AuthResult, EnrollmentResult
from authentication.domain.enums import AuthMethod, UserStatus
from authentication.domain.exceptions import AccountNotActive
from authentication.strategies.base import Authentication, Enrollable

from .webauthn_service import WebAuthnService

REGISTER_BINDING = "register"
LOGIN_BINDING = "login"


class FingerprintAuthentication(Authentication, Enrollable):
    """Empreinte via WebAuthn : le serveur ne reçoit que la clé publique et une preuve signée."""

    method = AuthMethod.FINGERPRINT

    def __init__(self, service=None):
        self.service = service if service is not None else WebAuthnService()

    # -- Enrollable
    def consent(self, user):
        self.service.consent(user)

    def withdraw_consent(self, user):
        self.service.withdraw_consent(user)

    def begin_enrollment(self, user, context: AuthContext):
        return self.service.registration_options(user, REGISTER_BINDING, context.rp_id, context.origin)

    def enroll(self, user, payload, context: AuthContext):
        data = {"challengeId": payload["challengeId"], "response": payload["response"], "binding": REGISTER_BINDING}
        credential = self.service.enroll(user, data, context.rp_id, context.origin)
        return EnrollmentResult(method=self.method, reference_id=str(credential.pk))

    def revoke(self, user, reference_id=None):
        self.service.revoke(user, reference_id)

    # -- Authentication
    def authenticate(self, request: AuthRequest) -> AuthResult:
        ctx, payload = request.context, request.payload
        data = {"challengeId": payload["challengeId"], "response": payload["response"], "binding": LOGIN_BINDING}
        proof = self.service.authenticate(data, ctx.rp_id, ctx.origin)
        user = proof["user"]
        if user.status != UserStatus.ACTIVE.value:
            raise AccountNotActive(details={"status": user.status})
        return AuthResult(user=user, method=self.method, amr=("webauthn",))
