import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from authentication.discovery import EurekaClient


class _Recorder(BaseHTTPRequestHandler):
    calls = []

    def _handle(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        _Recorder.calls.append((self.command, self.path, json.loads(body) if body else None))
        self.send_response(204)
        self.end_headers()

    do_POST = do_PUT = do_DELETE = _handle

    def log_message(self, *a):
        pass


@pytest.fixture
def eureka_mock():
    _Recorder.calls = []
    server = HTTPServer(("127.0.0.1", 0), _Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/eureka"
    server.shutdown()


def test_eureka_register_heartbeat_deregister(eureka_mock):
    client = EurekaClient(eureka_mock, "auth-service", "auth.local", 8081)
    client.register(); client.heartbeat(); client.deregister()
    (m1, p1, body), (m2, p2, _), (m3, p3, _) = _Recorder.calls
    assert (m1, p1) == ("POST", "/eureka/apps/AUTH-SERVICE")
    inst = body["instance"]
    assert inst["app"] == "AUTH-SERVICE" and inst["vipAddress"] == "auth-service" and inst["status"] == "UP"
    assert inst["port"] == {"$": 8081, "@enabled": "true"} and inst["healthCheckUrl"] == "http://auth.local:8081/health"
    assert (m2, p2) == ("PUT", "/eureka/apps/AUTH-SERVICE/auth.local:auth-service:8081")
    assert (m3, p3) == ("DELETE", "/eureka/apps/AUTH-SERVICE/auth.local:auth-service:8081")


def test_config_client_reads_property_sources(monkeypatch):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers["Authorization"].startswith("Basic ")
            body = json.dumps({"propertySources": [
                {"name": "auth-service.yml", "source": {"app.auth.enabled-methods": "PASSWORD", "app.auth.qr.base-url": "https://x"}},
                {"name": "application.yml", "source": {"app.auth.enabled-methods": "PASSWORD,FACE", "other": 1}}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("CONFIG_SERVER_ENABLED", "true")
    monkeypatch.setenv("CONFIG_SERVER_URL", f"http://127.0.0.1:{server.server_port}")
    from config.config_client import load_remote_config
    conf = load_remote_config()
    server.shutdown()
    assert conf["app.auth.enabled-methods"] == "PASSWORD" and conf["other"] == 1   # le 1er propertySource gagne


def test_config_client_failure_is_not_fatal(monkeypatch):
    monkeypatch.setenv("CONFIG_SERVER_ENABLED", "true")
    monkeypatch.setenv("CONFIG_SERVER_URL", "http://127.0.0.1:9")
    from config.config_client import load_remote_config
    assert load_remote_config() == {}


@pytest.mark.django_db
def test_test_ui_toggle(client, settings):
    settings.ENABLE_TEST_UI = True
    assert client.get("/app/").status_code == 200
    assert client.get("/cmm/00000000-0000-0000-0000-000000000000").status_code == 200
    settings.ENABLE_TEST_UI = False
    assert client.get("/app/").status_code == 404
