"""Helpers for auth cookies, user lookup by token and frontend links."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

ACCESS_COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"
ACTIVATION_PAGE = "pages/auth/activate.html"
PASSWORD_RESET_PAGE = "pages/auth/confirm_password.html"


def set_auth_cookie(response, name, value):
    """Attach a single HTTP-only auth cookie to the response."""
    response.set_cookie(
        key=name,
        value=value,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def set_auth_cookies(response, refresh_token):
    """Attach access and refresh cookies created from a refresh token."""
    set_auth_cookie(response, ACCESS_COOKIE_NAME, str(refresh_token.access_token))
    set_auth_cookie(response, REFRESH_COOKIE_NAME, str(refresh_token))


def delete_auth_cookies(response):
    """Remove both auth cookies from the client."""
    for cookie_name in (ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME):
        response.delete_cookie(cookie_name, samesite=settings.AUTH_COOKIE_SAMESITE)


def blacklist_refresh_token(raw_refresh_token):
    """Blacklist a refresh token; return False if it was invalid."""
    try:
        RefreshToken(raw_refresh_token).blacklist()
    except TokenError:
        return False
    return True


def encode_user_id(user):
    """Return the base64 encoded primary key of a user."""
    return urlsafe_base64_encode(force_bytes(user.pk))


def get_user_from_uidb64(uidb64):
    """Return the user for a base64 encoded id or None if it is invalid."""
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        return get_user_model().objects.get(pk=user_id)
    except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist):
        return None


def build_frontend_link(page, user, token):
    """Build a frontend URL carrying uid and token as query parameters."""
    uid = encode_user_id(user)
    return f"{settings.FRONTEND_URL}/{page}?uid={uid}&token={token}"
