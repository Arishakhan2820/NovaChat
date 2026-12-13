"""Email-provider abstraction for transactional mail."""

from email.message import EmailMessage
from smtplib import SMTP

from app.config import Settings, get_settings
from app.exceptions import EmailDeliveryError


class EmailProvider:
    def send_password_reset(self, recipient: str, reset_url: str) -> None:
        raise NotImplementedError


class ConsoleEmailProvider(EmailProvider):
    """Development fallback. Deliberately does not print the reset URL/token."""

    def send_password_reset(self, recipient: str, reset_url: str) -> None:
        del recipient, reset_url


class SmtpEmailProvider(EmailProvider):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_password_reset(self, recipient: str, reset_url: str) -> None:
        message = EmailMessage()
        message["Subject"] = "Reset your NovaChat password"
        message["From"] = self.settings.email_from
        message["To"] = recipient
        message.set_content(
            "A NovaChat password reset was requested.\n\n"
            f"Open this link within {self.settings.password_reset_expire_minutes} minutes:\n"
            f"{reset_url}\n\n"
            "If you did not request this, you can ignore this email."
        )

        try:
            with SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=15) as smtp:
                if self.settings.smtp_use_tls:
                    smtp.starttls()
                if self.settings.smtp_username:
                    smtp.login(self.settings.smtp_username, self.settings.smtp_password)
                smtp.send_message(message)
        except Exception as exc:
            raise EmailDeliveryError() from exc


def get_email_provider() -> EmailProvider:
    settings = get_settings()
    if settings.email_provider == "smtp":
        if not settings.smtp_host:
            raise EmailDeliveryError()
        return SmtpEmailProvider(settings)
    return ConsoleEmailProvider()
