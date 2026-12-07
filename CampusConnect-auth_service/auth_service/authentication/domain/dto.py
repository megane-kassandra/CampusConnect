from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AuthContext:
    ip: str = "-"
    user_agent: str = ""
    request_id: str = "-"
    rp_id: str = ""        # contexte WebAuthn déduit de la requête
    origin: str = ""


@dataclass(frozen=True)
class AuthRequest:
    payload: dict           # déjà validé par un serializer
    context: AuthContext


@dataclass(frozen=True)
class AuthResult:
    user: Any
    method: Any
    amr: tuple              # ex. ("pwd",), ("face",), ("webauthn",)


@dataclass(frozen=True)
class EnrollmentResult:
    method: Any
    reference_id: str


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "Bearer"


@dataclass(frozen=True)
class QRInfo:
    url: str
    image_data_uri: str
    status: str = "ACTIVE"
    created_at: Any = None
    qr_id: str = ""


@dataclass(frozen=True)
class RedirectTarget:
    user_id: str


@dataclass
class RegistrationResult:
    user: Any
    registration_token: str
    required_steps: list
    completed_steps: list
    expires_at: Any
    extra: dict = field(default_factory=dict)
