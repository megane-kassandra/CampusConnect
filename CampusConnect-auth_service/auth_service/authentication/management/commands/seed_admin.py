import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from authentication.container import get_container
from authentication.domain.enums import Role, UserStatus
from authentication.models import User


class Command(BaseCommand):
    help = "Crée (ou met à jour) le premier ADMIN : ADMIN_EMAIL / ADMIN_PASSWORD (ou options). D13 : l'ADMIN initial vient d'un seed."

    def add_arguments(self, parser):
        parser.add_argument("--email", default=os.getenv("ADMIN_EMAIL"))
        parser.add_argument("--password", default=os.getenv("ADMIN_PASSWORD"))
        parser.add_argument("--phone", default="+237600000000")

    def handle(self, *args, email=None, password=None, phone=None, **options):
        if not email or not password:
            raise CommandError("Fournissez --email et --password (ou ADMIN_EMAIL / ADMIN_PASSWORD).")
        user = User.objects.filter(email=email.lower()).first()
        created = user is None
        if created:
            user = User(email=email.lower(), first_name="Admin", last_name="CampusConnect", phone=phone)
        user.requested_role = user.role = Role.ADMIN.value
        user.status = UserStatus.ACTIVE.value
        user.is_staff = user.is_superuser = True
        user.activated_at = user.activated_at or timezone.now()
        user.set_password(password)
        user.save()
        base = settings.QR_PUBLIC_BASE_URL or "http://localhost:8081"
        get_container().qr.issue_for(user, base)
        self.stdout.write(self.style.SUCCESS(f"ADMIN {'créé' if created else 'mis à jour'} : {user.email}"))
