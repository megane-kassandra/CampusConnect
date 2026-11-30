import hashlib
import io
import urllib.request
import zipfile

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from facial_auth.engines import DET_MODEL, MODEL_SHA256, REC_MODEL

URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_sc.zip"


class Command(BaseCommand):
    help = "Télécharge les modèles InsightFace buffalo_sc (≈15 Mo) dans FACE_MODELS_DIR et vérifie leur empreinte."

    def handle(self, *args, **options):
        target = settings.FACE_MODELS_DIR
        target.mkdir(parents=True, exist_ok=True)
        if all((target / n).exists() for n in (DET_MODEL, REC_MODEL)):
            self.stdout.write(self.style.SUCCESS(f"Modèles déjà présents dans {target}"))
            return
        self.stdout.write(f"Téléchargement de {URL} ...")
        with urllib.request.urlopen(URL, timeout=120) as response:  # noqa: S310
            data = response.read()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in (DET_MODEL, REC_MODEL):
                content = archive.read(name)
                if hashlib.sha256(content).hexdigest() != MODEL_SHA256[name]:
                    raise CommandError(f"Empreinte SHA-256 inattendue pour {name} : fichier refusé.")
                (target / name).write_bytes(content)
        self.stdout.write(self.style.SUCCESS(f"Modèles installés dans {target}"))
