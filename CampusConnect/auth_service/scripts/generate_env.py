#!/usr/bin/env python3
"""Génère un fichier .env avec de vrais secrets aléatoires. Usage : python scripts/generate_env.py [--force]"""
import base64
import secrets
import sys
from pathlib import Path

target = Path(__file__).resolve().parent.parent / ".env"
if target.exists() and "--force" not in sys.argv:
    sys.exit(f"{target} existe déjà (utilisez --force pour l'écraser).")

content = f"""# Généré par scripts/generate_env.py : NE JAMAIS COMMITER
DJANGO_DEBUG=true
DJANGO_SECRET_KEY={secrets.token_urlsafe(50)}
JWT_SECRET={secrets.token_urlsafe(48)}
QR_SIGNING_KEY={secrets.token_urlsafe(48)}
BIOMETRIC_KEY={base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()}

DB_ENGINE=sqlite
PORT=8081

# Méthodes de connexion actives et étapes d'inscription obligatoires (conformité = FINGERPRINT,FACE ; démo P1 = vide)
AUTH_ENABLED_METHODS=PASSWORD,FINGERPRINT,FACE
REGISTRATION_REQUIRED_STEPS=FINGERPRINT,FACE

# Premier administrateur (python manage.py seed_admin)
ADMIN_EMAIL=admin@campusconnect.local
ADMIN_PASSWORD={secrets.token_urlsafe(12)}A1
"""
target.write_text(content, encoding="utf-8", newline="\n")
try:
    target.chmod(0o600)
except OSError:
    pass  # Windows : droits Unix sans effet
print(f"{target} créé. Mot de passe admin : voir ADMIN_PASSWORD dans ce fichier.")
