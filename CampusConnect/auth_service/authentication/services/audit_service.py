import ipaddress
import logging

from authentication.models import AuthEvent

logger = logging.getLogger("audit")


def _valid_ip(value):
    try:
        return str(ipaddress.ip_address(value))
    except (ValueError, TypeError):
        return None


class AuditService:
    """Écrit auth_events. Jamais de mot de passe, jeton, embedding ni URL de QR (NFR-08)."""

    def log(self, event_type, user=None, method="", success=True, ctx=None, reason=""):
        AuthEvent.objects.create(
            user=user if getattr(user, "pk", None) else None,
            event_type=event_type, method=str(getattr(method, "value", method) or ""),
            success=success, reason=(reason or "")[:100],
            ip=_valid_ip(getattr(ctx, "ip", None)),
            user_agent=(getattr(ctx, "user_agent", "") or "")[:300],
            request_id=(getattr(ctx, "request_id", "") or "")[:64],
        )
        logger.info("%s success=%s method=%s reason=%s request_id=%s", event_type, success,
                    getattr(method, "value", method) or "-", reason or "-", getattr(ctx, "request_id", "-"))
