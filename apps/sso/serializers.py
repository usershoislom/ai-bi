from rest_framework import serializers


class TokenExchangeSerializer(serializers.Serializer):
    """POST /api/auth/token/ body — what the SPA sends after the OneID redirect."""

    code = serializers.CharField(max_length=2000)
    code_verifier = serializers.CharField(max_length=256)
    redirect_uri = serializers.CharField(max_length=500)


class RefreshSerializer(serializers.Serializer):
    """
    POST /api/auth/refresh/ body.

    The frontend sends `refresh_token`; SimpleJWT-style clients send `refresh`.
    Accept either and normalise to `.token`.
    """

    refresh_token = serializers.CharField(required=False, allow_blank=True)
    refresh = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        token = attrs.get("refresh_token") or attrs.get("refresh")
        if not token:
            raise serializers.ValidationError("refresh_token is required.")
        attrs["token"] = token
        return attrs


class LogoutSerializer(serializers.Serializer):
    """POST /api/auth/logout/ body."""

    refresh_token = serializers.CharField(required=False, allow_blank=True)
    refresh = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        attrs["token"] = (
            attrs.get("refresh_token") or attrs.get("refresh") or ""
        )
        return attrs


class UserSerializer(serializers.Serializer):
    """Authenticated user profile returned by /api/auth/me/ and token exchange."""

    id = serializers.IntegerField()
    username = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    email = serializers.EmailField(allow_blank=True)
    middle_name = serializers.CharField(allow_blank=True)
    full_name = serializers.CharField(allow_blank=True)
    gender = serializers.CharField(allow_blank=True)
    identifier_value = serializers.CharField(allow_blank=True)
