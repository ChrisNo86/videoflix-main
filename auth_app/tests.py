"""Tests for registration, activation, login, logout, refresh and password reset."""

import re

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

PASSWORD = "Secret12345"
SYNC_QUEUES = {"default": {**settings.RQ_QUEUES["default"], "ASYNC": False}}
SYNC_RQ = {"COMMIT_MODE": "auto"}
LINK_PATTERN = re.compile(r"uid=([^&\s\"]+)&token=([^\s\"&<]+)")


def extract_link_params(email_message):
    """Return uid and token from the link inside an email."""
    return LINK_PATTERN.search(email_message.body).groups()


@override_settings(RQ_QUEUES=SYNC_QUEUES, RQ=SYNC_RQ)
class RegistrationTests(APITestCase):
    """Tests for registration and account activation."""

    def register(self, email="new@example.com", confirmed=PASSWORD):
        """Send a registration request."""
        payload = {"email": email, "password": PASSWORD, "confirmed_password": confirmed}
        return self.client.post(reverse("register"), payload, format="json")

    def test_register_creates_inactive_user_and_sends_email(self):
        """Registration returns 201, keeps the user inactive and sends a mail."""
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["user"]["email"], "new@example.com")
        self.assertFalse(User.objects.get(email="new@example.com").is_active)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("activate.html?uid=", mail.outbox[0].body)

    def test_activation_email_contains_html_and_logo(self):
        """The activation email has an HTML part and the inline logo."""
        self.register()
        message = mail.outbox[0]
        self.assertEqual(message.alternatives[0][1], "text/html")
        self.assertIn("Activate account", message.alternatives[0][0])
        self.assertEqual(len(message.attachments), 1)

    def test_duplicate_email_returns_generic_error(self):
        """An already used email returns 400 with a generic message."""
        self.register()
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data, {"detail": "Please check your input and try again."})

    def test_password_mismatch_returns_400(self):
        """Different passwords are rejected."""
        response = self.register(confirmed="Other12345")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_activation_link_activates_user_once(self):
        """The activation link activates the account and works only once."""
        self.register()
        uid, token = extract_link_params(mail.outbox[0])
        url = reverse("activate", args=[uid, token])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        self.assertTrue(User.objects.get(email="new@example.com").is_active)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_activation_link_returns_400(self):
        """A manipulated activation link fails."""
        response = self.client.get(reverse("activate", args=["MQ", "invalid-token"]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(RQ_QUEUES=SYNC_QUEUES, RQ=SYNC_RQ)
class LoginLogoutTests(APITestCase):
    """Tests for login, logout and token refresh."""

    def setUp(self):
        """Create an active user."""
        User.objects.create_user("user@example.com", "user@example.com", PASSWORD)

    def login(self, password=PASSWORD):
        """Log in the test user."""
        payload = {"email": "user@example.com", "password": password}
        return self.client.post(reverse("login"), payload, format="json")

    def test_login_sets_http_only_cookies(self):
        """A valid login returns the user and sets both HTTP-only cookies."""
        response = self.login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["username"], "user@example.com")
        self.assertTrue(response.cookies["access_token"]["httponly"])
        self.assertTrue(response.cookies["refresh_token"]["httponly"])

    def test_login_with_wrong_password_returns_generic_error(self):
        """Wrong credentials return a generic 400 error."""
        response = self.login(password="wrong")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data, {"detail": "Please check your input and try again."})

    def test_wrong_password_creates_no_refresh_token(self):
        """A failed login issues no refresh token and sets no auth cookies."""
        response = self.login(password="wrong")
        self.assertEqual(OutstandingToken.objects.count(), 0)
        self.assertEqual(response.cookies["refresh_token"].value, "")

    def test_login_creates_exactly_one_refresh_token(self):
        """A successful login issues exactly one refresh token."""
        self.login()
        self.assertEqual(OutstandingToken.objects.count(), 1)

    def test_new_login_invalidates_previous_refresh_token(self):
        """Logging in again blacklists the refresh token of the old session."""
        old_refresh = self.login().cookies["refresh_token"].value
        self.login()
        self.assertEqual(BlacklistedToken.objects.count(), 1)
        self.client.cookies["refresh_token"] = old_refresh
        self.assertEqual(self.client.post(reverse("token-refresh")).status_code, 401)

    def test_failed_login_invalidates_previous_refresh_token(self):
        """A failed login ends the previous session instead of keeping its token."""
        old_refresh = self.login().cookies["refresh_token"].value
        self.login(password="wrong")
        self.assertEqual(OutstandingToken.objects.count(), 1)
        self.client.cookies["refresh_token"] = old_refresh
        self.assertEqual(self.client.post(reverse("token-refresh")).status_code, 401)

    def test_inactive_user_cannot_log_in(self):
        """Inactive users get the same generic error."""
        User.objects.filter(email="user@example.com").update(is_active=False)
        self.assertEqual(self.login().status_code, status.HTTP_400_BAD_REQUEST)

    def test_refresh_sets_new_access_cookie(self):
        """The refresh endpoint issues a new access cookie."""
        self.login()
        response = self.client.post(reverse("token-refresh"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", response.cookies)

    def test_refresh_without_cookie_returns_400(self):
        """A missing refresh cookie returns 400."""
        self.assertEqual(self.client.post(reverse("token-refresh")).status_code, 400)

    def test_logout_blacklists_refresh_token(self):
        """After logout the old refresh token is rejected with 401."""
        old_refresh = self.login().cookies["refresh_token"].value
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.cookies["refresh_token"] = old_refresh
        self.assertEqual(self.client.post(reverse("token-refresh")).status_code, 401)

    def test_logout_without_refresh_cookie_returns_400(self):
        """Logout without refresh cookie returns 400."""
        self.assertEqual(self.client.post(reverse("logout")).status_code, 400)


@override_settings(RQ_QUEUES=SYNC_QUEUES, RQ=SYNC_RQ)
class PasswordResetTests(APITestCase):
    """Tests for the password reset flow."""

    def setUp(self):
        """Create an active user."""
        User.objects.create_user("user@example.com", "user@example.com", PASSWORD)

    def request_reset(self, email):
        """Request a password reset email."""
        return self.client.post(reverse("password-reset"), {"email": email}, format="json")

    def confirm(self, uid, token, password="NewSecret123"):
        """Confirm the new password."""
        payload = {"new_password": password, "confirm_password": password}
        url = reverse("password-confirm", args=[uid, token])
        return self.client.post(url, payload, format="json")

    def test_unknown_email_gets_same_response_without_mail(self):
        """Unknown addresses get the same 200 response but no email."""
        response = self.request_reset("unknown@example.com")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_full_reset_flow(self):
        """The reset link sets a new password which then works for login."""
        self.request_reset("user@example.com")
        self.assertIn("confirm_password.html?uid=", mail.outbox[0].body)
        uid, token = extract_link_params(mail.outbox[0])
        self.assertEqual(self.confirm(uid, token).status_code, status.HTTP_200_OK)
        payload = {"email": "user@example.com", "password": "NewSecret123"}
        response = self.client.post(reverse("login"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_reset_link_works_only_once(self):
        """A used reset link is rejected."""
        self.request_reset("user@example.com")
        uid, token = extract_link_params(mail.outbox[0])
        self.confirm(uid, token)
        self.assertEqual(self.confirm(uid, token).status_code, status.HTTP_400_BAD_REQUEST)

    def test_mismatching_passwords_return_400(self):
        """Different new passwords are rejected."""
        self.request_reset("user@example.com")
        uid, token = extract_link_params(mail.outbox[0])
        payload = {"new_password": "NewSecret123", "confirm_password": "Other12345"}
        url = reverse("password-confirm", args=[uid, token])
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 400)
