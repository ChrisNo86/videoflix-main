"""Cookie based JWT authentication for the Videoflix API."""

from rest_framework_simplejwt.authentication import JWTAuthentication

from auth_app.utils import ACCESS_COOKIE_NAME


class CookieJWTAuthentication(JWTAuthentication):
    """Authenticate requests with the JWT stored in the HTTP-only access cookie."""

    def authenticate(self, request):
        """Return (user, token) if a valid access cookie is present, else None."""
        raw_token = request.COOKIES.get(ACCESS_COOKIE_NAME)
        if raw_token is None:
            return None
        validated_token = self.get_validated_token(raw_token)
        return self.get_user(validated_token), validated_token
