import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from authentication.models import AuthEvent, FaceTemplate

from .helpers import YAWS_LEFT, api, bearer, enroll_face, frames, full_student, login, register

pytestmark = pytest.mark.django_db


def face_login(client, identifier, identity, yaws=None, challenge=None, **spec):
    client.credentials()
    ch = challenge or client.post("/api/auth/face/challenge", {"identifier": identifier}, format="json").json()
    files = frames(identity, ch["action"], yaws=yaws, **spec)
    return client.post("/api/auth/face/verify", {"identifier": identifier, "challengeId": ch["challengeId"], "frames": files},
                       format="multipart"), ch


def test_face_login_success_issues_tokens_with_amr_face():
    client, _, _ = full_student(email="alice@example.com")
    r, _ = face_login(client, "alice@example.com", "alice@example.com")
    assert r.status_code == 200, r.content
    import jwt
    assert jwt.decode(r.json()["accessToken"], options={"verify_signature": False})["amr"] == ["face"]
    assert AuthEvent.objects.filter(event_type="FACE_SUCCESS").exists()


def test_face_login_by_matricule():
    client, _, done = full_student()
    r, _ = face_login(client, done.json()["matricule"], "alice@example.com")
    assert r.status_code == 200


def test_other_person_is_rejected_and_counts_as_failure():
    client, _, _ = full_student()
    r, _ = face_login(client, "alice@example.com", "intrus")
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"
    assert AuthEvent.objects.filter(event_type="FACE_FAILED").exists()


def test_static_photo_fails_liveness():
    client, _, _ = full_student()
    r, _ = face_login(client, "alice@example.com", "alice@example.com", yaws=[0.0] * 5)
    assert r.status_code == 401 and r.json()["code"] == "LIVENESS_FAILED" and r.json()["details"]["reason"] == "no_head_turn"


def test_wrong_turn_direction_fails_liveness():
    client, _, _ = full_student()
    ch = client.post("/api/auth/face/challenge", {"identifier": "alice@example.com"}, format="json").json()
    opposite = [-y for y in YAWS_LEFT] if ch["action"] == "TURN_LEFT" else YAWS_LEFT
    r, _ = face_login(client, "alice@example.com", "alice@example.com", yaws=opposite, challenge=ch)
    assert r.status_code == 401 and r.json()["code"] == "LIVENESS_FAILED"


def test_identity_swap_during_challenge_fails():
    client, _, _ = full_student()
    ch = client.post("/api/auth/face/challenge", {"identifier": "alice@example.com"}, format="json").json()
    files = frames("alice@example.com", ch["action"])[:3] + frames("intrus", ch["action"])[3:]
    r = client.post("/api/auth/face/verify", {"identifier": "alice@example.com", "challengeId": ch["challengeId"], "frames": files}, format="multipart")
    assert r.status_code == 401 and r.json()["details"]["reason"] == "identity_changed"


def test_challenge_is_single_use_and_bound_to_identifier():
    client, _, _ = full_student()
    r, ch = face_login(client, "alice@example.com", "alice@example.com")
    assert r.status_code == 200
    replay, _ = face_login(client, "alice@example.com", "alice@example.com", challenge=ch)
    assert replay.status_code == 410 and replay.json()["code"] == "CHALLENGE_EXPIRED"
    # défi émis pour un autre identifiant
    ch2 = client.post("/api/auth/face/challenge", {"identifier": "bob@example.com"}, format="json").json()
    stolen, _ = face_login(client, "alice@example.com", "alice@example.com", challenge=ch2)
    assert stolen.status_code == 410


def test_unknown_identifier_gets_challenge_then_generic_401():
    client = api()
    r, ch = face_login(client, "ghost@example.com", "ghost")
    assert ch["challengeId"] and r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"


def test_quality_checks():
    client, _, _ = full_student()
    for spec, reason in [({"faces": 2}, "multiple_faces"), ({"faces": 0}, "no_face"), ({"size": 30}, "face_too_small"),
                         ({"bright": 5}, "bad_lighting"), ({"sharp": 1}, "blurry"), ({"score": 0.2}, "low_detection_score")]:
        r, _ = face_login(client, "alice@example.com", "alice@example.com", **spec)
        assert r.status_code == 422 and r.json()["details"]["reason"] == reason, (spec, r.content)


def test_frame_count_type_and_size_validation():
    client, _, _ = full_student()
    ch = client.post("/api/auth/face/challenge", {"identifier": "alice@example.com"}, format="json").json()
    two = frames("alice@example.com", ch["action"])[:2]
    assert client.post("/api/auth/face/verify", {"identifier": "alice@example.com", "challengeId": ch["challengeId"], "frames": two}, format="multipart").status_code == 400
    exe = [SimpleUploadedFile("a.exe", b"MZ", content_type="application/octet-stream")] * 3
    assert client.post("/api/auth/face/verify", {"identifier": "alice@example.com", "challengeId": ch["challengeId"], "frames": exe}, format="multipart").status_code == 400


def test_not_enrolled_account_gets_409():
    client = api()
    reg = register(client, email="nobody@example.com")
    with override_settings(REGISTRATION_REQUIRED_STEPS=[]):
        from authentication.container import reset_container
        reset_container()
        bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    r, _ = face_login(client, "nobody@example.com", "nobody@example.com")
    assert r.status_code == 409 and r.json()["code"] == "BIOMETRIC_NOT_ENROLLED"


def test_enrollment_requires_consent():
    client = api()
    reg = register(client)
    bearer(client, reg["registrationToken"])
    assert client.post("/api/auth/register/face/challenge").json()["code"] == "CONSENT_REQUIRED"


def test_templates_are_encrypted_and_no_image_is_stored():
    client, _, _ = full_student()
    templates = FaceTemplate.objects.all()
    assert 1 <= templates.count() <= 3
    from facial_auth.engines import FakeFaceEngine
    raw = FakeFaceEngine.vector("alice@example.com").tobytes()
    for t in templates:
        stored = bytes(t.embedding_enc)
        assert raw[:64] not in stored and stored.startswith(b"gAAAA")   # jeton Fernet


def test_withdraw_consent_and_delete_face():
    client, _, _ = full_student()
    tokens = login(client, "alice@example.com").json()
    bearer(client, tokens["accessToken"])
    assert client.delete("/api/auth/face").status_code == 204
    assert not FaceTemplate.objects.exists()
    # ré-enrôlement après activation avec un jeton d'accès
    assert enroll_face(client, tokens["accessToken"], identity="alice@example.com").status_code == 200
    assert FaceTemplate.objects.exists()
    assert client.delete("/api/auth/biometrics/consent?kind=FACE").status_code == 204
    assert not FaceTemplate.objects.exists()


def test_withdrawing_consent_during_registration_reopens_the_step():
    client = api()
    reg = register(client)
    assert enroll_face(client, reg["registrationToken"]).status_code == 200
    bearer(client, reg["registrationToken"])
    assert "FACE" in client.get("/api/auth/register/status").json()["completedSteps"]
    client.delete("/api/auth/biometrics/consent?kind=FACE")
    assert "FACE" not in client.get("/api/auth/register/status").json()["completedSteps"]


@override_settings(AUTH_ENABLED_METHODS=["PASSWORD"], REGISTRATION_REQUIRED_STEPS=[])
def test_face_disabled_by_configuration():
    client = api()
    assert client.post("/api/auth/face/challenge", {"identifier": "a@b.cd"}, format="json").status_code == 403
