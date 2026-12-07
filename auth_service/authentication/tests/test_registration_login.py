import re
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from authentication.container import reset_container
from authentication.models import AuthEvent, RegistrationProgress, User, UserQRCode

from .helpers import PASSWORD, api, bearer, enroll_face, enroll_fingerprint, full_student, login, make_admin, reg_payload, register

pytestmark = pytest.mark.django_db


def test_student_full_flow_active_matricule_qr_login_and_scan():
    client, reg, done = full_student()
    assert reg["status"] == "REGISTERING" and reg["requiredSteps"] == ["FACE", "FINGERPRINT"]
    body = done.json()
    assert done.status_code == 200 and body["status"] == "ACTIVE"
    assert re.fullmatch(r"CC\d{4}\d{5}", body["matricule"])
    assert body["qr"]["url"].startswith("http://localhost:8081/api/auth/qr/v1.")
    assert body["qr"]["imageDataUri"].startswith("data:image/png;base64,")

    # connexion par email ET par matricule ; JWT conforme au contrat v1.1.0
    for ident in ("alice@example.com", body["matricule"]):
        r = login(client, ident)
        assert r.status_code == 200, r.content
    import jwt
    claims = jwt.decode(r.json()["accessToken"], options={"verify_signature": False})
    assert set(claims) >= {"sub", "email", "role", "matricule", "amr", "jti", "iat", "exp"}
    assert claims["role"] == "STUDENT" and claims["amr"] == ["pwd"] and claims["matricule"] == body["matricule"]
    assert claims["exp"] - claims["iat"] == 15 * 60

    me = bearer(client, r.json()["accessToken"]).get("/api/auth/me").json()
    assert me["status"] == "ACTIVE" and me["role"] == "STUDENT"
    qr = client.get("/api/auth/me/qr").json()
    assert client.get("/api/auth/me/qr/image").headers["Content-Type"] == "image/png"

    # scan : 302 vers la page CMM ; le jeton ne contient ni userId ni email
    token = qr["url"].rsplit("/", 1)[1]
    assert me["id"] not in token and "alice" not in token
    client.credentials()
    scan = client.get(f"/api/auth/qr/{token}", HTTP_ACCEPT="text/html")
    assert scan.status_code == 302 and scan["Location"] == f"http://localhost:8081/cmm/{me['id']}"
    js = client.get(f"/api/auth/qr/{token}", HTTP_ACCEPT="application/json")
    assert js.status_code == 200 and js.json()["redirectUrl"].endswith(me["id"])
    assert UserQRCode.objects.get(user_id=me["id"]).scan_count == 2


def test_incomplete_registration_409_with_missing_steps():
    client = api()
    reg = register(client)
    enroll_fingerprint(client, reg["registrationToken"])
    r = bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    assert r.status_code == 409 and r.json()["code"] == "REGISTRATION_INCOMPLETE"
    assert r.json()["details"]["missingSteps"] == ["FACE"]
    assert User.objects.get(email="alice@example.com").status == "REGISTERING"


@override_settings(REGISTRATION_REQUIRED_STEPS=[])
def test_demo_mode_no_required_steps():
    reset_container()
    client = api()
    reg = register(client)
    done = bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    assert done.status_code == 200 and done.json()["status"] == "ACTIVE"


def test_registering_account_cannot_login():
    client = api()
    register(client)
    r = login(client, "alice@example.com")
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_NOT_ACTIVE" and r.json()["details"]["status"] == "REGISTERING"


def test_lecturer_needs_admin_approval_then_gets_qr():
    client = api()
    reg = register(client, email="prof@example.com", role="LECTURER")
    enroll_fingerprint(client, reg["registrationToken"]); enroll_face(client, reg["registrationToken"], identity="prof")
    done = bearer(client, reg["registrationToken"]).post("/api/auth/register/complete").json()
    assert done["status"] == "PENDING_APPROVAL" and "qr" not in done
    assert login(client, "prof@example.com").json()["details"]["status"] == "PENDING_APPROVAL"

    admin, pwd = make_admin()
    token = login(client, admin, pwd).json()["accessToken"]
    bearer(client, token)
    pending = client.get("/api/auth/registrations").json()
    assert pending["total"] == 1
    uid = pending["items"][0]["id"]
    approved = client.post(f"/api/auth/users/{uid}/approve", {}, format="json")
    assert approved.status_code == 200 and approved.json()["status"] == "ACTIVE" and approved.json()["role"] == "LECTURER"
    assert UserQRCode.objects.filter(user_id=uid, status="ACTIVE").count() == 1
    assert login(client, "prof@example.com").status_code == 200
    # un enseignant n'a pas de matricule étudiant
    assert User.objects.get(pk=uid).matricule is None


