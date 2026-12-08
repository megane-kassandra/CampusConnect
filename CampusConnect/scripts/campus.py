#!/usr/bin/env python3
"""Commande unique pour lancer, surveiller et tester CampusConnect (Linux, macOS, Windows).

    python scripts/campus.py doctor                  vérifie Docker, Compose et les ports
    python scripts/campus.py up [--phone]            initialise, construit et démarre la pile
    python scripts/campus.py status [--wait 240]     contrôle santé, Eureka et routes de la Gateway
    python scripts/campus.py phone                   affiche l'URL HTTPS Cloudflare du téléphone (+ QR code)
    python scripts/campus.py mode demo|full          bascule mot de passe seul / parcours biométrique
    python scripts/campus.py logs [service ...]      suit les journaux
    python scripts/campus.py ps | down | recette

Python 3.9+ suffit (bibliothèque standard uniquement). Docker avec Compose v2 est requis.
Équivalent manuel de `up` : python scripts/init-local.py puis
docker compose --env-file auth_service/.env up -d --build
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "auth_service" / ".env"
ENV_ARG = "auth_service/.env"
PROFILES = ("phone", "phone-named")
PORTS = {8080: "Gateway", 8081: "Auth", 8082: "Student", 8083: "Inscription",
         8761: "Eureka", 8888: "Config Server", 5433: "PostgreSQL Student", 5434: "PostgreSQL Inscription"}
TUNNEL_URL = re.compile(r"https://([a-z0-9-]+)\.trycloudflare\.com")
MODES = {
    "demo": {"AUTH_ENABLED_METHODS": "PASSWORD", "REGISTRATION_REQUIRED_STEPS": "", "INCLUDE_FACE_MODELS": "false"},
    "full": {"AUTH_ENABLED_METHODS": "PASSWORD,FINGERPRINT,FACE", "REGISTRATION_REQUIRED_STEPS": "FINGERPRINT,FACE",
             "INCLUDE_FACE_MODELS": "true"},
}

for _stream in (sys.stdout, sys.stderr):  # console Windows : ne jamais planter sur un accent
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # ignore les proxys d'entreprise


# ------------------------------------------------------------------ utilitaires
def say(message: str = "") -> None:
    print(message, flush=True)


def fail(message: str, code: int = 1) -> "NoReturn":  # noqa: F821
    print(f"ERREUR : {message}", file=sys.stderr, flush=True)
    raise SystemExit(code)


def docker_available() -> None:
    if shutil.which("docker") is None:
        fail("Docker est introuvable. Installez Docker Desktop (Windows, moteur Linux/WSL 2) ou Docker Engine + plugin Compose (Linux).")
    result = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True)
    if result.returncode != 0:
        fail("Le plugin « docker compose » (v2) est introuvable. Mettez Docker à jour.")


def compose_cmd(*args: str, profiles: tuple[str, ...] = PROFILES) -> list[str]:
    cmd = ["docker", "compose", "--env-file", ENV_ARG]
    for profile in profiles:
        cmd += ["--profile", profile]
    return cmd + list(args)


def run_compose(*args: str, profiles: tuple[str, ...] = PROFILES, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(compose_cmd(*args, profiles=profiles), cwd=ROOT, text=True, encoding="utf-8",
                          errors="replace", capture_output=capture)


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                values[key.strip()] = value.split(" #", 1)[0].strip().strip("\"'")
    return values


def http_get(url: str, timeout: float = 5, accept: str | None = None) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"Accept": accept} if accept else {})
    try:
        with _opener.open(request, timeout=timeout) as response:
            return response.status, response.read(200_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (urllib.error.URLError, OSError, ValueError):
        return 0, ""


def init_env() -> None:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "init-local.py")], cwd=ROOT)
    if result.returncode != 0:
        fail("L'initialisation de auth_service/.env a échoué.")


# ------------------------------------------------------------------ doctor
def cmd_doctor(_: argparse.Namespace) -> int:
    ok = True
    say(f"Python {sys.version.split()[0]} : OK")
    if shutil.which("docker") is None:
        say("Docker : INTROUVABLE"); return 1
    compose = subprocess.run(["docker", "compose", "version", "--short"], capture_output=True, text=True)
    say(f"Docker Compose : {'v' + compose.stdout.strip() if compose.returncode == 0 else 'ABSENT (v2 requis)'}")
    ok &= compose.returncode == 0
    try:
        daemon = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True, timeout=30)
        running = daemon.returncode == 0
    except subprocess.TimeoutExpired:
        running = False
    say("Moteur Docker : " + ("démarré" if running else "ARRÊTÉ (lancez Docker Desktop / le service docker)"))
    ok &= running
    busy = []
    for port, name in PORTS.items():
        with socket.socket() as probe:
            probe.settimeout(0.3)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                busy.append(f"{port} ({name})")
    say("Ports : " + ("tous libres" if not busy else "déjà utilisés → " + ", ".join(busy) +
                      " (normal si CampusConnect tourne déjà)"))
    say("Fichier auth_service/.env : " + ("présent" if ENV_FILE.exists() else "absent (créé par « up » ou scripts/init-local.py)"))
    return 0 if ok else 1


# ------------------------------------------------------------------ mode
def cmd_mode(args: argparse.Namespace) -> int:
    if not ENV_FILE.exists():
        init_env()
    current = read_env()
    if args.name is None:
        say("Réglages actuels : " + ", ".join(f"{key}={current.get(key, '')!r}" for key in MODES["demo"]))
        return 0
    wanted = MODES[args.name]
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    done: set[str] = set()
    for index, line in enumerate(lines):
        key = line.partition("=")[0].strip()
        if key in wanted and "=" in line and not line.lstrip().startswith("#"):
            lines[index] = f"{key}={wanted[key]}"
            done.add(key)
    lines += [f"{key}={value}" for key, value in wanted.items() if key not in done]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    say(f"Mode « {args.name} » enregistré dans auth_service/.env :")
    for key, value in wanted.items():
        say(f"  {key}={value}")
    say("Appliquez-le avec : python scripts/campus.py up")
    return 0


# ------------------------------------------------------------------ status
def eureka_apps() -> dict[str, list[str]]:
    status, body = http_get("http://localhost:8761/eureka/apps", accept="application/json")
    if status != 200:
        return {}
    try:
        apps = json.loads(body).get("applications", {}).get("application", [])
    except ValueError:
        return {}
    if isinstance(apps, dict):
        apps = [apps]
    result = {}
    for app in apps:
        instances = app.get("instance", [])
        instances = [instances] if isinstance(instances, dict) else instances
        result[app.get("name", "?")] = [i.get("status", "?") for i in instances]
    return result


def collect_status() -> list[tuple[str, bool, str]]:
    rows: list[tuple[str, bool, str]] = []
    for name, url in (("Config Server", "http://localhost:8888/actuator/health"),
                      ("Eureka", "http://localhost:8761/"),
                      ("Auth", "http://localhost:8081/health"),
                      ("Student", "http://localhost:8082/actuator/health/readiness"),
                      ("Inscription", "http://localhost:8083/actuator/health/readiness"),
                      ("Gateway", "http://localhost:8080/actuator/health")):
        code, _ = http_get(url)
        rows.append((name, code == 200, f"HTTP {code}" if code else "injoignable"))
    apps = eureka_apps()
    for app in ("AUTH-SERVICE", "STUDENT-SERVICE", "ENROLLMENT-SERVICE"):
        up = "UP" in apps.get(app, [])
        rows.append((f"Eureka : {app}", up, "enregistré" if up else "absent"))
    for label, path, accepted in (("Gateway → portail Auth", "/app/", {200}),
                                  ("Gateway → Student", "/api/students/v1/me", {401}),
                                  ("Gateway → Inscription", "/api/enrollments/v1/campaigns", {200})):
        code, _ = http_get("http://localhost:8080" + path)
        rows.append((label, code in accepted, f"HTTP {code}" if code else "injoignable"))
    return rows


def cmd_status(args: argparse.Namespace) -> int:
    deadline = time.monotonic() + max(args.wait, 0)
    last = None
    while True:
        rows = collect_status()
        healthy = all(ok for _, ok, _ in rows)
        snapshot = [(n, ok) for n, ok, _ in rows]
        if healthy or time.monotonic() >= deadline or args.wait == 0:
            for name, ok, detail in rows:
                say(f"  [{'OK' if ok else '..'}] {name:28} {detail}")
            say("Pile prête : http://localhost:8080/app/" if healthy else
                "Pile pas encore prête. Relancez « status --wait 120 » ou consultez : python scripts/campus.py logs")
            return 0 if healthy else 1
        if snapshot != last:
            say(f"  en attente… {sum(ok for _, ok in snapshot)}/{len(snapshot)} contrôles OK")
            last = snapshot
        time.sleep(4)


# ------------------------------------------------------------------ téléphone (Cloudflare)
def tunnel_url_from_logs() -> str | None:
    result = run_compose("logs", "--no-color", "--tail", "200", "tunnel", capture=True)
    urls = [m.group(0) for m in TUNNEL_URL.finditer(result.stdout or "") if m.group(1) != "api"]
    return urls[-1] if urls else None


def print_qr(url: str, light: bool) -> None:
    try:
        import qrcode  # type: ignore[import-not-found]
    except ImportError:
        say("  (pip install qrcode : affiche ici un QR code à scanner avec le téléphone)")
        return
    try:
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        qr.print_ascii(invert=not light)
    except Exception:  # noqa: BLE001 - l'affichage du QR est un confort, jamais bloquant
        say("  (QR code non affichable dans ce terminal : saisissez l'adresse sur le téléphone)")


def check_public_url(url: str, patience: int) -> bool:
    """Atteint l'URL publique, puis vérifie que Django reconstruit la même origine (HTTPS) derrière Gateway + tunnel."""
    deadline = time.monotonic() + patience
    while True:
        code, body = http_get(url + "/app/", timeout=8)
        if code == 200:
            match = re.search(r'"serverOrigin":\s*"([^"]+)"', body)
            if match is None:
                say("  [..] URL joignable, mais la page reçue n'est pas le portail (tunnel protégé par un code e-mail ?).")
                say("       Ouvrez-la dans un navigateur : la vérification d'origine n'est pas possible depuis ce script.")
                return False
            if match.group(1) == url:
                say(f"  [OK] Joignable depuis Internet et origine HTTPS correcte ({url}).")
                return True
            say(f"  [ATTENTION] Django reconstruit « {match.group(1)} » au lieu de « {url} » : clés d'accès et QR échoueront.")
            say("    Vérifiez TRUST_PROXY_HEADERS=true (auth_service/.env) et trusted-proxies dans config-repo/api-gateway.yml,")
            say("    puis : python scripts/campus.py up   (la Gateway relit sa configuration au démarrage).")
            return False
        if time.monotonic() >= deadline:
            break
        time.sleep(4)
    say("  [..] Pas encore joignable depuis cet ordinateur (le DNS d'une nouvelle URL met parfois 1 à 2 minutes).")
    say("       Essayez quand même sur le téléphone, ou relancez : python scripts/campus.py phone")
    return False


