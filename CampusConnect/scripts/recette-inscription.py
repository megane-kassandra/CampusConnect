"""Crée des données fictives et vérifie les parcours sur une pile de démonstration isolée."""
import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import struct
import urllib.error
import urllib.request
import uuid
import zlib

BASE = os.environ.get("CAMPUS_URL", "http://localhost:8080").rstrip("/")
ENR = "/api/enrollments/v1"
STU = "/api/students/v1"
NOW = dt.datetime.now(dt.timezone.utc)
RUN = uuid.uuid4().hex[:8].upper()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def key():
    return {"Idempotency-Key": str(uuid.uuid4())}


def match(obj):
    return {"If-Match": '"v%d"' % obj["version"]}


def request(method, path, token=None, data=None, expected=200, headers=None, raw=None):
    send = dict(headers or {})
    payload = raw
    if data is not None:
        payload = json.dumps(data).encode()
        send["Content-Type"] = "application/json"
    if token:
        send["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=payload, method=method, headers=send)
    try:
        response = opener.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        body = response.read()
        if response.status != expected:
            raise AssertionError(f"{method} {path}: {response.status} au lieu de {expected}: {body[:500]!r}")
        if response.headers.get_content_type() == "application/json":
            return json.loads(body)
        return body


def login(email, password):
    return request("POST", "/api/auth/login", data={"identifier": email, "password": password})["accessToken"]


def register(role, label, phone):
    email = f"recette-{label.lower()}-{RUN.lower()}@example.test"
    password = "Campustest42!"
    data = request("POST", "/api/auth/register", data={
        "firstName": label, "lastName": "Recette", "email": email, "phone": phone,
        "password": password, "requestedRole": role,
    }, expected=201)
    registration = data["registrationToken"]
    request("POST", "/api/auth/register/complete", registration)
    return email, password, registration


def png(red):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes([0, red, 123, 32]))) + chunk(b"IEND", b""))


def upload(app, actor, binary, expected=201):
    boundary = uuid.uuid4().hex
    start = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\nDIPLOME\r\n"
             f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"diplome.png\"\r\n"
             "Content-Type: image/png\r\n\r\n").encode()
    return request("POST", ENR + "/applications/" + app["id"] + "/documents", actor, expected=expected,
                   headers={**match(app), "Content-Type": "multipart/form-data; boundary=" + boundary},
                   raw=start + binary + f"\r\n--{boundary}--\r\n".encode())


def load_admin_credentials():
    """ADMIN_EMAIL / ADMIN_PASSWORD : variables d'environnement, sinon auth_service/.env (sans `export`, donc aussi sous Windows)."""
    env_file = Path(__file__).resolve().parents[1] / "auth_service" / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in ("ADMIN_EMAIL", "ADMIN_PASSWORD"):
                os.environ.setdefault(key.strip(), value.split(" #", 1)[0].strip().strip("\"'"))
    missing = [name for name in ("ADMIN_EMAIL", "ADMIN_PASSWORD") if not os.environ.get(name)]
    if missing:
        raise SystemExit("Variables manquantes : " + ", ".join(missing) + " (définissez-les ou lancez python scripts/init-local.py).")


