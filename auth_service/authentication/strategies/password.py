from django.contrib.auth.hashers import check_password, make_password

from authentication.domain.dto import AuthRequest, AuthResult
from authentication.domain.enums import AuthMethod, UserStatus
from authentication.domain.exceptions import AccountNotActive, InvalidCredentials
from authentication.models import User
from authentication.strategies.base import Authentication

_DUMMY_HASH = None


def _dummy_hash():
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = make_password("dummy-password-for-constant-time")
    return _DUMMY_HASH


def find_user_by_identifier(identifier):
    """Email ou matricule (D2, D10)."""
    identifier = (identifier or "").strip()
    if "@" in identifier:
        return User.objects.filter(email=identifier.lower()).first()
    return User.objects.filter(matricule=identifier.upper()).first()


class PasswordAuthentication(Authentication):
    method = AuthMethod.PASSWORD

    def authenticate(self, request: AuthRequest) -> AuthResult:
        user = find_user_by_identifier(request.payload.get("identifier"))
        password = request.payload.get("password") or ""
        # Temps de réponse équivalent si le compte n'existe pas (anti-énumération).
        valid = check_password(password, user.password if user else _dummy_hash())
        if user is None or not valid:
            raise InvalidCredentials()
        if user.status != UserStatus.ACTIVE.value:
            raise AccountNotActive(details={"status": user.status})
        return AuthResult(user=user, method=self.method, amr=("pwd",))
