import re

from rest_framework import serializers

from authentication.domain.enums import Role

PHONE_RE = re.compile(r"^\+?[0-9][0-9 ]{7,18}$")


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=128, write_only=True, trim_whitespace=False)
    firstName = serializers.CharField(max_length=100, source="first_name")
    lastName = serializers.CharField(max_length=100, source="last_name")
    phone = serializers.CharField(max_length=20)
    requestedRole = serializers.ChoiceField(choices=[r.value for r in Role], source="requested_role")

    def validate_password(self, value):
        if len(value) < 8 or not re.search(r"[A-Z]", value) or not re.search(r"[0-9]", value):
            raise serializers.ValidationError("Au moins 8 caractères, une majuscule et un chiffre.")
        return value

    def validate_phone(self, value):
        if not PHONE_RE.match(value):
            raise serializers.ValidationError("Numéro de téléphone invalide.")
        return value.strip()


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class ResumeSerializer(LoginSerializer):
    pass


class RefreshSerializer(serializers.Serializer):
    refreshToken = serializers.CharField(max_length=200)


class ConsentSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["FINGERPRINT", "FACE"])
    accepted = serializers.BooleanField(default=True)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200)


class ApproveSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[r.value for r in Role], required=False)


class RoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[r.value for r in Role])


def user_json(user):
    return {
        "id": str(user.id), "email": user.email, "phone": user.phone, "firstName": user.first_name,
        "lastName": user.last_name, "role": user.role, "requestedRole": user.requested_role,
        "status": user.status, "matricule": user.matricule, "createdAt": user.created_at,
    }


def token_json(pair):
    return {"accessToken": pair.access_token, "refreshToken": pair.refresh_token,
            "tokenType": pair.token_type, "expiresIn": pair.expires_in}


def qr_json(info):
    return {"url": info.url, "imageDataUri": info.image_data_uri, "status": info.status, "createdAt": info.created_at}
