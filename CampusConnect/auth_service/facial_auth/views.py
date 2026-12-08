"""API visage : défi de vivacité + images (multipart). Les images ne sont jamais écrites sur disque."""
from django.conf import settings
from django.http import HttpResponse
from rest_framework.response import Response

from authentication.api import serializers as base_serializers
from authentication.api.common import AuthenticatedView, BaseView, make_context
from authentication.domain.dto import AuthRequest
from authentication.domain.enums import AuthMethod, RegistrationStep
from authentication.domain.exceptions import ValidationFailed

ALLOWED_TYPES = ('image/jpeg', 'image/png', 'image/webp')


def read_frames(request):
    files = request.FILES.getlist('frames')
    if not (settings.FACE_MIN_FRAMES <= len(files) <= settings.FACE_MAX_FRAMES):
        raise ValidationFailed(details={'frames': f'{settings.FACE_MIN_FRAMES} à {settings.FACE_MAX_FRAMES} images requises'})
    frames = []
    for f in files:
        if f.content_type not in ALLOWED_TYPES:
            raise ValidationFailed(details={'frames': 'Format accepté : JPEG, PNG ou WebP.'})
        if f.size > settings.FACE_MAX_FRAME_BYTES:
            raise ValidationFailed(details={'frames': 'Image trop volumineuse (2 Mo maximum).'})
        frames.append(f.read())
    return frames


def challenge_id(request):
    value = request.data.get('challengeId')
    if not value:
        raise ValidationFailed(details={'challengeId': 'Requis.'})
    return str(value)


class RegisterChallengeView(AuthenticatedView):
    tokens = ('registration', 'access')

    def post(self, request):
        return Response(self.c.registration.begin_step(request.account, RegistrationStep.FACE, make_context(request)))


class RegisterFaceView(AuthenticatedView):
    tokens = ('registration', 'access')

    def post(self, request):
        payload = {'challengeId': challenge_id(request), 'frames': read_frames(request)}
        _, completed = self.c.registration.enroll_step(request.account, RegistrationStep.FACE, payload, make_context(request))
        return Response({'status': 'enrolled', 'completedSteps': completed})


class LoginChallengeView(BaseView):
    """Un défi est renvoyé même pour un identifiant inconnu (pas d'énumération de comptes)."""

    def post(self, request):
        self.throttle_public(request, 'face-challenge')
        identifier = str(request.data.get('identifier') or '').strip()
        if not identifier:
            raise ValidationFailed(details={'identifier': 'Requis.'})
        strategy = self.c.factory.create(AuthMethod.FACE)  # 403 METHOD_DISABLED si désactivée
        return Response(strategy.face.issue_liveness_challenge(identifier=identifier))


class LoginVerifyView(BaseView):
    def post(self, request):
        identifier = str(request.data.get('identifier') or '').strip()
        if not identifier:
            raise ValidationFailed(details={'identifier': 'Requis.'})
        payload = {'identifier': identifier, 'challengeId': challenge_id(request), 'frames': read_frames(request)}
        pair = self.c.authentication.authenticate(
            AuthMethod.FACE, AuthRequest(payload=payload, context=make_context(request)))
        return Response(base_serializers.token_json(pair))


class DeleteFaceView(AuthenticatedView):
    def delete(self, request):
        self.c.factory.create(AuthMethod.FACE).revoke(request.account)
        self.c.audit.log('FACE_REVOKED', user=request.account, method=AuthMethod.FACE, ctx=make_context(request))
        return HttpResponse(status=204)
