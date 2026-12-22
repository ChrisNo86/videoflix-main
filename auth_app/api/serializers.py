"""Serializers for registration, login and password reset."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

GENERIC_ERROR = "Please check your input and try again."


class RegistrationSerializer(serializers.Serializer):
    """Validate registration data and create an inactive user."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    confirmed_password = serializers.CharField(write_only=True)

    def validate_email(self, value):
        """Reject e-mail addresses that are already registered."""
        if get_user_model().objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(GENERIC_ERROR)
        return value.lower()

    def validate(self, attrs):
        """Ensure both passwords match and meet the password rules."""
        if attrs["password"] != attrs["confirmed_password"]:
            raise serializers.ValidationError(GENERIC_ERROR)
        validate_password(attrs["password"])
        return attrs

    def create(self, validated_data):
        """Create the user inactive until the email address is confirmed."""
        email = validated_data["email"]
        return get_user_model().objects.create_user(
            username=email, email=email, password=validated_data["password"], is_active=False
        )


class LoginSerializer(serializers.Serializer):
    """Authenticate an active user by email and password."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        """Return the user in attrs or raise a generic error."""
        user = authenticate(username=attrs["email"].lower(), password=attrs["password"])
        if user is None:
            raise serializers.ValidationError(GENERIC_ERROR)
        attrs["user"] = user
        return attrs


class PasswordResetSerializer(serializers.Serializer):
    """Validate the email address for a password reset request."""

    email = serializers.EmailField()


class PasswordConfirmSerializer(serializers.Serializer):
    """Validate a new password and its confirmation."""

    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        """Ensure both passwords match and meet the password rules."""
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError("Passwords do not match.")
        validate_password(attrs["new_password"])
        return attrs