def test_reject_purges_biometrics():
    client = api()
    reg = register(client, email="x@example.com", role="ADMIN")
    enroll_fingerprint(client, reg["registrationToken"]); enroll_face(client, reg["registrationToken"], identity="x")
    bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    admin, pwd = make_admin()
    bearer(client, login(client, admin, pwd).json()["accessToken"])
    uid = client.get("/api/auth/registrations").json()["items"][0]["id"]
    assert client.post(f"/api/auth/users/{uid}/reject", {"reason": "doublon"}, format="json").status_code == 200
    user = User.objects.get(pk=uid)
    assert user.status == "REJECTED" and not user.face_templates.exists() and not user.fingerprint_credentials.exists()
    assert login(client, "x@example.com").json()["code"] == "ACCOUNT_NOT_ACTIVE"


def test_register_validation_and_duplicates_and_resume():
    client = api()
    weak = client.post("/api/auth/register", reg_payload(password="abc"), format="json")
    assert weak.status_code == 400 and weak.json()["code"] == "VALIDATION_ERROR"
    assert client.post("/api/auth/register", reg_payload(requestedRole="ROOT"), format="json").status_code == 400
    assert client.post("/api/auth/register", reg_payload(phone="abc"), format="json").status_code == 400
    register(client)
    dup = client.post("/api/auth/register", reg_payload(), format="json")
    assert dup.status_code == 409 and dup.json()["code"] == "EMAIL_ALREADY_EXISTS" and dup.json()["details"]["canResume"] is True
    assert client.post("/api/auth/register/resume", {"identifier": "alice@example.com", "password": "Wrong123"}, format="json").status_code == 401
    ok = client.post("/api/auth/register/resume", {"identifier": "alice@example.com", "password": PASSWORD}, format="json")
    assert ok.status_code == 200 and ok.json()["registrationToken"]


def test_password_is_argon2_not_plaintext():
    register(api())
    assert User.objects.get(email="alice@example.com").password.startswith("argon2$")


def test_expired_registration_410_and_purge():
    client = api()
    reg = register(client)
    RegistrationProgress.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    r = bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    assert r.status_code == 410 and r.json()["code"] == "REGISTRATION_EXPIRED"
    assert not User.objects.filter(email="alice@example.com").exists()
    # purge périodique
    register(client, email="b@example.com")
    RegistrationProgress.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    call_command("purge_expired_registrations")
    assert User.objects.count() == 0


def test_login_errors_are_indistinguishable_and_lock_after_5_failures():
    client, _, _ = full_student()
    unknown = login(client, "ghost@example.com")
    wrong = login(client, "alice@example.com", "Wrong1234")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()
    for _ in range(3):
        assert login(client, "alice@example.com", "Wrong1234").status_code == 401
    assert login(client, "alice@example.com", "Wrong1234").status_code == 401  # 5e échec
    locked = login(client, "alice@example.com")  # même avec le bon mot de passe
    assert locked.status_code == 423 and locked.json()["code"] == "ACCOUNT_LOCKED" and "Retry-After" in locked
    assert AuthEvent.objects.filter(event_type="LOGIN_BLOCKED").exists()


@override_settings(AUTH_ENABLED_METHODS=["FACE", "FINGERPRINT"], REGISTRATION_REQUIRED_STEPS=[])
def test_password_method_can_be_disabled_by_configuration():
    reset_container()
    client = api()
    reg = register(client)
    bearer(client, reg["registrationToken"]).post("/api/auth/register/complete")
    r = login(client, "alice@example.com")
    assert r.status_code == 403 and r.json()["code"] == "METHOD_DISABLED"


def test_refresh_rotation_and_reuse_detection():
    client, _, _ = full_student()
    first = login(client, "alice@example.com").json()
    second = client.post("/api/auth/refresh", {"refreshToken": first["refreshToken"]}, format="json")
    assert second.status_code == 200 and second.json()["refreshToken"] != first["refreshToken"]
    # rejeu de l'ancien jeton -> 401 et toute la famille est révoquée
    assert client.post("/api/auth/refresh", {"refreshToken": first["refreshToken"]}, format="json").status_code == 401
    assert client.post("/api/auth/refresh", {"refreshToken": second.json()["refreshToken"]}, format="json").status_code == 401
    assert AuthEvent.objects.filter(event_type="TOKEN_REUSE_DETECTED").exists()


def test_logout_revokes_refresh_token():
    client, _, _ = full_student()
    tokens = login(client, "alice@example.com").json()
    bearer(client, tokens["accessToken"])
    assert client.post("/api/auth/logout", {"refreshToken": tokens["refreshToken"]}, format="json").status_code == 204
    client.credentials()
    assert client.post("/api/auth/refresh", {"refreshToken": tokens["refreshToken"]}, format="json").status_code == 401