def cmd_phone(args: argparse.Namespace) -> int:
    url = args.url.rstrip("/") if args.url else None
    if url is None:
        docker_available()
        if not run_compose("ps", "-q", "tunnel", capture=True).stdout.strip():
            fail("Le tunnel Cloudflare ne tourne pas. Lancez d'abord : python scripts/campus.py up --phone")
        say("Recherche de l'URL du tunnel Cloudflare…")
        deadline = time.monotonic() + args.timeout
        while url is None and time.monotonic() < deadline:
            url = tunnel_url_from_logs()
            if url is None:
                time.sleep(2)
        if url is None:
            tail = run_compose("logs", "--no-color", "--tail", "15", "tunnel", capture=True).stdout
            say(tail.rstrip())
            fail("Aucune URL trycloudflare.com trouvée. Réseau sans accès à Cloudflare ? Essayez CLOUDFLARED_EXTRA_ARGS=\"--protocol http2\" "
                 "dans auth_service/.env, puis « up --phone » (voir README, Dépannage).")
    say("")
    say("  Ouvrez sur le téléphone :")
    say(f"      {url}/app/")
    say("")
    if not args.no_qr:
        print_qr(url + "/app/", args.light)
    if not args.no_check:
        say("Vérification de bout en bout (tunnel → Gateway → Auth)…")
        check_public_url(url, patience=args.patience)
    say("")
    say("Rappel : toute personne ayant cette URL accède au portail tant que le tunnel tourne. Arrêt : python scripts/campus.py down")
    return 0