def main():
    load_admin_credentials()
    admin = login(os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"])
    owner_email, owner_password, registration = register("STUDENT", "Amina", "+237677001122")
    owner = login(owner_email, owner_password)
    email, password, _ = register("STUDENT", "Autre", "+237677001123")
    other = login(email, password)
    student = request("PUT", STU + "/me", owner, expected=201)
    request("GET", ENR + "/applications", registration, expected=401)

    def year_offer(start, level):
        code = f"{start}-{start+1}"
        years = request("GET", STU + "/academic-years", admin)
        year = next((candidate for candidate in years if candidate["code"] == code), None)
        if year is None:
            year = request("POST", STU + "/academic-years", admin, {
                "code": code, "startsOn": f"{start}-09-01", "endsOn": f"{start+1}-06-30",
            }, expected=201)
        offer = request("POST", STU + "/academic-years/" + year["id"] + "/offerings", admin, {
            "facultyCode": "FS", "facultyLabel": "Faculté des sciences", "programCode": "INFO" + RUN,
            "programLabel": "Informatique fictive", "levelCode": level, "levelLabel": level,
        }, expected=201)
        return year["id"], offer["id"]

    def campaign(year, offering, code, typ, with_documents):
        payload = {
            "code": code + RUN, "yearId": year, "offeringId": offering,
            "opensAt": (NOW - dt.timedelta(hours=1)).isoformat(), "closesAt": (NOW + dt.timedelta(days=1)).isoformat(),
            "settings": {"communique": "", "description": "Recette fictive", "feesXaf": 1000, "types": [typ]},
            "policy": {
                "requiredFields": ["DIPLOME"] if with_documents else [],
                "documentTypes": ["DIPLOME"] if with_documents else [],
                "requiredDocuments": ["DIPLOME"] if with_documents else [],
                "requiredChecks": ["PAYMENT", "MEDICAL"] if with_documents else [],
                "allowLateCorrections": True,
            },
        }
        replay = key()
        c = request("POST", ENR + "/campaigns", admin, payload, expected=201, headers=replay)
        assert request("POST", ENR + "/campaigns", admin, payload, expected=201, headers=replay) == c
        assert request("POST", ENR + "/campaigns", admin, dict(payload, code="CHANGE"), expected=409,
                       headers=replay)["code"] == "IDEMPOTENCY_KEY_REUSED"
        path = ENR + "/campaigns/" + c["id"]
        request("GET", path, expected=404)
        c = request("POST", path + "/publish", admin, {"reason": "Ouverture de la recette"}, headers=match(c))
        request("PUT", path + "/catalog", admin, {"terms": [{
            "termId": "S1", "minimumCredits": 6, "maximumCredits": 9, "subjects": [
                {"id": "INF101", "title": "Informatique", "credits": 6, "category": "REQUIRED", "excludes": []},
                {"id": "INF102", "title": "Atelier", "credits": 3, "category": "OPTIONAL", "excludes": []},
            ],
        }]}, headers=match(c))
        return c

    def annual(year, offering, validate=True):
        records = STU + "/records/" + student["id"] + "/academic-records"
        draft = request("POST", records, admin, {"academicYearId": year, "offeringId": offering}, expected=201)
        if validate:
            request("POST", records + "/" + year + "/validate", admin, headers=match(draft))
        return records + "/" + year, draft

    def new_application(c, typ, actor, applicant=None):
        data = {"campaignId": c["id"], "type": typ, "fields": {"DIPLOME": "Baccalauréat"} if applicant else {}}
        if applicant:
            data["applicant"] = applicant
        response = request("POST", ENR + "/applications", actor, data, expected=201, headers=key())
        return request("GET", ENR + "/applications/" + response["id"], actor)

    def move(app, action, actor, data=None, method="POST", expected=200, headers=None):
        return request(method, ENR + "/applications/" + app["id"] + "/" + action, actor, data,
                       expected=expected, headers={**match(app), **(headers or {})})

    year1, offer1 = year_offer(2026, "L1")
    c1 = campaign(year1, offer1, "ADMISSION", "FIRST_ADMISSION", True)
    a = new_application(c1, "FIRST_ADMISSION", admin, {"firstName": "Amina", "lastName": "Recette", "email": owner_email})
    app_route = ENR + "/applications/" + a["id"]
    request("GET", app_route, owner, expected=404)
    move(a, "submit", admin, expected=422)
    upload(a, admin, b"<html>not an image</html>", expected=422)
    a = upload(a, admin, png(16))
    original = a["documents"][0]["id"]
    request("GET", app_route + "/documents/" + original + "/content", other, expected=404)
    a = move(a, "submit", admin)
    stale = a
    a = move(a, "review", admin)
    move(stale, "review", admin, expected=412)
    overdue = NOW + dt.timedelta(hours=2)
    a = move(a, "decision", admin, {"decision": "REQUEST_CHANGES", "reason": "Justificatif à remplacer",
                                    "targets": ["document:DIPLOME"], "deadline": overdue.isoformat()})
    move(a, "submit", admin, expected=422)
    a = move(a, "student-link", admin, {"studentId": student["id"]}, method="PUT")
    a = request("GET", app_route, owner)
    a = upload(a, owner, png(32))
    assert a["documents"][0]["version"] == 2
    a = move(a, "submit", owner)
    assert len(request("GET", app_route + "/revisions", admin)) == 2
    assert request("GET", app_route + "/documents/" + original + "/content", admin) == png(16)
    a = move(a, "review", admin)
    a = move(a, "decision", admin, {"decision": "APPROVE", "reference": "PV fictif-01"})
    move(a, "finalize", admin, expected=422, headers=key())
    for check in ("PAYMENT", "MEDICAL"):
        a = move(a, "checks/" + check, admin, {"status": "VERIFIED", "verifiedOn": NOW.date().isoformat(),
                                               "reference": "PREUVE-" + RUN + check}, method="PUT")
    annual_path, draft = annual(year1, offer1, validate=False)
    move(a, "finalize", admin, expected=422, headers=key())
    _, other_offer = year_offer(2026, "L1B")
    different = request("PATCH", annual_path, admin, {"offeringId": other_offer}, headers=match(draft))
    assert move(a, "finalize", admin, expected=422, headers=key())["code"] == "OFFERING_MISMATCH"
    corrected = request("PATCH", annual_path, admin, {"offeringId": offer1}, headers=match(different))
    request("POST", annual_path + "/validate", admin, headers=match(corrected))
    replay = key()
    with concurrent.futures.ThreadPoolExecutor(2) as executor:
        futures = [executor.submit(move, a, "finalize", admin, expected=201, headers=replay) for _ in range(2)]
        answers = [future.result() for future in futures]
    assert answers[0] == answers[1]
    result = answers[0]
    assert move(a, "finalize", admin, expected=201, headers=replay) == result
    assert request("GET", app_route, owner)["status"] == "FINALISE"
    duplicate_campaign = campaign(year1, offer1, "DOUBLON", "FIRST_ADMISSION", False)
    duplicate = new_application(duplicate_campaign, "FIRST_ADMISSION", owner)
    duplicate = move(duplicate, "submit", owner)
    duplicate = move(duplicate, "review", admin)
    duplicate = move(duplicate, "decision", admin, {"decision": "APPROVE", "reason": "Recette d’unicité"})
    duplicate = move(duplicate, "student-link", admin, {"studentId": student["id"]}, method="PUT")
    assert move(duplicate, "finalize", admin, expected=409, headers=replay)["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert move(duplicate, "finalize", admin, expected=409, headers=key())["code"] == "DUPLICATE_ENROLLMENT"
    enrollment = ENR + "/enrollments/" + result["enrollmentId"]
    assert request("GET", enrollment + "/certificate", owner).startswith(b"%PDF-")
    request("GET", enrollment + "/certificate", other, expected=404)
    term = enrollment + "/terms/S1/subjects"
    request("PUT", term, owner, {"catalogVersion": 1, "subjectIds": ["INF101", "INF101"]},
            expected=422, headers={"If-None-Match": "*"})
    draft = request("PUT", term, owner, {"catalogVersion": 1, "subjectIds": ["INF102"]},
                    expected=201, headers={"If-None-Match": "*"})
    request("POST", term + "/confirm", owner, expected=422, headers=match(draft))
    draft = request("PUT", term, owner, {"catalogVersion": 1, "subjectIds": ["INF101", "INF102"]}, headers=match(draft))
    confirmed = request("POST", term + "/confirm", owner, headers=match(draft))
    assert confirmed["state"] == "CONFIRMED" and sum(item["credits"] for item in confirmed["subjects"]) == 9
    assert request("GET", term + "/certificate", owner).startswith(b"%PDF-")

    year2, offer2 = year_offer(2027, "L2")
    annual(year2, offer2)
    c2 = campaign(year2, offer2, "REINSCRIPTION", "REENROLLMENT", False)
    b = new_application(c2, "REENROLLMENT", owner)
    b = move(b, "submit", owner)
    b = move(b, "review", admin)
    b = move(b, "decision", admin, {"decision": "APPROVE", "reason": "Réinscription pilote"})
    b = move(b, "student-link", admin, {"studentId": student["id"]}, method="PUT")
    assert move(b, "finalize", admin, expected=201, headers=key())["enrollmentId"] != result["enrollmentId"]
    assert request("GET", term, owner)["subjectIds"] == ["INF101", "INF102"]
    pending = new_application(c2, "REENROLLMENT", other)

    print("OK : guichet, correction, guichet lié, contrôle Student, finalisation concurrente, PDF, UE et réinscription.")
    print("Dossier navigateur de recette :", a["reference"])
    if fixture := os.environ.get("CAMPUS_FIXTURE_PATH"):
        path = Path(fixture)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
            json.dump({"email": owner_email, "password": owner_password, "reference": a["reference"],
                       "applicationId": a["id"], "documentId": original, "enrollmentId": result["enrollmentId"],
                       "approved": duplicate, "pendingId": pending["id"], "otherToken": other}, handle)


if __name__ == "__main__":
    main()
