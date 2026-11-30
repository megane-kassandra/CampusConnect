import logging

from django.http import Http404
from rest_framework import exceptions as drf
from rest_framework.response import Response

from authentication.domain.exceptions import DomainError

logger = logging.getLogger(__name__)


def _body(code, message, details=None):
    return {"code": code, "message": message, "details": details or {}}


def api_exception_handler(exc, context):
    """Format d'erreur unique : {code, message, details} (contrat §11.2)."""
    if isinstance(exc, DomainError):
        response = Response(_body(exc.code, exc.message, exc.details), status=exc.http_status)
        retry = exc.details.get("retryAfterSeconds") if exc.details else None
        if retry:
            response["Retry-After"] = str(retry)
        return response
    if isinstance(exc, drf.ValidationError):
        return Response(_body("VALIDATION_ERROR", "Données invalides.", {"fields": exc.detail}), status=400)
    if isinstance(exc, (drf.ParseError,)):
        return Response(_body("VALIDATION_ERROR", "Corps de requête illisible."), status=400)
    if isinstance(exc, (drf.NotAuthenticated, drf.AuthenticationFailed)):
        return Response(_body("UNAUTHORIZED", "Authentification requise."), status=401)
    if isinstance(exc, drf.PermissionDenied):
        return Response(_body("FORBIDDEN", "Droits insuffisants."), status=403)
    if isinstance(exc, (Http404, drf.NotFound)):
        return Response(_body("NOT_FOUND", "Ressource introuvable."), status=404)
    if isinstance(exc, drf.MethodNotAllowed):
        return Response(_body("METHOD_NOT_ALLOWED", "Méthode non autorisée."), status=405)
    if isinstance(exc, drf.UnsupportedMediaType):
        return Response(_body("UNSUPPORTED_MEDIA_TYPE", "Type de contenu non supporté."), status=415)
    if isinstance(exc, drf.APIException):
        return Response(_body("ERROR", str(exc.detail)), status=exc.status_code)
    logger.exception("UNHANDLED_ERROR path=%s", getattr(context.get("request"), "path", "-"))
    return Response(_body("INTERNAL_ERROR", "Erreur interne."), status=500)
