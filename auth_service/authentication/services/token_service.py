import hashlib
import secrets
import uuid
from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from authentication.domain.dto import TokenPair
from authentication.domain.exceptions import Unauthorized
from authentication.models import RefreshToken


def _hash(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


class TokenService:
    """JWT d'accès HS256 (15 min), jeton d'inscription distinct, refresh opaque avec rotation (D3)."""

    def __init__(self, audit=None):
        self.audit = audit

    # ------------------------------------------------------------ accès
    def issue_access(self, user, amr):
        now = timezone.now()
        ttl = timedelta(minutes=settings.JWT_ACCESS_TTL_MINUTES)
        claims = {
            "sub": str(user.id), "email": user.email, "role": user.role,
            "matricule": user.matricule, "amr": list(amr), "jti": str(uuid.uuid4()),
            "iat": int(now.timestamp()), "exp": int((now + ttl).timestamp()),
            "iss": settings.JWT_ISSUER,
        }
        return jwt.encode(claims, settings.JWT_SECRET, algorithm="HS256"), int(ttl.total_seconds())

    def decode_access(self, token):
        try:
            claims = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"], issuer=settings.JWT_ISSUER,
                                options={"require": ["exp", "iat", "sub"]})
        except jwt.PyJWTError:  # inclut le jeton d'inscription (audience) et les jetons expirés
            raise Unauthorized() from None
        if "scope" in claims:
            raise Unauthorized()
        return claims

    # ------------------------------------------------------------ inscription (scope dédié)
    def issue_registration_token(self, user):
        now = timezone.now()
        exp = now + timedelta(minutes=settings.JWT_REGISTRATION_TTL_MINUTES)
        claims = {
            "sub": str(user.id), "scope": "registration", "aud": settings.JWT_REGISTRATION_AUDIENCE,
            "jti": str(uuid.uuid4()), "iat": int(now.timestamp()), "exp": int(exp.timestamp()),
            "iss": settings.JWT_ISSUER,
        }
        return jwt.encode(claims, settings.JWT_SECRET, algorithm="HS256"), exp

    def decode_registration(self, token):
        try:
            claims = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"], issuer=settings.JWT_ISSUER,
                                audience=settings.JWT_REGISTRATION_AUDIENCE,
                                options={"require": ["exp", "iat", "sub", "aud"]})
        except jwt.PyJWTError:
            raise Unauthorized() from None
        if claims.get("scope") != "registration":
            raise Unauthorized()
        return claims

    # ------------------------------------------------------------ refresh
    def issue_pair(self, user, amr, family_id=None):
        access, expires_in = self.issue_access(user, amr)
        raw = secrets.token_urlsafe(48)
        RefreshToken.objects.create(
            user=user, token_hash=_hash(raw), family_id=family_id or uuid.uuid4(),
            amr=",".join(amr), expires_at=timezone.now() + timedelta(days=settings.JWT_REFRESH_TTL_DAYS))
        return TokenPair(access_token=access, refresh_token=raw, expires_in=expires_in)

    def refresh(self, raw, ctx=None):
        now = timezone.now()
        reused_family = None
        with transaction.atomic():
            row = RefreshToken.objects.select_for_update().select_related("user").filter(token_hash=_hash(raw or "")).first()
            if row is None:
                raise Unauthorized()
            if row.revoked_at is not None or row.replaced_by is not None:
                reused_family = row.family_id
            elif row.expires_at <= now or not row.user.is_active:
                raise Unauthorized()
            else:
                pair = self.issue_pair(row.user, tuple(row.amr.split(",")), family_id=row.family_id)
                new_row = RefreshToken.objects.get(token_hash=_hash(pair.refresh_token))
                row.revoked_at, row.replaced_by = now, new_row.id
                row.save(update_fields=["revoked_at", "replaced_by"])
                return pair
        # Rejeu d'un refresh token déjà consommé : toute la famille est révoquée.
        RefreshToken.objects.filter(family_id=reused_family, revoked_at__isnull=True).update(revoked_at=now)
        if self.audit:
            self.audit.log("TOKEN_REUSE_DETECTED", user=row.user, success=False, ctx=ctx, reason="refresh_reuse")
        raise Unauthorized()

    def revoke(self, raw):
        RefreshToken.objects.filter(token_hash=_hash(raw or ""), revoked_at__isnull=True).update(revoked_at=timezone.now())
