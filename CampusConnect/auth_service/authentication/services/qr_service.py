import secrets

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from authentication.domain.dto import QRInfo, RedirectTarget
from authentication.domain.exceptions import (AccountNotActive, InvalidQRTokenError, NotFound, QRNotAvailable, QRRevoked)
from authentication.models import User, UserQRCode


class QRCodeService:
    """Le QR est un badge personnel permanent, PAS une méthode d'authentification (D14)."""

    def __init__(self, codec, renderer, audit):
        self.codec, self.renderer, self.audit = codec, renderer, audit

    def _info(self, row, base_url):
        url = f"{base_url.rstrip('/')}/api/auth/qr/{self.codec.encode(row.qr_id)}"
        return QRInfo(url=url, image_data_uri=self.renderer.render_data_uri(url), status=row.status,
                      created_at=row.created_at, qr_id=row.qr_id)

    def issue_for(self, user, base_url, ctx=None):
        with transaction.atomic():
            row = UserQRCode.objects.filter(user=user, status=UserQRCode.ACTIVE).first()
            if row is None:
                row = UserQRCode.objects.create(user=user, qr_id=secrets.token_hex(16))  # 128 bits
                self.audit.log("QR_GENERATED", user=user, ctx=ctx, reason=f"qr_id={row.qr_id[:8]}")
        return self._info(row, base_url)

    def current_for(self, user, base_url):
        row = UserQRCode.objects.filter(user=user, status=UserQRCode.ACTIVE).first()
        if row is None:
            raise QRNotAvailable()
        return self._info(row, base_url)

    def image_png(self, user, base_url):
        info = self.current_for(user, base_url)
        return self.renderer.render_png(info.url)

    def resolve(self, token, ctx=None):
        try:
            qr_id = self.codec.decode(token)
            row = UserQRCode.objects.select_related("user").filter(qr_id=qr_id).first()
            if row is None:
                raise InvalidQRTokenError()
        except InvalidQRTokenError:
            self.audit.log("QR_SCAN_FAILED", success=False, ctx=ctx, reason="invalid")
            raise
        if row.status != UserQRCode.ACTIVE:
            self.audit.log("QR_SCAN_FAILED", user=row.user, success=False, ctx=ctx, reason="revoked")
            raise QRRevoked()
        UserQRCode.objects.filter(pk=row.pk).update(scan_count=F("scan_count") + 1, last_scanned_at=timezone.now())
        self.audit.log("QR_SCANNED", user=row.user, ctx=ctx, reason=f"qr_id={row.qr_id[:8]}")
        return RedirectTarget(user_id=str(row.user_id))

    def revoke(self, user_id, admin, reason, ctx=None):
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            raise NotFound()
        with transaction.atomic():
            updated = UserQRCode.objects.filter(user=user, status=UserQRCode.ACTIVE).update(
                status=UserQRCode.REVOKED, revoked_at=timezone.now(), revoked_by=admin, revoke_reason=(reason or "")[:200])
        if not updated:
            raise QRNotAvailable()
        self.audit.log("QR_REVOKED", user=user, ctx=ctx, reason=(reason or "")[:100])

    def regenerate(self, user_id, admin, reason, base_url, ctx=None):
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            raise NotFound()
        if not user.is_active:
            raise AccountNotActive(details={"status": user.status})
        with transaction.atomic():
            UserQRCode.objects.filter(user=user, status=UserQRCode.ACTIVE).update(
                status=UserQRCode.REVOKED, revoked_at=timezone.now(), revoked_by=admin, revoke_reason=(reason or "")[:200])
            row = UserQRCode.objects.create(user=user, qr_id=secrets.token_hex(16))
        self.audit.log("QR_REGENERATED", user=user, ctx=ctx, reason=(reason or "")[:100])
        return self._info(row, base_url)
