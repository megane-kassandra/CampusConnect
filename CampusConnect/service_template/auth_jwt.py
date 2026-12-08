"""Validation LOCALE des JWT émis par Auth Service (aucun appel réseau vers Auth, cahier UC17).

Contrat v1.1.0 : HS256, claims sub, email, role, matricule, amr, jti, iat, exp ; iss = campusconnect-auth.
Le secret JWT_SECRET est le MÊME que celui d'Auth Service (variable d'environnement, jamais dans Git).
Le jeton d'inscription (scope=registration, aud=...) est REFUSÉ ici.
"""
import os
from functools import wraps

import jwt
from flask import g, jsonify, request

ISSUER = "campusconnect-auth"


def _error(status, code, message):
    return jsonify({"code": code, "message": message, "details": {}}), status


def require_jwt(*roles):
    """@require_jwt()  -> tout utilisateur connecté ;  @require_jwt('ADMIN', 'LECTURER') -> rôles listés."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "").split()
            if len(header) != 2 or header[0].lower() != "bearer":
                return _error(401, "UNAUTHORIZED", "Jeton absent.")
            try:
                claims = jwt.decode(header[1], os.environ["JWT_SECRET"], algorithms=["HS256"], issuer=ISSUER,
                                    options={"require": ["exp", "iat", "sub"]})
            except jwt.PyJWTError:  # signature, expiration, jeton d'inscription (audience)…
                return _error(401, "UNAUTHORIZED", "Jeton invalide ou expiré.")
            if "scope" in claims:
                return _error(401, "UNAUTHORIZED", "Jeton non autorisé pour cette API.")
            if roles and claims.get("role") not in roles:
                return _error(403, "FORBIDDEN", "Droits insuffisants.")
            g.user = claims
            return view(*args, **kwargs)
        return wrapper
    return decorator
