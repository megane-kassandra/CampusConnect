from cryptography.fernet import Fernet


class BiometricCrypto:
    """Chiffrement des gabarits biométriques (Fernet, clé BIOMETRIC_KEY)."""

    def __init__(self, key):
        self._fernet = Fernet(key if isinstance(key, bytes) else key.encode())

    def encrypt(self, data: bytes) -> bytes:
        return self._fernet.encrypt(data)

    def decrypt(self, data: bytes) -> bytes:
        return self._fernet.decrypt(bytes(data))