# ------------------------------------------------------------------ up / down / logs / ps / recette
def cmd_up(args: argparse.Namespace) -> int:
    docker_available()
    init_env()
    profiles: tuple[str, ...] = ()
    if args.phone:
        profiles = ("phone",)
    elif args.named_tunnel:
        if not read_env().get("CLOUDFLARE_TUNNEL_TOKEN"):
            fail("CLOUDFLARE_TUNNEL_TOKEN est absent de auth_service/.env (voir README, Tunnel nommé).")
        profiles = ("phone-named",)
    cmd = ["up", "-d"] + ([] if args.no_build else ["--build"])
    say("Démarrage de la pile (la première construction prend plusieurs minutes)…")
    if run_compose(*cmd, profiles=profiles).returncode != 0:
        fail("« docker compose up » a échoué. Consultez : python scripts/campus.py logs")
    if not args.no_wait:
        say("Attente de l'enregistrement des services dans Eureka…")
        cmd_status(argparse.Namespace(wait=300))
    if args.phone:
        cmd_phone(argparse.Namespace(url=None, timeout=90, patience=90, no_qr=False, light=False, no_check=False))
    else:
        say("Portail : http://localhost:8080/app/   (compte de scolarité : ADMIN_EMAIL / ADMIN_PASSWORD de auth_service/.env)")
    return 0


