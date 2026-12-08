from enum import Enum


class AuthMethod(str, Enum):
    PASSWORD = "PASSWORD"
    FACE = "FACE"
    FINGERPRINT = "FINGERPRINT"


class RegistrationStep(str, Enum):
    IDENTITY = "IDENTITY"
    FINGERPRINT = "FINGERPRINT"
    FACE = "FACE"


class UserStatus(str, Enum):
    REGISTERING = "REGISTERING"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"


class Role(str, Enum):
    STUDENT = "STUDENT"
    LECTURER = "LECTURER"
    ADMIN = "ADMIN"


def choices(enum_cls):
    return [(m.value, m.value) for m in enum_cls]
