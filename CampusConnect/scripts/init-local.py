"""Prépare le fichier local commun auth_service/.env sans écraser les secrets existants.

Idempotent : peut être relancé à tout moment (il ajoute seulement les variables manquantes).
Fonctionne à l'identique sous Linux, macOS et Windows.
"""
from pathlib import Path
import secrets
import subprocess
import sys

# Console Windows (cp1252/cp437) : ne jamais planter sur un accent.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(errors="replace")

project = Path(__file__).resolve().parents[1]
env_file = project / "auth_service" / ".env"
if not env_file.exists():
    subprocess.run([sys.executable, str(project / "auth_service/scripts/generate_env.py")], check=True)

keys = {
    "DB_PASSWORD": secrets.token_urlsafe(24),
    "STUDENT_DB_PASSWORD": secrets.token_urlsafe(24),
    "ENROLLMENT_DB_PASSWORD": secrets.token_urlsafe(24),
    "ENROLLMENT_INTERNAL_TOKEN": secrets.token_urlsafe(40),
    "CONFIG_CLIENT_PASSWORD": secrets.token_urlsafe(24),
    "CONFIG_ADMIN_PASSWORD": secrets.token_urlsafe(24),
    "ENCRYPT_KEY": secrets.token_urlsafe(32),
}


def defined(name, text):
    """Vrai si la variable existe avec une valeur non vide (`.env.example` laisse certaines clés vides)."""
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == name and value.split("#", 1)[0].strip():
            return True
    return False


text = env_file.read_text(encoding="utf-8")
missing = [f"{key}={value}\n" for key, value in keys.items() if not defined(key, text)]
if missing:
    with env_file.open("a", encoding="utf-8", newline="\n") as out:
        if text and not text.endswith("\n"):
            out.write("\n")
        out.write("\n# CampusConnect local (PostgreSQL et infrastructure)\n")
        out.writelines(missing)
try:
    env_file.chmod(0o600)
except OSError:
    pass  # Windows : droits Unix sans effet
print(f"Configuration locale prête : {env_file}")
print("Le compte de scolarité est défini par ADMIN_EMAIL et ADMIN_PASSWORD dans ce fichier.")
