import uuid

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models import Q

from .domain.enums import Role, UserStatus, choices


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("L'email est obligatoire")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("requested_role", Role.STUDENT.value)
        extra.setdefault("status", UserStatus.ACTIVE.value)
        extra.setdefault("role", extra["requested_role"])
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, requested_role=Role.ADMIN.value,
                     role=Role.ADMIN.value, status=UserStatus.ACTIVE.value)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """Compte central du service Auth (contrat §8.2)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    phone = models.CharField(max_length=20, blank=True)
    matricule = models.CharField(max_length=20, unique=True, null=True, blank=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    requested_role = models.CharField(max_length=10, choices=choices(Role), default=Role.STUDENT.value)
    role = models.CharField(max_length=10, choices=choices(Role), null=True, blank=True)
    status = models.CharField(max_length=20, choices=choices(UserStatus), default=UserStatus.REGISTERING.value, db_index=True)
    is_staff = models.BooleanField(default=False)
    activated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    @property
    def is_active(self):  # seul le statut ACTIVE autorise la connexion (D11)
        return self.status == UserStatus.ACTIVE.value

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self):
        return self.first_name

    def __str__(self):
        return self.email


class RegistrationProgress(models.Model):
    user = models.OneToOneField(User, primary_key=True, on_delete=models.CASCADE, related_name="registration")
    fingerprint_done_at = models.DateTimeField(null=True, blank=True)
    face_done_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class UserQRCode(models.Model):
    ACTIVE, REVOKED = "ACTIVE", "REVOKED"
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="qr_codes")
    qr_id = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=8, default=ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    revoke_reason = models.CharField(max_length=200, blank=True)
    scan_count = models.PositiveIntegerField(default=0)
    last_scanned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user"], condition=Q(status="ACTIVE"), name="one_active_qr_per_user")]


class RefreshToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="refresh_tokens")
    jti = models.UUIDField(unique=True, default=uuid.uuid4)
    token_hash = models.CharField(max_length=64, unique=True)
    family_id = models.UUIDField(db_index=True)
    replaced_by = models.UUIDField(null=True, blank=True)
    amr = models.CharField(max_length=40, default="pwd")
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class BiometricConsent(models.Model):
    """Consentement versionné pour le visage (l'empreinte a FingerprintConsent + handle WebAuthn)."""
    FACE = "FACE"
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="biometric_consents")
    kind = models.CharField(max_length=12, default=FACE)
    policy_version = models.CharField(max_length=20)
    granted = models.BooleanField(default=True)
    granted_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "kind"], name="one_consent_per_kind")]


class FaceTemplate(models.Model):
    """Embedding facial chiffré (Fernet). Aucune image n'est jamais stockée (AUTH-08)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="face_templates")
    embedding_enc = models.BinaryField()
    model_name = models.CharField(max_length=50)
    model_version = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)


class AuthChallenge(models.Model):
    """Challenge de vivacité faciale (D6) : expiration + usage unique."""
    FACE_LIVENESS = "FACE_LIVENESS"
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purpose = models.CharField(max_length=20)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    data = models.JSONField(default=dict)
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)


class AuthEvent(models.Model):
    """Journal d'audit (AUTH-10). Jamais de mot de passe, jeton, embedding ni URL de QR."""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    event_type = models.CharField(max_length=40, db_index=True)
    method = models.CharField(max_length=20, blank=True)
    success = models.BooleanField(default=True)
    reason = models.CharField(max_length=100, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"])]
        ordering = ["-created_at", "-id"]


class MatriculeCounter(models.Model):
    year = models.IntegerField(primary_key=True)
    last_value = models.IntegerField(default=0)


class RateLimit(models.Model):
    """Compteur à fenêtre fixe + verrouillage, partagé entre workers (NFR-03)."""
    key = models.CharField(max_length=64, primary_key=True)
    count = models.IntegerField(default=0)
    window_start = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)


# ----- WebAuthn : aucune empreinte ni clé privée n'est stockée, seulement la clé publique.
class FingerprintConsent(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fingerprint_consent")
    handle = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    policy_version = models.CharField(max_length=32)
    accepted_at = models.DateTimeField(auto_now=True)


class FingerprintCredential(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fingerprint_credentials")
    credential_id = models.CharField(max_length=1400, unique=True)
    public_key = models.BinaryField()
    sign_count = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Passkey {self.pk}"


class FingerprintChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purpose = models.CharField(max_length=12)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE)
    binding = models.CharField(max_length=64)
    user_handle = models.UUIDField(null=True, blank=True)
    challenge = models.BinaryField(max_length=32)
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
