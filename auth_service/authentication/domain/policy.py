from dataclasses import dataclass

from .enums import RegistrationStep


@dataclass(frozen=True)
class RegistrationPolicy:
    required_steps: frozenset      # sous-ensemble de {FINGERPRINT, FACE}
    expires_hours: int             # 24
    approval_roles: frozenset      # {LECTURER, ADMIN}
    max_fingerprints: int = 5

    def missing_steps(self, progress) -> list:
        done = {
            RegistrationStep.FINGERPRINT: progress.fingerprint_done_at,
            RegistrationStep.FACE: progress.face_done_at,
        }
        return sorted((s for s in self.required_steps if done[s] is None), key=lambda s: s.value)

    def needs_approval(self, role) -> bool:
        return role in self.approval_roles

    @classmethod
    def from_settings(cls, settings):
        from .enums import Role
        return cls(
            required_steps=frozenset(RegistrationStep(s) for s in settings.REGISTRATION_REQUIRED_STEPS),
            expires_hours=settings.REGISTRATION_EXPIRES_HOURS,
            approval_roles=frozenset(Role(r) for r in settings.ADMIN_APPROVAL_ROLES),
            max_fingerprints=settings.MAX_FINGERPRINTS,
        )
