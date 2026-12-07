from abc import ABC, abstractmethod

from authentication.domain.dto import AuthContext, AuthRequest, AuthResult, EnrollmentResult  # noqa: F401
from authentication.domain.enums import AuthMethod  # noqa: F401  (ré-export historique)


class Authentication(ABC):
    """Stratégie d'authentification : ne crée pas de jeton, ne touche pas à HttpRequest.

    Elle retourne un AuthResult ou lève une DomainError.
    """

    method: AuthMethod

    @abstractmethod
    def authenticate(self, request: AuthRequest) -> AuthResult:
        raise NotImplementedError


class Enrollable(ABC):
    """Méthode biométrique enrôlable pendant l'inscription ou après."""

    @abstractmethod
    def consent(self, user) -> None: ...

    @abstractmethod
    def withdraw_consent(self, user) -> None: ...

    @abstractmethod
    def begin_enrollment(self, user, context: AuthContext) -> dict:
        """Options WebAuthn ou défi de vivacité."""

    @abstractmethod
    def enroll(self, user, payload: dict, context: AuthContext) -> EnrollmentResult: ...

    @abstractmethod
    def revoke(self, user, reference_id=None) -> None: ...
