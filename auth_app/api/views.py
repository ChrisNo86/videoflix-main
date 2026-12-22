"""API views for registration, activation, login, logout and password reset."""

import django_rq
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from auth_app.api.serializers import (
    GENERIC_ERROR,
    LoginSerializer,
    PasswordConfirmSerializer,
    PasswordResetSerializer,
    RegistrationSerializer,
)
from auth_app.tasks import send_activation_email, send_password_reset_email
from auth_app.tokens import account_activation_token
from auth_app.utils import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    blacklist_refresh_token,
    delete_auth_cookies,
    get_user_from_uidb64,
    set_auth_cookie,
    set_auth_cookies,
)

MISSING_REFRESH = {"detail": "Refresh token missing."}


class PublicAPIView(APIView):
    """Base view for public endpoints that ignore existing auth cookies."""

    authentication_classes = []
    permission_classes = [AllowAny]


class RegistrationView(PublicAPIView):
    """Register an inactive user and send the activation email."""

    def post(self, request):
        """Create the user and queue the activation email."""
        serializer = RegistrationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"detail": GENERIC_ERROR}, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.save()
        token = account_activation_token.make_token(user)
        django_rq.enqueue(send_activation_email, user.id, token)
        payload = {"user": {"id": user.id, "email": user.email}, "token": token}
        return Response(payload, status=status.HTTP_201_CREATED)


class ActivationView(PublicAPIView):
    """Activate a user account with the token from the activation email."""

    def get(self, request, uidb64, token):
        """Set the user active if the token is valid."""
        user = get_user_from_uidb64(uidb64)
        if user is None or not account_activation_token.check_token(user, token):
            return Response({"message": "Activation failed."}, status=status.HTTP_400_BAD_REQUEST)
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response({"message": "Account successfully activated."}, status=status.HTTP_200_OK)


class LoginView(PublicAPIView):
    """Authenticate an active user and set JWT cookies."""

    def post(self, request):
        """Validate credentials; issue exactly one refresh token only on success."""
        self.invalidate_previous_session(request)
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            response = Response({"detail": GENERIC_ERROR}, status=status.HTTP_400_BAD_REQUEST)
            delete_auth_cookies(response)
            return response
        user = serializer.validated_data["user"]
        payload = {"detail": "Login successful", "user": {"id": user.id, "username": user.email}}
        response = Response(payload, status=status.HTTP_200_OK)
        set_auth_cookies(response, RefreshToken.for_user(user))
        return response

    @staticmethod
    def invalidate_previous_session(request):
        """Blacklist a refresh token left over from an earlier login."""
        old_refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if old_refresh_token:
            blacklist_refresh_token(old_refresh_token)


class LogoutView(PublicAPIView):
    """Blacklist the refresh token and delete all auth cookies."""

    def post(self, request):
        """Invalidate the refresh token from the cookie and clear cookies."""
        refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if not refresh_token:
            return Response(MISSING_REFRESH, status=status.HTTP_400_BAD_REQUEST)
        blacklist_refresh_token(refresh_token)
        detail = "Logout successful! All tokens will be deleted. Refresh token is now invalid."
        response = Response({"detail": detail}, status=status.HTTP_200_OK)
        delete_auth_cookies(response)
        return response


class CookieTokenRefreshView(PublicAPIView):
    """Issue a new access token cookie from the refresh token cookie."""

    def post(self, request):
        """Validate the refresh cookie and set a new access cookie."""
        refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if not refresh_token:
            return Response(MISSING_REFRESH, status=status.HTTP_400_BAD_REQUEST)
        serializer = TokenRefreshSerializer(data={"refresh": refresh_token})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError:
            detail = {"detail": "Invalid refresh token."}
            return Response(detail, status=status.HTTP_401_UNAUTHORIZED)
        access_token = serializer.validated_data["access"]
        response = Response({"detail": "Token refreshed", "access": access_token})
        set_auth_cookie(response, ACCESS_COOKIE_NAME, access_token)
        return response


class PasswordResetView(PublicAPIView):
    """Send a password reset email without revealing if the account exists."""

    def post(self, request):
        """Queue the reset email if an active user has this address."""
        serializer = PasswordResetSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"detail": GENERIC_ERROR}, status=status.HTTP_400_BAD_REQUEST)
        email = serializer.validated_data["email"]
        user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        if user is not None:
            django_rq.enqueue(send_password_reset_email, user.id)
        detail = "An email has been sent to reset your password."
        return Response({"detail": detail}, status=status.HTTP_200_OK)


class PasswordConfirmView(PublicAPIView):
    """Set a new password using the token from the reset email."""

    def post(self, request, uidb64, token):
        """Validate the token and store the new password."""
        user = get_user_from_uidb64(uidb64)
        if user is None or not default_token_generator.check_token(user, token):
            detail = {"detail": "Invalid or expired link."}
            return Response(detail, status=status.HTTP_400_BAD_REQUEST)
        serializer = PasswordConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        detail = "Your Password has been successfully reset."
        return Response({"detail": detail}, status=status.HTTP_200_OK)
