"""Racine de composition : SEUL fichier qui assemble services, factory et adaptateurs.

Ajouter une méthode de connexion = (a) une valeur dans AuthMethod, (b) une classe de stratégie,
(c) une ligne ci-dessous, (d) ses tests.
"""
from dataclasses import dataclass
from functools import lru_cache

from django.conf import settings

from authentication.adapters.crypto import BiometricCrypto
from authentication.adapters.qr_image import QRImageRenderer
from authentication.domain.enums import AuthMethod
from authentication.domain.policy import RegistrationPolicy
from authentication.factories.authentication_factory import AuthenticationFactory
from authentication.services.audit_service import AuditService
from authentication.services.authentication_service import AuthenticationService
from authentication.services.qr_service import QRCodeService
from authentication.services.qr_token import QRTokenCodec
from authentication.services.registration_service import RegistrationService
from authentication.services.throttle import LoginThrottle, RateLimiter
from authentication.services.token_service import TokenService
from authentication.strategies.password import PasswordAuthentication


@dataclass
class Container:
    policy: RegistrationPolicy
    factory: AuthenticationFactory
    audit: AuditService
    tokens: TokenService
    throttle: LoginThrottle
    limiter: RateLimiter
    qr: QRCodeService
    registration: RegistrationService
    authentication: AuthenticationService


def build_face_engine():
    from facial_auth.engines import build_engine
    return build_engine()


def build_container() -> Container:
    # Imports locaux : seule la racine de composition connaît les apps de stratégies.
    from facial_auth.face_service import FaceService
    from facial_auth.strategy import FaceAuthentication
    from fingerprint_auth.strategy import FingerprintAuthentication
    from fingerprint_auth.webauthn_service import WebAuthnService

    audit = AuditService()
    crypto = BiometricCrypto(settings.BIOMETRIC_KEY)
    webauthn_service = WebAuthnService()
    face_service = FaceService(engine_factory=build_face_engine, crypto=crypto)

    available = {
        AuthMethod.PASSWORD: lambda: PasswordAuthentication(),
        AuthMethod.FINGERPRINT: lambda: FingerprintAuthentication(webauthn_service),
        AuthMethod.FACE: lambda: FaceAuthentication(face_service),
    }
    enabled = {AuthMethod(m) for m in settings.AUTH_ENABLED_METHODS}
    factory = AuthenticationFactory({m: p for m, p in available.items() if m in enabled})

    tokens = TokenService(audit)
    throttle = LoginThrottle()
    qr = QRCodeService(QRTokenCodec(settings.QR_SIGNING_KEY), QRImageRenderer(), audit)
    policy = RegistrationPolicy.from_settings(settings)
    return Container(
        policy=policy, factory=factory, audit=audit, tokens=tokens, throttle=throttle, limiter=RateLimiter(), qr=qr,
        registration=RegistrationService(policy, factory, qr, tokens, audit),
        authentication=AuthenticationService(factory, tokens, audit, throttle),
    )


@lru_cache(maxsize=1)
def get_container() -> Container:
    return build_container()


def reset_container():
    get_container.cache_clear()
