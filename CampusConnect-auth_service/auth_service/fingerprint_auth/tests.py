from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.test import TestCase
from django.utils import timezone
from webauthn.helpers import bytes_to_base64url

from authentication.models import AuthEvent, FingerprintChallenge, FingerprintConsent, FingerprintCredential, User
from authentication.tests.helpers import api, bearer, enroll_fingerprint, full_student, login, register
from .webauthn_service import FingerprintError, WebAuthnService

RP = dict(rp_id='localhost', origin='http://localhost:8081')


class FingerprintServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='alice@example.com', password='Test12345!', first_name='A', last_name='B')
        self.other = User.objects.create_user(email='bob@example.com', password='Test12345!', first_name='B', last_name='C')
        self.service = WebAuthnService()
        self.binding = 'register'

    def register(self):
        self.service.consent(self.user)
        opts = self.service.registration_options(self.user, self.binding, **RP)
        with patch('fingerprint_auth.webauthn_service.verify_registration_response', return_value=SimpleNamespace(
                credential_id=b'credential-a', credential_public_key=b'test-public-key', sign_count=0)) as verify:
            credential = self.service.enroll(self.user, {'challengeId': opts['challengeId'], 'binding': self.binding, 'response': {}}, **RP)
            self.assertTrue(verify.call_args.kwargs['require_user_verification'])
            self.assertEqual(verify.call_args.kwargs['expected_rp_id'], 'localhost')
        return credential, opts

    def test_consent_required(self):
        with self.assertRaises(FingerprintError) as exc:
            self.service.registration_options(self.user, self.binding, **RP)
        self.assertEqual(exc.exception.code, 'CONSENT_REQUIRED')

    def test_rp_context_is_mandatory(self):
        self.service.consent(self.user)
        with self.assertRaises(FingerprintError) as exc:
            self.service.registration_options(self.user, self.binding)
        self.assertEqual(exc.exception.code, 'WEBAUTHN_CONTEXT_MISSING')

    def test_enroll_and_replay(self):
        credential, opts = self.register()
        self.assertEqual(credential.user, self.user)
        self.assertEqual(len(FingerprintChallenge.objects.get(pk=opts['challengeId']).challenge), 32)
        with self.assertRaises(FingerprintError) as exc:
            self.service.enroll(self.user, {'challengeId': opts['challengeId'], 'binding': self.binding, 'response': {}}, **RP)
        self.assertEqual(exc.exception.code, 'CHALLENGE_EXPIRED')

    def test_registering_account_may_enroll(self):
        self.user.status = 'REGISTERING'
        self.user.save()
        self.register()

    def test_rejected_account_cannot_enroll(self):
        self.user.status = 'REJECTED'
        self.user.save()
        with self.assertRaises(FingerprintError):
            self.service.consent(self.user)

    def test_expired_challenge(self):
        opts = self.service.login_options('login', **RP)
        FingerprintChallenge.objects.filter(pk=opts['challengeId']).update(expires_at=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(FingerprintError) as exc:
            self.service.authenticate({'challengeId': opts['challengeId'], 'binding': 'login', 'response': {}}, **RP)
        self.assertEqual(exc.exception.status, 410)

    def test_challenge_bound_to_binding(self):
        opts = self.service.login_options('login', **RP)
        with self.assertRaises(FingerprintError):
            self.service.authenticate({'challengeId': opts['challengeId'], 'binding': 'other', 'response': {}}, **RP)
        self.assertIsNone(FingerprintChallenge.objects.get(pk=opts['challengeId']).consumed_at)

    def test_login_updates_counter(self):
        credential, _ = self.register()
        opts = self.service.login_options('login', **RP)
        handle = FingerprintConsent.objects.get(user=self.user).handle.bytes
        response = SimpleNamespace(raw_id=b'credential-a', response=SimpleNamespace(user_handle=handle))
        with patch('fingerprint_auth.webauthn_service.parse_authentication_credential_json', return_value=response), \
                patch('fingerprint_auth.webauthn_service.verify_authentication_response', return_value=SimpleNamespace(new_sign_count=1)) as verify:
            result = self.service.authenticate({'challengeId': opts['challengeId'], 'binding': 'login', 'response': {}}, **RP)
            self.assertEqual(result['user_id'], str(self.user.pk))
            self.assertTrue(verify.call_args.kwargs['require_user_verification'])
        credential.refresh_from_db()
        self.assertEqual(credential.sign_count, 1)

    def test_wrong_user_handle(self):
        self.register()
        opts = self.service.login_options('login', **RP)
        response = SimpleNamespace(raw_id=b'credential-a', response=SimpleNamespace(user_handle=b'wrong'))
        with patch('fingerprint_auth.webauthn_service.parse_authentication_credential_json', return_value=response):
            with self.assertRaises(FingerprintError) as exc:
                self.service.authenticate({'challengeId': opts['challengeId'], 'binding': 'login', 'response': {}}, **RP)
        self.assertEqual(exc.exception.status, 401)

    def test_withdraw_and_ownership(self):
        credential, _ = self.register()
        with self.assertRaises(FingerprintError):
            self.service.revoke(self.other, credential.pk)
        self.service.withdraw_consent(self.user)
        self.assertFalse(FingerprintCredential.objects.filter(user=self.user).exists())
        self.assertFalse(FingerprintConsent.objects.filter(user=self.user).exists())

    def test_maximum_credentials(self):
        self.service.consent(self.user)
        for i in range(5):
            FingerprintCredential.objects.create(user=self.user, credential_id=bytes_to_base64url(bytes([i])), public_key=b'key')
        with self.assertRaises(FingerprintError) as exc:
            self.service.registration_options(self.user, self.binding, **RP)
        self.assertEqual(exc.exception.code, 'MAX_CREDENTIALS_REACHED')


@pytest.mark.django_db
class TestFingerprintApi:
    def test_enrollment_requires_a_token(self):
        assert api().post('/api/auth/register/fingerprint/options').status_code == 401

    def test_options_use_the_request_host_as_rp_id(self):
        client = api()
        reg = register(client)
        bearer(client, reg['registrationToken'])
        client.post('/api/auth/register/consent', {'kind': 'FINGERPRINT'}, format='json')
        opts = client.post('/api/auth/register/fingerprint/options', HTTP_HOST='abc-def.trycloudflare.com',
                           HTTP_X_FORWARDED_PROTO='https').json()
        assert opts['publicKey']['rp']['id'] == 'abc-def.trycloudflare.com'
        assert opts['publicKey']['authenticatorSelection']['userVerification'] == 'required'

    def test_fingerprint_login_issues_tokens_for_active_account(self):
        client, reg, _ = full_student()
        opts = client.post('/api/auth/webauthn/login/options').json()
        user = User.objects.get(email='alice@example.com')
        handle = FingerprintConsent.objects.get(user=user).handle.bytes
        cred = FingerprintCredential.objects.get(user=user)
        from webauthn.helpers import base64url_to_bytes
        parsed = SimpleNamespace(raw_id=base64url_to_bytes(cred.credential_id), response=SimpleNamespace(user_handle=handle))
        body = {'challengeId': opts['challengeId'], 'response': {'id': 'x', 'rawId': 'x', 'type': 'public-key', 'response': {}}}
        with patch('fingerprint_auth.webauthn_service.parse_authentication_credential_json', return_value=parsed), \
                patch('fingerprint_auth.webauthn_service.verify_authentication_response', return_value=SimpleNamespace(new_sign_count=1)):
            r = client.post('/api/auth/webauthn/login/verify', body, format='json')
        assert r.status_code == 200, r.content
        import jwt
        assert jwt.decode(r.json()['accessToken'], options={'verify_signature': False})['amr'] == ['webauthn']
        assert AuthEvent.objects.filter(event_type='PASSKEY_SUCCESS').exists()

    def test_registering_account_with_valid_proof_gets_account_not_active(self):
        client = api()
        reg = register(client)
        assert enroll_fingerprint(client, reg['registrationToken']).status_code == 200
        client.credentials()
        opts = client.post('/api/auth/webauthn/login/options').json()
        user = User.objects.get(email='alice@example.com')
        from webauthn.helpers import base64url_to_bytes
        cred = FingerprintCredential.objects.get(user=user)
        parsed = SimpleNamespace(raw_id=base64url_to_bytes(cred.credential_id),
                                 response=SimpleNamespace(user_handle=FingerprintConsent.objects.get(user=user).handle.bytes))
        body = {'challengeId': opts['challengeId'], 'response': {'id': 'x', 'rawId': 'x', 'type': 'public-key', 'response': {}}}
        with patch('fingerprint_auth.webauthn_service.parse_authentication_credential_json', return_value=parsed), \
                patch('fingerprint_auth.webauthn_service.verify_authentication_response', return_value=SimpleNamespace(new_sign_count=1)):
            r = client.post('/api/auth/webauthn/login/verify', body, format='json')
        assert r.status_code == 403 and r.json()['code'] == 'ACCOUNT_NOT_ACTIVE'

    def test_invalid_proof_is_401(self):
        client, _, _ = full_student()
        opts = client.post('/api/auth/webauthn/login/options').json()
        body = {'challengeId': opts['challengeId'], 'response': {'id': 'x', 'rawId': 'x', 'type': 'public-key', 'response': {'bad': 1}}}
        r = client.post('/api/auth/webauthn/login/verify', body, format='json')
        assert r.status_code == 401

    def test_list_and_revoke_credentials(self):
        client, _, _ = full_student()
        bearer(client, login(client, 'alice@example.com').json()['accessToken'])
        creds = client.get('/api/auth/webauthn/credentials').json()['credentials']
        assert len(creds) == 1
        assert client.delete(f"/api/auth/webauthn/credentials/{creds[0]['id']}").status_code == 204
        assert client.get('/api/auth/webauthn/credentials').json()['credentials'] == []
