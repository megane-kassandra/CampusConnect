"""Client minimal du Config Server (Spring Cloud Config) pour le service Django.

Activé seulement si CONFIG_SERVER_ENABLED=true. En cas d'échec le service démarre
quand même avec ses valeurs par défaut / variables d'environnement (comme le
préfixe « optional: » côté Spring). Les secrets ne passent JAMAIS par ici.
"""
import base64
import json
import logging
import os
import urllib.request

logger = logging.getLogger(__name__)


def load_remote_config():
    if os.getenv("CONFIG_SERVER_ENABLED", "false").lower() != "true":
        return {}
    base = os.getenv("CONFIG_SERVER_URL", "http://localhost:8888").rstrip("/")
    profile = os.getenv("CONFIG_PROFILE", "default")
    url = f"{base}/auth-service/{profile}"
    user = os.getenv("CONFIG_CLIENT_USER", "config-client")
    password = os.getenv("CONFIG_CLIENT_PASSWORD", "")
    request = urllib.request.Request(url)
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request.add_header("Authorization", f"Basic {token}")
    try:
        with urllib.request.urlopen(request, timeout=4) as response:  # noqa: S310
            payload = json.load(response)
    except Exception as exc:  # réseau, 401, JSON invalide…
        logger.warning("CONFIG_SERVER_UNAVAILABLE url=%s reason=%s", url, type(exc).__name__)
        return {}
    merged = {}
    # Le premier propertySource a la priorité la plus haute.
    for source in reversed(payload.get("propertySources", [])):
        merged.update(source.get("source", {}))
    logger.info("CONFIG_SERVER_LOADED keys=%d", len(merged))
    return merged
