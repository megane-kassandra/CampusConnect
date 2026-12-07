"""Logique faciale indépendante de HTTP : défi de vivacité, qualité, enrôlement, comparaison 1:1."""
import hashlib
import secrets
from datetime import timedelta

import numpy as np
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from authentication.domain.exceptions import (
    BiometricNotEnrolled, ChallengeExpired, ConsentRequired, FaceQualityInsufficient, LivenessFailed, ValidationFailed)
from authentication.models import AuthChallenge, BiometricConsent, FaceTemplate

ACTIONS = ("TURN_LEFT", "TURN_RIGHT")   # tourner la tête vers la gauche / droite DE L'ÉCRAN (aperçu « miroir »)


def _ident_hash(identifier):
    return hashlib.sha256((identifier or "").strip().lower().encode()).hexdigest()


class FaceService:
    def __init__(self, engine_factory, crypto):
        self._engine_factory, self._crypto, self._engine = engine_factory, crypto, None

    @property
    def engine(self):
        if self._engine is None:
            self._engine = self._engine_factory()
        return self._engine

    # ------------------------------------------------------------ consentement
    def grant_consent(self, user):
        BiometricConsent.objects.update_or_create(
            user=user, kind=BiometricConsent.FACE,
            defaults={"policy_version": settings.BIOMETRIC_POLICY_VERSION, "granted": True, "revoked_at": None})

    def has_consent(self, user):
        return BiometricConsent.objects.filter(
            user=user, kind=BiometricConsent.FACE, granted=True, revoked_at__isnull=True,
            policy_version=settings.BIOMETRIC_POLICY_VERSION).exists()

    def withdraw_consent(self, user):
        """Retrait = suppression effective des gabarits ET du consentement."""
        with transaction.atomic():
            FaceTemplate.objects.filter(user=user).delete()
            BiometricConsent.objects.filter(user=user, kind=BiometricConsent.FACE).delete()
            AuthChallenge.objects.filter(user=user, purpose=AuthChallenge.FACE_LIVENESS).delete()

    def delete_templates(self, user):
        FaceTemplate.objects.filter(user=user).delete()

    # ------------------------------------------------------------ défi de vivacité (usage unique, 60 s)
    def issue_liveness_challenge(self, user=None, identifier=None):
        AuthChallenge.objects.filter(expires_at__lt=timezone.now()).delete()
        challenge = AuthChallenge.objects.create(
            purpose=AuthChallenge.FACE_LIVENESS, user=user,
            data={"action": secrets.choice(ACTIONS), "identifier": _ident_hash(identifier) if identifier else None},
            expires_at=timezone.now() + timedelta(seconds=settings.FACE_CHALLENGE_TTL_SECONDS))
        return {"challengeId": str(challenge.pk), "action": challenge.data["action"], "expiresAt": challenge.expires_at,
                "minFrames": settings.FACE_MIN_FRAMES, "maxFrames": settings.FACE_MAX_FRAMES}

    def consume_challenge(self, challenge_id, user=None, identifier=None):
        now = timezone.now()
        # UPDATE atomique : une seule requête peut consommer le défi.
        updated = AuthChallenge.objects.filter(
            pk=challenge_id, purpose=AuthChallenge.FACE_LIVENESS, user=user, consumed_at__isnull=True,
            expires_at__gt=now).update(consumed_at=now)
        if updated != 1:
            raise ChallengeExpired()
        challenge = AuthChallenge.objects.get(pk=challenge_id)
        if user is None and challenge.data.get("identifier") != _ident_hash(identifier):
            raise ChallengeExpired()
        return challenge

    # ------------------------------------------------------------ analyse
    def analyze(self, frames, action):
        """Retourne (neutral, observations) ou lève FaceQualityInsufficient / LivenessFailed."""
        if not (settings.FACE_MIN_FRAMES <= len(frames) <= settings.FACE_MAX_FRAMES):
            raise ValidationFailed(details={"frames": f"{settings.FACE_MIN_FRAMES} à {settings.FACE_MAX_FRAMES} images requises"})
        observations = []
        for index, data in enumerate(frames):
            faces = self.engine.observe(data)   # les images ne sont JAMAIS écrites sur disque
            if not faces:
                raise FaceQualityInsufficient(details={"reason": "no_face", "frame": index})
            if len(faces) > 1:
                raise FaceQualityInsufficient(details={"reason": "multiple_faces", "frame": index})
            if faces[0].size_px < settings.FACE_MIN_SIZE_PX:
                raise FaceQualityInsufficient(details={"reason": "face_too_small", "frame": index})
            observations.append(faces[0])

        neutral = min(observations, key=lambda o: abs(o.yaw))
        if neutral.det_score < settings.FACE_MIN_DET_SCORE:
            raise FaceQualityInsufficient(details={"reason": "low_detection_score"})
        if not 40 <= neutral.brightness <= 220:
            raise FaceQualityInsufficient(details={"reason": "bad_lighting"})
        if neutral.sharpness < 20:
            raise FaceQualityInsufficient(details={"reason": "blurry"})

        # Vivacité active : la tête doit partir de face puis tourner dans le sens demandé.
        if abs(neutral.yaw) > settings.FACE_LIVENESS_NEUTRAL_MAX:
            raise LivenessFailed(details={"reason": "no_frontal_frame"})
        sign = 1.0 if action == "TURN_LEFT" else -1.0
        amplitude = max(sign * (o.yaw - neutral.yaw) for o in observations)
        if amplitude < settings.FACE_LIVENESS_TURN:
            raise LivenessFailed(details={"reason": "no_head_turn"})
        # Même personne sur toutes les images.
        for o in observations:
            if self.engine.similarity(neutral.embedding, o.embedding) < settings.FACE_CONSISTENCY_THRESHOLD:
                raise LivenessFailed(details={"reason": "identity_changed"})
        return neutral, observations

    # ------------------------------------------------------------ enrôlement
    def enroll(self, user, challenge_id, frames):
        if not self.has_consent(user):
            raise ConsentRequired()
        challenge = self.consume_challenge(challenge_id, user=user)
        neutral, observations = self.analyze(frames, challenge.data["action"])
        best = sorted((o for o in observations if abs(o.yaw) <= settings.FACE_LIVENESS_NEUTRAL_MAX + 0.04),
                      key=lambda o: o.det_score, reverse=True)[:3] or [neutral]
        with transaction.atomic():
            FaceTemplate.objects.filter(user=user).delete()   # ré-enrôlement = remplacement
            for o in best:
                FaceTemplate.objects.create(
                    user=user, embedding_enc=self._crypto.encrypt(o.embedding.astype(np.float32).tobytes()),
                    model_name=self.engine.model_name, model_version=self.engine.model_version)
        return len(best)

    # ------------------------------------------------------------ vérification 1:1
    def best_similarity(self, user, embedding):
        templates = list(FaceTemplate.objects.filter(user=user, revoked_at__isnull=True))
        if not templates or not self.has_consent(user):
            raise BiometricNotEnrolled()
        scores = []
        for t in templates:
            stored = np.frombuffer(self._crypto.decrypt(t.embedding_enc), dtype=np.float32)
            scores.append(self.engine.similarity(embedding, stored))
        return max(scores)
