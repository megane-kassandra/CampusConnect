import base64
import hashlib
import hmac

from authentication.domain.exceptions import InvalidQRTokenError


class QRTokenCodec:
    """Jeton opaque et signé : 'v1.QRID.SIGNATURE'. Aucune donnée personnelle dedans (D15)."""

    VERSION = "v1"

    def __init__(self, signing_key: bytes):
        if len(signing_key) < 32:
            raise ValueError("QR_SIGNING_KEY doit faire au moins 32 octets")
        self._key = signing_key

    def encode(self, qr_id: str) -> str:
        return f"{self.VERSION}.{qr_id}.{self._sign(qr_id)}"

    def decode(self, token: str) -> str:
        try:
            version, qr_id, signature = token.split(".")
        except ValueError:
            raise InvalidQRTokenError() from None
        if version != self.VERSION or not hmac.compare_digest(signature, self._sign(qr_id)):
            raise InvalidQRTokenError()
        return qr_id

    def _sign(self, qr_id: str) -> str:
        digest = hmac.new(self._key, f"{self.VERSION}.{qr_id}".encode(), hashlib.sha256).digest()[:16]
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