def test_token_scopes_are_not_interchangeable():
    client, reg, _ = full_student(email="s@example.com")
    access = login(client, "s@example.com").json()["accessToken"]
    new = register(client, email="n@example.com")
    # jeton d'inscription refusé partout ailleurs
    assert bearer(client, new["registrationToken"]).get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/users").status_code == 401
    # jeton d'accès refusé sur les endpoints réservés à l'inscription
    assert bearer(client, access).get("/api/auth/register/status").status_code == 401
    # signature falsifiée / absence de jeton
    assert bearer(client, access[:-3] + "abc").get("/api/auth/me").status_code == 401
    client.credentials()
    assert client.get("/api/auth/me").status_code == 401


def test_admin_endpoints_require_admin_role():
    client, _, _ = full_student()
    bearer(client, login(client, "alice@example.com").json()["accessToken"])
    for path in ("users", "registrations", "audit"):
        assert client.get(f"/api/auth/{path}").status_code == 403
    admin, pwd = make_admin()
    bearer(client, login(client, admin, pwd).json()["accessToken"])
    assert client.get("/api/auth/users").json()["total"] == 2
    assert client.get("/api/auth/audit").status_code == 200


def test_admin_can_change_role_but_not_demote_self():
    client, _, _ = full_student()
    admin, pwd = make_admin()
    bearer(client, login(client, admin, pwd).json()["accessToken"])
    sid = User.objects.get(email="alice@example.com").pk
    assert client.patch(f"/api/auth/users/{sid}/role", {"role": "LECTURER"}, format="json").json()["role"] == "LECTURER"
    aid = User.objects.get(email=admin).pk
    assert client.patch(f"/api/auth/users/{aid}/role", {"role": "STUDENT"}, format="json").status_code == 403


def test_qr_revoke_regenerate_and_invalid_token():
    client, _, done = full_student()
    old_token = done.json()["qr"]["url"].rsplit("/", 1)[1]
    admin, pwd = make_admin()
    bearer(client, login(client, admin, pwd).json()["accessToken"])
    uid = User.objects.get(email="alice@example.com").pk
    new = client.post(f"/api/auth/users/{uid}/qr/regenerate", {"reason": "perdu"}, format="json").json()
    new_token = new["url"].rsplit("/", 1)[1]
    client.credentials()
    assert client.get(f"/api/auth/qr/{old_token}", HTTP_ACCEPT="application/json").status_code == 410
    assert client.get(f"/api/auth/qr/{new_token}", HTTP_ACCEPT="application/json").status_code == 200
    assert UserQRCode.objects.filter(user_id=uid, status="ACTIVE").count() == 1
    bearer(client, login(client, admin, pwd).json()["accessToken"])
    assert client.post(f"/api/auth/users/{uid}/qr/revoke", {"reason": "x"}, format="json").status_code == 204
    client.credentials()
    assert client.get(f"/api/auth/qr/{new_token}", HTTP_ACCEPT="application/json").json()["code"] == "QR_REVOKED"
    # le statut du compte ne change pas (§7)
    assert User.objects.get(pk=uid).status == "ACTIVE"
    bad = client.get("/api/auth/qr/v1.deadbeef.AAAA", HTTP_ACCEPT="application/json")
    assert bad.status_code == 404 and bad.json()["code"] == "QR_INVALID"
    page = client.get("/api/auth/qr/v1.deadbeef.AAAA", HTTP_ACCEPT="text/html")
    assert page.status_code == 404 and b"QR_INVALID" in page.content


@override_settings(THROTTLE_QR_SCAN_PER_MINUTE=3)
def test_qr_scan_is_rate_limited():
    client = api()
    codes = [client.get("/api/auth/qr/v1.aa.bb", HTTP_ACCEPT="application/json").status_code for _ in range(5)]
    assert codes[:3] == [404] * 3 and codes[3:] == [429, 429]


@override_settings(THROTTLE_REGISTER_PER_HOUR=2)
def test_registration_is_rate_limited():
    client = api()
    codes = [client.post("/api/auth/register", reg_payload(email=f"u{i}@example.com"), format="json").status_code for i in range(3)]
    assert codes == [201, 201, 429]


def test_audit_trail_has_no_secrets():
    client, _, done = full_student()
    login(client, "alice@example.com")
    login(client, "alice@example.com", "Wrong1234")
    types = set(AuthEvent.objects.values_list("event_type", flat=True))
    assert {"USER_REGISTERED", "REGISTRATION_COMPLETED", "QR_GENERATED", "LOGIN_SUCCESS", "LOGIN_FAILED", "PASSKEY_ENROLLED", "FACE_ENROLLED"} <= types
    dump = " ".join(f"{e.reason} {e.user_agent}" for e in AuthEvent.objects.all())
    token = done.json()["qr"]["url"].rsplit("/", 1)[1]
    assert PASSWORD not in dump and token not in dump and "/api/auth/qr/" not in dump


def test_health_and_error_format():
    client = api()
    assert client.get("/health").json() == {"status": "UP"}
    err = client.get("/api/auth/me").json()
    assert set(err) == {"code", "message", "details"}
    assert client.post("/api/auth/login", {}, format="json").json()["code"] == "VALIDATION_ERROR"
