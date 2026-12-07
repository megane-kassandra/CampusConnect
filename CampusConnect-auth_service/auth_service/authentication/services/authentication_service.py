from authentication.domain.dto import AuthRequest
from authentication.domain.enums import AuthMethod
from authentication.domain.exceptions import AccountLocked, AccountNotActive, DomainError

_PREFIX = {AuthMethod.PASSWORD: "LOGIN", AuthMethod.FACE: "FACE", AuthMethod.FINGERPRINT: "PASSKEY"}
# Codes qui comptent comme « échec d'authentification » pour la limitation (AUTH-10).
_FAILURES = {"INVALID_CREDENTIALS", "LIVENESS_FAILED", "WEBAUTHN_VERIFICATION_FAILED"}


class AuthenticationService:
    """Façade : limitation -> factory -> stratégie -> jetons -> audit. Seule à émettre des jetons."""

    def __init__(self, factory, token_service, audit_service, throttle):
        self.factory, self.tokens, self.audit, self.throttle = factory, token_service, audit_service, throttle

    def authenticate(self, method: AuthMethod, request: AuthRequest):
        ctx = request.context
        identifier = str(request.payload.get("identifier") or "-").strip().lower()[:254]
        prefix = _PREFIX[method]
        try:
            self.throttle.check(identifier, ctx.ip)
        except AccountLocked:
            self.audit.log("LOGIN_BLOCKED", method=method, success=False, ctx=ctx, reason="locked")
            raise
        strategy = self.factory.create(method)  # 403 METHOD_DISABLED
        try:
            result = strategy.authenticate(request)
        except AccountNotActive as exc:
            self.audit.log(f"{prefix}_REFUSED", method=method, success=False, ctx=ctx, reason=exc.details.get("status", ""))
            raise
        except DomainError as exc:
            if exc.code in _FAILURES:
                self.throttle.register_failure(identifier, ctx.ip)
            self.audit.log(f"{prefix}_FAILED", method=method, success=False, ctx=ctx, reason=exc.code)
            raise
        self.throttle.reset(identifier, ctx.ip)
        pair = self.tokens.issue_pair(result.user, result.amr)
        self.audit.log(f"{prefix}_SUCCESS", user=result.user, method=method, ctx=ctx)
        return pair
