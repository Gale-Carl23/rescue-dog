from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """Token that becomes invalid once the email is verified or the email changes.

    Unlike the password-reset generator it does not depend on last_login, so
    logging in before clicking the link does not break it.
    """

    key_salt = "accounts.tokens.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.email}{user.email_verified}{timestamp}"


email_verification_token = EmailVerificationTokenGenerator()
password_reset_token = default_token_generator


def encode_uid(user) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))


def decode_uid(uidb64: str):
    from .models import User

    try:
        pk = force_str(urlsafe_base64_decode(uidb64))
        return User.objects.get(pk=pk)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None


def send_verification_email(user) -> None:
    link = (
        f"{settings.FRONTEND_URL}/verify-email"
        f"?uid={encode_uid(user)}&token={email_verification_token.make_token(user)}"
    )
    send_mail(
        subject="Verify your Rescue Dog account",
        message=(
            f"Hi {user.first_name or 'there'},\n\n"
            f"Confirm your email address to start reporting dogs that need help:\n{link}\n\n"
            "If you didn't create this account, you can ignore this email."
        ),
        from_email=None,
        recipient_list=[user.email],
    )


def send_password_reset_email(user) -> None:
    link = (
        f"{settings.FRONTEND_URL}/reset-password"
        f"?uid={encode_uid(user)}&token={password_reset_token.make_token(user)}"
    )
    send_mail(
        subject="Reset your Rescue Dog password",
        message=(
            "Someone asked to reset the password for this account.\n\n"
            f"Set a new password here:\n{link}\n\n"
            "If it wasn't you, ignore this email; your password stays the same."
        ),
        from_email=None,
        recipient_list=[user.email],
    )
