import json
from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

PASSWORD = "Secret123"
YAWS_LEFT = [0.0, 0.05, 0.26, 0.32, 0.30]
YAWS_RIGHT = [-y for y in YAWS_LEFT]


def api():
    return APIClient(HTTP_HOST="localhost:8081")


def bearer(client, token):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def reg_payload(email="alice@example.com", role="STUDENT", **extra):
    data = {"email": email, "password": PASSWORD, "firstName": "Alice", "lastName": "Nkomo",
            "phone": "+237 612345678", "requestedRole": role}
    data.update(extra)
    return data


def frames(identity, action="TURN_LEFT", yaws=None, **spec):
    """Images simulées pour FakeFaceEngine (JSON dans un faux JPEG)."""
    yaws = yaws or (YAWS_LEFT if action == "TURN_LEFT" else YAWS_RIGHT)
    return [SimpleUploadedFile(f"f{i}.jpg", json.dumps({"id": identity, "yaw": y, **spec}).encode(), content_type="image/jpeg")
            for i, y in enumerate(yaws)]


def register(client, **kw):
    r = client.post("/api/auth/register", reg_payload(**kw), format="json")
    assert r.status_code == 201, r.content
    return r.json()


def enroll_fingerprint(client, token):
    """Enrôle une passkey avec une vérification WebAuthn simulée."""
    bearer(client, token)
    client.post("/api/auth/register/consent", {"kind": "FINGERPRINT"}, format="json")
    options = client.post("/api/auth/register/fingerprint/options")
    assert options.status_code == 200, options.content
    fake = SimpleNamespace(credential_id=b"cred-" + token[-6:].encode(), credential_public_key=b"pub", sign_count=0)
    body = {"challengeId": options.json()["challengeId"],
            "response": {"id": "x", "rawId": "x", "type": "public-key", "response": {}}}
    with patch("fingerprint_auth.webauthn_service.verify_registration_response", return_value=fake):
        return client.post("/api/auth/register/fingerprint/verify", body, format="json")


def enroll_face(client, token, identity="alice", **spec):
    bearer(client, token)
    client.post("/api/auth/register/consent", {"kind": "FACE"}, format="json")
    ch = client.post("/api/auth/register/face/challenge").json()
    r = client.post("/api/auth/register/face", {"challengeId": ch["challengeId"], "frames": frames(identity, ch["action"], **spec)},
                    format="multipart")
    return r


def full_student(client=None, email="alice@example.com"):
    """Inscription complète (empreinte + visage simulés) -> (client, registration json, complete json)."""
    client = client or api()
    reg = register(client, email=email)
    assert enroll_fingerprint(client, reg["registrationToken"]).status_code == 200
    assert enroll_face(client, reg["registrationToken"], identity=email).status_code == 200
    done = bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    client.credentials()
    return client, reg, done


def login(client, identifier, password=PASSWORD):
    client.credentials()
    return client.post("/api/auth/login", {"identifier": identifier, "password": password}, format="json")


def make_admin(email="admin@example.com"):
    from django.core.management import call_command
    call_command("seed_admin", email=email, password="Admin12345")
    return email, "Admin12345"