def cmd_down(args: argparse.Namespace) -> int:
    docker_available()
    if args.volumes and not args.yes:
        if input("Supprimer aussi les volumes PostgreSQL (comptes et dossiers perdus) ? Tapez « oui » : ").strip().lower() != "oui":
            say("Annulé.")
            return 1
    return run_compose("down", *(["--volumes"] if args.volumes else [])).returncode


def cmd_logs(args: argparse.Namespace) -> int:
    docker_available()
    try:
        return run_compose("logs", "-f", "--tail", "100", *args.services).returncode
    except KeyboardInterrupt:
        return 0


def cmd_ps(_: argparse.Namespace) -> int:
    docker_available()
    return run_compose("ps").returncode


def cmd_recette(args: argparse.Namespace) -> int:
    env = read_env()
    if env.get("REGISTRATION_REQUIRED_STEPS") or env.get("AUTH_ENABLED_METHODS", "PASSWORD") != "PASSWORD":
        fail("La recette crée des comptes par mot de passe seul : lancez d'abord « mode demo » puis « up ».")
    child_env = dict(os.environ)
    if args.url:
        child_env["CAMPUS_URL"] = args.url
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "recette-inscription.py")], cwd=ROOT, env=child_env).returncode


# ------------------------------------------------------------------ analyse des arguments
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="campus.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="vérifie Docker, Compose et les ports").set_defaults(func=cmd_doctor)

    up = sub.add_parser("up", help="initialise, construit et démarre")
    tunnel = up.add_mutually_exclusive_group()
    tunnel.add_argument("--phone", action="store_true", help="ajoute le tunnel Cloudflare rapide (URL aléatoire)")
    tunnel.add_argument("--named-tunnel", action="store_true", help="ajoute le tunnel Cloudflare nommé (CLOUDFLARE_TUNNEL_TOKEN)")
    up.add_argument("--no-build", action="store_true", help="réutilise les images existantes")
    up.add_argument("--no-wait", action="store_true", help="ne pas attendre que la pile soit prête")
    up.set_defaults(func=cmd_up)

    status = sub.add_parser("status", help="santé des services, Eureka et routes")
    status.add_argument("--wait", type=int, default=0, metavar="SECONDES", help="attend que tout soit prêt")
    status.set_defaults(func=cmd_status)

    phone = sub.add_parser("phone", help="URL HTTPS Cloudflare à ouvrir sur le téléphone")
    phone.add_argument("--url", help="vérifier une URL existante (tunnel nommé) au lieu de lire les journaux du tunnel rapide")
    phone.add_argument("--timeout", type=int, default=90, help="secondes d'attente de l'URL (défaut 90)")
    phone.add_argument("--patience", type=int, default=90, help="secondes d'attente de la propagation DNS (défaut 90)")
    phone.add_argument("--no-qr", action="store_true", help="n'affiche pas le QR code")
    phone.add_argument("--light", action="store_true", help="QR code pour terminal à fond clair")
    phone.add_argument("--no-check", action="store_true", help="ne teste pas l'URL publique")
    phone.set_defaults(func=cmd_phone)

    mode = sub.add_parser("mode", help="demo = mot de passe seul ; full = empreinte + visage")
    mode.add_argument("name", nargs="?", choices=sorted(MODES), help="sans argument : affiche les réglages actuels")
    mode.set_defaults(func=cmd_mode)

    logs = sub.add_parser("logs", help="suit les journaux (Ctrl+C pour quitter)")
    logs.add_argument("services", nargs="*", help="ex. gateway auth-service student-service enrollment-service tunnel")
    logs.set_defaults(func=cmd_logs)

    sub.add_parser("ps", help="état des conteneurs").set_defaults(func=cmd_ps)

    down = sub.add_parser("down", help="arrête la pile (conserve les données)")
    down.add_argument("--volumes", action="store_true", help="supprime aussi les bases PostgreSQL")
    down.add_argument("--yes", action="store_true", help="ne demande pas de confirmation")
    down.set_defaults(func=cmd_down)

    recette = sub.add_parser("recette", help="scénario de bout en bout (mode demo requis)")
    recette.add_argument("--url", help="cible (défaut http://localhost:8080 ; accepte l'URL du tunnel)")
    recette.set_defaults(func=cmd_recette)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        say("\nInterrompu.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
