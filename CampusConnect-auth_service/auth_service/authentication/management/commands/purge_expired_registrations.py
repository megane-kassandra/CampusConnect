from django.core.management.base import BaseCommand

from authentication.container import get_container


class Command(BaseCommand):
    help = "Supprime les inscriptions non finalisées après 24 h (compte, passkeys, gabarits, consentements) et les challenges expirés."

    def handle(self, *args, **options):
        count = get_container().registration.purge_expired()
        self.stdout.write(self.style.SUCCESS(f"{count} inscription(s) expirée(s) purgée(s)."))
