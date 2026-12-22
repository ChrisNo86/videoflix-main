"""Background jobs (Django RQ) that send account related emails."""

from email.mime.image import MIMEImage
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from auth_app.utils import ACTIVATION_PAGE, PASSWORD_RESET_PAGE, build_frontend_link

LOGO_PATH = Path(__file__).resolve().parent / "assets" / "logo.png"
LOGO_CONTENT_ID = "videoflix_logo"


def build_logo_attachment():
    """Return the Videoflix logo as an inline image for HTML emails."""
    logo = MIMEImage(LOGO_PATH.read_bytes(), _subtype="png")
    logo.add_header("Content-ID", f"<{LOGO_CONTENT_ID}>")
    logo.add_header("Content-Disposition", "inline", filename="logo.png")
    return logo


def send_template_email(recipient, subject, template_name, context):
    """Render text and HTML templates and send them as one email."""
    text_body = render_to_string(f"emails/{template_name}.txt", context)
    html_body = render_to_string(f"emails/{template_name}.html", context)
    message = EmailMultiAlternatives(
        subject, text_body, settings.DEFAULT_FROM_EMAIL, [recipient]
    )
    message.attach_alternative(html_body, "text/html")
    message.mixed_subtype = "related"
    message.attach(build_logo_attachment())
    message.send()


def send_activation_email(user_id, token):
    """Send the account activation email to a newly registered user."""
    user = get_user_model().objects.get(pk=user_id)
    context = {
        "user_name": user.email,
        "action_url": build_frontend_link(ACTIVATION_PAGE, user, token),
    }
    send_template_email(user.email, "Confirm your email", "activation_email", context)


def send_password_reset_email(user_id):
    """Send the password reset email with a link to the frontend."""
    user = get_user_model().objects.get(pk=user_id)
    token = default_token_generator.make_token(user)
    context = {"action_url": build_frontend_link(PASSWORD_RESET_PAGE, user, token)}
    send_template_email(user.email, "Reset your Password", "password_reset_email", context)
