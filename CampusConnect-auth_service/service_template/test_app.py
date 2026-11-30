import time

import jwt
import pytest

import os
os.environ["JWT_SECRET"] = "x" * 40
from app import app  # noqa: E402

SECRET = "x" * 40


def token(**over):
    now = int(time.time())
    claims = {"sub": "1", "email": "a@b.cd", "role": "STUDENT", "matricule": "CC202600001", "amr": ["pwd"],
              "jti": "j", "iat": now, "exp": now + 60, "iss": "campusconnect-auth"}
    claims.update(over)
    return jwt.encode(claims, SECRET, algorithm="HS256")


@pytest.fixture
def client():
    return app.test_client()


def call(client, path, tok=None):
    return client.get(path, headers={"Authorization": f"Bearer {tok}"} if tok else {})


def test_public_health(client):
    assert call(client, "/health").json == {"status": "UP"}


def test_valid_token_and_roles(client):
    assert call(client, "/api/courses/ping", token()).status_code == 200
    assert call(client, "/api/courses/admin-only", token()).status_code == 403
    assert call(client, "/api/courses/admin-only", token(role="LECTURER")).status_code == 200


@pytest.mark.parametrize("bad", [None, "garbage", token(exp=1), token(iss="evil"),
                                 jwt.encode({"sub": "1", "scope": "registration", "aud": "campusconnect-registration",
                                             "iat": 1, "exp": 4102444800, "iss": "campusconnect-auth"}, SECRET, algorithm="HS256"),
                                 jwt.encode({"sub": "1", "iat": 1, "exp": 4102444800, "iss": "campusconnect-auth"}, "y" * 40, algorithm="HS256")])
def test_rejected_tokens(client, bad):
    assert call(client, "/api/courses/ping", bad).status_code == 401
