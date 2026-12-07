from types import SimpleNamespace

import pytest

from authentication.domain.enums import RegistrationStep, Role
from authentication.domain.exceptions import InvalidQRTokenError
from authentication.domain.policy import RegistrationPolicy
from authentication.services.qr_token import QRTokenCodec

KEY = b"k" * 32


def test_qr_roundtrip_and_format():
    codec = QRTokenCodec(KEY)
    token = codec.encode("abcd1234")
    assert token.startswith("v1.abcd1234.")
    assert codec.decode(token) == "abcd1234"


@pytest.mark.parametrize("mutate", [lambda t: t[:-2] + "xx", lambda t: t.replace("v1.", "v2.", 1), lambda t: "garbage", lambda t: t + ".extra"])
def test_qr_rejects_tampered_tokens(mutate):
    codec = QRTokenCodec(KEY)
    with pytest.raises(InvalidQRTokenError):
        codec.decode(mutate(codec.encode("abcd1234")))


def test_qr_rejects_other_key():
    token = QRTokenCodec(KEY).encode("abcd")
    with pytest.raises(InvalidQRTokenError):
        QRTokenCodec(b"z" * 32).decode(token)


def test_qr_short_key_refused():
    with pytest.raises(ValueError):
        QRTokenCodec(b"short")


def test_policy_missing_steps_and_approval():
    policy = RegistrationPolicy(frozenset({RegistrationStep.FINGERPRINT, RegistrationStep.FACE}), 24, frozenset({Role.LECTURER, Role.ADMIN}))
    progress = SimpleNamespace(fingerprint_done_at=None, face_done_at="x")
    assert policy.missing_steps(progress) == [RegistrationStep.FINGERPRINT]
    assert policy.needs_approval(Role.ADMIN) and not policy.needs_approval(Role.STUDENT)
    empty = RegistrationPolicy(frozenset(), 24, frozenset())
    assert empty.missing_steps(progress) == []
