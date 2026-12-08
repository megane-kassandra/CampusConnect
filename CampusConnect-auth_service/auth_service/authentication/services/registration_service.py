from dataclasses import dataclass
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from authentication.domain.dto import RegistrationResult
from authentication.domain.enums import AuthMethod, RegistrationStep, Role, UserStatus
from authentication.domain.exceptions import (
    DomainError, EmailAlreadyExists, Forbidden, InvalidCredentials, NotFound, RegistrationExpired, RegistrationIncomplete)
from authentication.models import (
    AuthChallenge, BiometricConsent, FaceTemplate, FingerprintChallenge, FingerprintConsent, FingerprintCredential,
    MatriculeCounter, RegistrationProgress, User)
from authentication.strategies.password import _dummy_hash
from django.contrib.auth.hashers import check_password


@dataclass
class CompletionResult:
    status: str
    matricule: str | None = None
    qr: object | None = None


class RegistrationService:
    """Workflow d'inscription par étapes (D11) : REGISTERING -> ACTIVE | PENDING_APPROVAL."""

    def __init__(self, policy, factory, qr_service, token_service, audit):
        self.policy, self.factory, self.qr = policy, factory, qr_service
        self.tokens, self.audit = token_service, audit

    # ------------------------------------------------------------ helpers
    def _completed(self, progress):
        steps = []
        if progress.fingerprint_done_at:
            steps.append(RegistrationStep.FINGERPRINT.value)
        if progress.face_done_at:
            steps.append(RegistrationStep.FACE.value)
        return steps

    def _sync(self, progress):
        """Aligne les drapeaux d'étapes sur l'état réel des données (passkey / gabarit supprimé = étape à refaire)."""
        user, now = progress.user, timezone.now()
        fp = FingerprintCredential.objects.filter(user=user).exists()
        face = FaceTemplate.objects.filter(user=user, revoked_at__isnull=True).exists()
        progress.fingerprint_done_at = (progress.fingerprint_done_at or now) if fp else None
        progress.face_done_at = (progress.face_done_at or now) if face else None
        progress.save(update_fields=["fingerprint_done_at", "face_done_at"])
        return progress

    def _required(self):
        return sorted(s.value for s in self.policy.required_steps)

    def _result(self, user, progress):
        token, _ = self.tokens.issue_registration_token(user)
        return RegistrationResult(user=user, registration_token=token, required_steps=self._required(),
                                  completed_steps=self._completed(progress), expires_at=progress.expires_at)

    def _purge_user(self, user):
        """Supprime le compte et TOUTES ses données biométriques (cascade)."""
        user.delete()

    def _wipe_biometrics(self, user):
        FaceTemplate.objects.filter(user=user).delete()
        BiometricConsent.objects.filter(user=user).delete()
        FingerprintCredential.objects.filter(user=user).delete()
        FingerprintChallenge.objects.filter(user=user).delete()
        FingerprintConsent.objects.filter(user=user).delete()
        AuthChallenge.objects.filter(user=user).delete()

    # ------------------------------------------------------------ UC01
    def start(self, data, ctx=None):
        email = data["email"].strip().lower()
        existing = User.objects.filter(email=email).first()
        if existing is not None:
            progress = RegistrationProgress.objects.filter(user=existing).first()
            if existing.status == UserStatus.REGISTERING.value and progress and progress.expires_at <= timezone.now():
                self._purge_user(existing)
            else:
                raise EmailAlreadyExists(details={"canResume": existing.status == UserStatus.REGISTERING.value})
        try:
            with transaction.atomic():
                user = User(email=email, phone=data["phone"], first_name=data["first_name"].strip(),
                            last_name=data["last_name"].strip(), requested_role=data["requested_role"],
                            status=UserStatus.REGISTERING.value)
                user.set_password(data["password"])
                user.save()
                progress = RegistrationProgress.objects.create(
                    user=user, expires_at=timezone.now() + timedelta(hours=self.policy.expires_hours))
        except IntegrityError:
            raise EmailAlreadyExists() from None
        self.audit.log("USER_REGISTERED", user=user, ctx=ctx, reason=f"role={user.requested_role}")
        return self._result(user, progress)

    def resume(self, identifier, password, ctx=None):
        user = User.objects.filter(email=(identifier or "").strip().lower()).first()
        valid = check_password(password or "", user.password if user else _dummy_hash())
        if user is None or not valid or user.status != UserStatus.REGISTERING.value:
            raise InvalidCredentials()
        progress = RegistrationProgress.objects.get(user=user)
        if progress.expires_at <= timezone.now():
            self._purge_user(user)
            raise RegistrationExpired()
        self.audit.log("REGISTRATION_RESUMED", user=user, ctx=ctx)
        return self._result(user, progress)

    def status(self, user):
        progress = RegistrationProgress.objects.filter(user=user).first()
        if progress is None:
            raise NotFound()
        progress = self._sync(progress)
        return {"registrationId": str(user.id), "status": user.status, "requiredSteps": self._required(),
                "completedSteps": self._completed(progress), "expiresAt": progress.expires_at,
                "missingSteps": [s.value for s in self.policy.missing_steps(progress)]}

    # ------------------------------------------------------------ UC02..UC04
    def _check_enrollable(self, user):
        if user.status == UserStatus.REJECTED.value:
            raise Forbidden()
        progress = RegistrationProgress.objects.filter(user=user).first()
        if user.status == UserStatus.REGISTERING.value and progress and progress.expires_at <= timezone.now():
            raise RegistrationExpired()

    def _enrollable(self, step):
        return self.factory.create(AuthMethod(step.value))  # 403 METHOD_DISABLED si désactivée

    def record_consent(self, user, kind, ctx=None):
        self._check_enrollable(user)
        step = RegistrationStep(kind)
        self._enrollable(step).consent(user)
        self.audit.log("CONSENT_GRANTED", user=user, method=kind, ctx=ctx)

    def withdraw(self, user, kind, ctx=None):
        """Retrait du consentement : suppression effective des gabarits / passkeys (UC12)."""
        self._enrollable(RegistrationStep(kind)).withdraw_consent(user)
        progress = RegistrationProgress.objects.filter(user=user).first()
        if progress is not None:
            self._sync(progress)
        self.audit.log("CONSENT_WITHDRAWN", user=user, method=kind, ctx=ctx)

    def begin_step(self, user, step, ctx):
        self._check_enrollable(user)
        return self._enrollable(step).begin_enrollment(user, ctx)

    def enroll_step(self, user, step, payload, ctx):
        self._check_enrollable(user)
        strategy = self._enrollable(step)
        try:
            result = strategy.enroll(user, payload, ctx)
        except DomainError as exc:
            self.audit.log(f"{'PASSKEY' if step == RegistrationStep.FINGERPRINT else 'FACE'}_ENROLL_FAILED",
                           user=user, success=False, method=step.value, ctx=ctx, reason=exc.code)
            raise
        progress = RegistrationProgress.objects.filter(user=user).first()
        if progress is not None:
            field = "fingerprint_done_at" if step == RegistrationStep.FINGERPRINT else "face_done_at"
            if getattr(progress, field) is None:
                setattr(progress, field, timezone.now())
                progress.save(update_fields=[field])
        self.audit.log(f"{'PASSKEY' if step == RegistrationStep.FINGERPRINT else 'FACE'}_ENROLLED",
                       user=user, method=step.value, ctx=ctx)
        return result, (self._completed(progress) if progress else [])

    # ------------------------------------------------------------ UC05
    def _generate_matricule(self):
        year = timezone.now().year
        counter, _ = MatriculeCounter.objects.select_for_update().get_or_create(year=year)
        counter.last_value += 1
        counter.save(update_fields=["last_value"])
        return f"CC{year}{counter.last_value:05d}"

    def _activate(self, user, role, base_url, ctx):
        user.role = role.value
        user.status = UserStatus.ACTIVE.value
        user.activated_at = timezone.now()
        if role == Role.STUDENT and not user.matricule:
            user.matricule = self._generate_matricule()
        user.save()
        return self.qr.issue_for(user, base_url, ctx)

    def complete(self, user, base_url, ctx=None):
        progress = RegistrationProgress.objects.filter(user=user).first()
        if progress is None or user.status != UserStatus.REGISTERING.value:
            raise DomainError("REGISTRATION_ALREADY_COMPLETED", 409, "Inscription déjà finalisée.")
        if progress.expires_at <= timezone.now():
            self._purge_user(user)
            raise RegistrationExpired()
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            progress = self._sync(RegistrationProgress.objects.select_for_update().get(user=user))
            if user.status != UserStatus.REGISTERING.value:
                raise DomainError("REGISTRATION_ALREADY_COMPLETED", 409, "Inscription déjà finalisée.")
            missing = self.policy.missing_steps(progress)
            if missing:
                raise RegistrationIncomplete(details={"missingSteps": [s.value for s in missing]})
            progress.completed_at = timezone.now()
            progress.save(update_fields=["completed_at"])
            role = Role(user.requested_role)
            if self.policy.needs_approval(role):
                user.status = UserStatus.PENDING_APPROVAL.value
                user.save(update_fields=["status", "updated_at"])
                qr = None
            else:
                qr = self._activate(user, role, base_url, ctx)
        self.audit.log("REGISTRATION_COMPLETED", user=user, ctx=ctx, reason=f"status={user.status}")
        return CompletionResult(status=user.status, matricule=user.matricule, qr=qr)

    # ------------------------------------------------------------ UC13
    def approve(self, user_id, admin, base_url, role=None, ctx=None):
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=user_id).first()
            if user is None:
                raise NotFound()
            if user.status != UserStatus.PENDING_APPROVAL.value:
                raise DomainError("NOT_PENDING_APPROVAL", 409, "Ce compte n'attend pas d'approbation.")
            granted = Role(role or user.requested_role)
            self._activate(user, granted, base_url, ctx)
        self.audit.log("ROLE_APPROVED", user=user, ctx=ctx, reason=f"role={granted.value} by={admin.pk}")
        return user

    def reject(self, user_id, admin, reason, ctx=None):
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=user_id).first()
            if user is None:
                raise NotFound()
            if user.status != UserStatus.PENDING_APPROVAL.value:
                raise DomainError("NOT_PENDING_APPROVAL", 409, "Ce compte n'attend pas d'approbation.")
            user.status = UserStatus.REJECTED.value
            user.save(update_fields=["status", "updated_at"])
            self._wipe_biometrics(user)
        self.audit.log("REGISTRATION_REJECTED", user=user, ctx=ctx, reason=(reason or "")[:80])
        return user

    def change_role(self, user_id, admin, role, ctx=None):
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            raise NotFound()
        if user.status != UserStatus.ACTIVE.value:
            raise DomainError("ACCOUNT_NOT_ACTIVE", 403, "Compte non actif.", {"status": user.status})
        if user.pk == admin.pk and role != Role.ADMIN.value:
            raise Forbidden(message="Un administrateur ne peut pas retirer son propre rôle.")
        user.role = role
        user.save(update_fields=["role", "updated_at"])
        self.audit.log("ROLE_CHANGED", user=user, ctx=ctx, reason=f"role={role} by={admin.pk}")
        return user

    # ------------------------------------------------------------ purge périodique
    def purge_expired(self):
        now = timezone.now()
        expired = User.objects.filter(status=UserStatus.REGISTERING.value, registration__expires_at__lte=now)
        count = expired.count()
        for user in expired:
            user.delete()
        AuthChallenge.objects.filter(expires_at__lt=now).delete()
        FingerprintChallenge.objects.filter(expires_at__lt=now).delete()
        return count
