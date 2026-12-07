"""Erreurs du domaine. Chaque erreur porte son code HTTP et un code applicatif stable (contrat §11.2)."""


class DomainError(Exception):
    code = "ERROR"
    http_status = 400
    message = "Erreur."

    def __init__(self, code=None, http_status=None, message=None, details=None):
        self.code = code or self.code
        self.http_status = http_status or self.http_status
        self.message = message or self.message
        self.details = details or {}
        super().__init__(self.code)

    @property
    def status(self):  # compatibilité avec le module WebAuthn
        return self.http_status


class AuthenticationError(DomainError):
    code, http_status, message = "INVALID_CREDENTIALS", 401, "Identifiants invalides."


class InvalidCredentials(AuthenticationError):
    pass


class Unauthorized(AuthenticationError):
    code, message = "UNAUTHORIZED", "Authentification requise."


class Forbidden(DomainError):
    code, http_status, message = "FORBIDDEN", 403, "Droits insuffisants."


class NotFound(DomainError):
    code, http_status, message = "NOT_FOUND", 404, "Ressource introuvable."


class ValidationFailed(DomainError):
    code, http_status, message = "VALIDATION_ERROR", 400, "Données invalides."


class AccountNotActive(DomainError):
    code, http_status, message = "ACCOUNT_NOT_ACTIVE", 403, "Compte non actif."


class AccountLocked(DomainError):
    code, http_status, message = "ACCOUNT_LOCKED", 423, "Trop d'échecs : compte verrouillé temporairement."


class TooManyRequests(DomainError):
    code, http_status, message = "TOO_MANY_REQUESTS", 429, "Trop de requêtes."


class UnsupportedMethodError(DomainError):
    code, http_status, message = "METHOD_DISABLED", 403, "Méthode désactivée par la configuration."


class ConsentRequired(DomainError):
    code, http_status, message = "CONSENT_REQUIRED", 403, "Consentement biométrique requis."


class LivenessFailed(DomainError):
    code, http_status, message = "LIVENESS_FAILED", 401, "Présence réelle non validée."


class FaceQualityInsufficient(DomainError):
    code, http_status, message = "FACE_QUALITY_INSUFFICIENT", 422, "Image inutilisable."


class BiometricNotEnrolled(DomainError):
    code, http_status, message = "BIOMETRIC_NOT_ENROLLED", 409, "Aucun gabarit enregistré."


class ChallengeExpired(DomainError):
    code, http_status, message = "CHALLENGE_EXPIRED", 410, "Challenge expiré ou déjà utilisé."


class WebAuthnVerificationFailed(DomainError):
    code, http_status, message = "WEBAUTHN_VERIFICATION_FAILED", 401, "Preuve WebAuthn invalide."


class EmailAlreadyExists(DomainError):
    code, http_status, message = "EMAIL_ALREADY_EXISTS", 409, "Cet email est déjà utilisé."


class RegistrationIncomplete(DomainError):
    code, http_status, message = "REGISTRATION_INCOMPLETE", 409, "Étapes obligatoires manquantes."


class RegistrationExpired(DomainError):
    code, http_status, message = "REGISTRATION_EXPIRED", 410, "Inscription expirée : recommencez."


class InvalidQRTokenError(DomainError):
    code, http_status, message = "QR_INVALID", 404, "QR code invalide."


class QRRevoked(DomainError):
    code, http_status, message = "QR_REVOKED", 410, "QR code révoqué."


class QRNotAvailable(DomainError):
    code, http_status, message = "QR_NOT_AVAILABLE", 404, "Aucun QR code actif."
