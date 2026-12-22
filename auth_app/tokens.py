"""Token generator for single use account activation links."""

from django.contrib.auth.tokens import PasswordResetTokenGenerator


class AccountActivationTokenGenerator(PasswordResetTokenGenerator):
    """Activation token that becomes invalid once the account is active."""

    def _make_hash_value(self, user, timestamp):
        """Include the activation state so the token works only once."""
        return f"{user.pk}{timestamp}{user.is_active}"


account_activation_token = AccountActivationTokenGenerator()
