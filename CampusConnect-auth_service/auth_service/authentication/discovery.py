"""Enregistrement auprès d'Eureka (API REST) : le service Django devient visible de la Gateway.

Même rôle que `eureka-client` côté Spring : register -> heartbeat toutes les 30 s -> deregister à l'arrêt.
Aucune dépendance externe (urllib).
"""
import atexit
import json
import logging
import socket
import threading
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)


def _guess_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))  # aucune donnée envoyée
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class EurekaClient:
    def __init__(self, eureka_url, app_name, host, port, health_path="/health", interval=30):
        self.base = eureka_url.rstrip("/")
        self.app = app_name.upper()
        self.host = host or _guess_ip()
        self.port = int(port)
        self.health_path = health_path
        self.interval = interval
        self.instance_id = f"{self.host}:{self.app.lower()}:{self.port}"
        self._stop = threading.Event()
        self._thread = None

    # -- corps d'enregistrement
    def instance_payload(self):
        home = f"http://{self.host}:{self.port}/"
        return {"instance": {
            "instanceId": self.instance_id, "hostName": self.host, "app": self.app, "ipAddr": self.host,
            "vipAddress": self.app.lower(), "secureVipAddress": self.app.lower(), "status": "UP",
            "port": {"$": self.port, "@enabled": "true"}, "securePort": {"$": 443, "@enabled": "false"},
            "homePageUrl": home, "statusPageUrl": home + self.health_path.lstrip("/"),
            "healthCheckUrl": home + self.health_path.lstrip("/"),
            "dataCenterInfo": {"@class": "com.netflix.appinfo.InstanceInfo$DefaultDataCenterInfo", "name": "MyOwn"},
            "metadata": {"language": "python", "framework": "django"},
        }}

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.base}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310
            return resp.status

    def register(self):
        return self._request("POST", f"/apps/{self.app}", self.instance_payload())

    def heartbeat(self):
        try:
            return self._request("PUT", f"/apps/{self.app}/{self.instance_id}")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:  # Eureka a redémarré : se ré-enregistrer
                return self.register()
            raise

    def deregister(self):
        try:
            self._request("DELETE", f"/apps/{self.app}/{self.instance_id}")
        except Exception:  # noqa: BLE001
            pass

    def _loop(self):
        registered = False
        while not self._stop.is_set():
            try:
                self.heartbeat() if registered else self.register()
                if not registered:
                    logger.info("EUREKA_REGISTERED app=%s instance=%s", self.app, self.instance_id)
                registered = True
            except Exception as exc:  # noqa: BLE001
                registered = False
                logger.warning("EUREKA_UNAVAILABLE %s: %s", self.base, type(exc).__name__)
            self._stop.wait(self.interval if registered else 10)

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="eureka-client", daemon=True)
        self._thread.start()
        atexit.register(self.stop)

    def stop(self):
        self._stop.set()
        self.deregister()
