import hashlib
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from authentication.domain.exceptions import AccountLocked, TooManyRequests
from authentication.models import RateLimit


def _key(*parts):
    return hashlib.sha256("|".join(str(p).lower().strip() for p in parts).encode()).hexdigest()


class RateLimiter:
    """Limitation à fenêtre fixe, en base (partagée entre les workers)."""

    def hit(self, scope, ident, limit, window_seconds):
        now = timezone.now()
        with transaction.atomic():
            row, _ = RateLimit.objects.select_for_update().get_or_create(
                key=_key(scope, ident), defaults={"count": 0, "window_start": now})
            if (now - row.window_start).total_seconds() >= window_seconds:
                row.count, row.window_start = 0, now
            row.count += 1
            row.save(update_fields=["count", "window_start"])
            over = row.count > limit
            retry = max(1, int(window_seconds - (now - row.window_start).total_seconds()))
        if over:
            raise TooManyRequests(details={"retryAfterSeconds": retry})


class LoginThrottle:
    """5 échecs / 15 min par (identifiant, IP), puis verrouillage 15 min (AUTH-10)."""

    def _row_key(self, identifier, ip):
        return _key("login", identifier, ip)

    def check(self, identifier, ip):
        row = RateLimit.objects.filter(key=self._row_key(identifier, ip)).first()
        if row and row.locked_until and row.locked_until > timezone.now():
            raise AccountLocked(details={"retryAfterSeconds": int((row.locked_until - timezone.now()).total_seconds()) + 1})

    def register_failure(self, identifier, ip):
        now = timezone.now()
        with transaction.atomic():
            row, _ = RateLimit.objects.select_for_update().get_or_create(
                key=self._row_key(identifier, ip), defaults={"count": 0, "window_start": now})
            if (now - row.window_start).total_seconds() >= settings.THROTTLE_LOGIN_WINDOW_SECONDS:
                row.count, row.window_start = 0, now
            row.count += 1
            if row.count >= settings.THROTTLE_LOGIN_MAX_FAILURES:
                row.locked_until = now + timedelta(seconds=settings.THROTTLE_LOGIN_LOCK_SECONDS)
                row.count = 0
            row.save()

    def reset(self, identifier, ip):
        RateLimit.objects.filter(key=self._row_key(identifier, ip)).delete()
