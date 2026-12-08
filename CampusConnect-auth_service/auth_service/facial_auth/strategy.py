from authentication.domain.dto import AuthContext, AuthRequest, AuthResult, EnrollmentResult
from authentication.domain.enums import AuthMethod, UserStatus
from authentication.domain.exceptions import AccountNotActive, ConsentRequired, InvalidCredentials
from authentication.strategies.base import Authentication, Enrollable
from authentication.strategies.password import find_user_by_identifier
from django.conf import settings


class FaceAuthentication(Authentication, Enrollable):
    """Connexion 1:1 (identifiant, puis visage + vivacité). Ne crée ni session ni JWT (D5)."""

    method = AuthMethod.FACE

    def __init__(self, face_service):
        self.face = face_service

    # -- Enrollable
    def consent(self, user):
        self.face.grant_consent(user)

    def withdraw_consent(self, user):
        self.face.withdraw_consent(user)

    def begin_enrollment(self, user, context: AuthContext):
        if not self.face.has_consent(user):
            raise ConsentRequired()
        return self.face.issue_liveness_challenge(user=user)

    def enroll(self, user, payload, context: AuthContext):
        count = self.face.enroll(user, payload["challengeId"], payload["frames"])
        return EnrollmentResult(method=self.method, reference_id=f"{count}-templates")

    def revoke(self, user, reference_id=None):
        self.face.delete_templates(user)

    # -- Authentication
    def authenticate(self, request: AuthRequest) -> AuthResult:
        payload = request.payload
        identifier = payload.get("identifier")
        challenge = self.face.consume_challenge(payload.get("challengeId"), identifier=identifier)
        neutral, _ = self.face.analyze(payload.get("frames") or [], challenge.data["action"])
        user = find_user_by_identifier(identifier)
        if user is None:
            raise InvalidCredentials()
        if self.face.best_similarity(user, neutral.embedding) < settings.FACE_THRESHOLD:
            raise InvalidCredentials()
        if user.status != UserStatus.ACTIVE.value:
            raise AccountNotActive(details={"status": user.status})
        return AuthResult(user=user, method=self.method, amr=("face",))
