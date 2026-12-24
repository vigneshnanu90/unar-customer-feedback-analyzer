"""Outgoing email: a small provider interface with three implementations.

- `disabled` (default): sending raises EmailDisabled. Nothing ever leaves the server.
- `capture`: writes each message as an .eml file (and the HTML body alongside) to UNAR_EMAIL_CAPTURE_DIR. For local
  previews and tests; never sends.
- `smtp`: sends through the configured server with STARTTLS or implicit TLS and a timeout. Credentials come from
  settings only and never appear in logs, responses or stored errors: failures are reduced to short error codes.

Header safety: recipients are validated strictly (one address, no CR/LF, no display name) and subjects are built by
the application from fixed text and dates, then checked again; the standard library refuses header line breaks.
"""

import os
import re
import smtplib
import ssl
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path

from app.config import Settings, get_settings
from app.models import utcnow

PROVIDERS = ("disabled", "capture", "smtp")
# Deliberately strict: plain addr-spec, ASCII, no quotes, no comments, no display names.
ADDRESS = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                     r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")


class EmailDisabled(RuntimeError):
    """Raised when email is not configured. Nothing was sent."""


class EmailSendError(RuntimeError):
    """Sending failed. `code` is safe to store and show; `transient` says whether a retry may help."""

    def __init__(self, code: str, transient: bool) -> None:
        super().__init__(code)
        self.code = code
        self.transient = transient


def valid_address(value: str) -> bool:
    return len(value) <= 254 and "\r" not in value and "\n" not in value and bool(ADDRESS.fullmatch(value))


def normalize_address(value: str) -> str:
    local, _, domain = value.strip().rpartition("@")
    return f"{local}@{domain.lower()}"


def safe_header(value: str) -> str:
    if any(ch in value for ch in "\r\n\x00") or len(value) > 200:
        raise ValueError("unsafe header value")
    return value


@dataclass
class Outgoing:
    to: str
    subject: str
    text: str
    html: str | None = None
    attachments: list[tuple[str, str, bytes]] = field(default_factory=list)  # (filename, mime type, data)


def build_message(out: Outgoing, sender: str) -> EmailMessage:
    if not valid_address(out.to):
        raise ValueError("invalid recipient")
    msg = EmailMessage()
    msg["From"] = safe_header(sender)
    msg["To"] = safe_header(out.to)
    msg["Subject"] = safe_header(out.subject)
    msg["Date"] = format_datetime(utcnow())
    msg["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2] or "unar.local")
    msg["Auto-Submitted"] = "auto-generated"  # RFC 3834: tells mail systems not to auto-reply
    msg.set_content(out.text)
    if out.html:
        msg.add_alternative(out.html, subtype="html")
    for filename, mime, data in out.attachments:
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=safe_header(filename))
    return msg


class EmailProvider:
    name = "disabled"

    def send(self, out: Outgoing) -> str:  # returns a message id
        raise EmailDisabled("email is disabled")


class CaptureProvider(EmailProvider):
    name = "capture"

    def __init__(self, directory: Path, sender: str) -> None:
        self.directory = directory
        self.sender = sender

    def send(self, out: Outgoing) -> str:
        msg = build_message(out, self.sender)
        self.directory.mkdir(parents=True, exist_ok=True)
        # Microseconds keep files in capture order when several messages are written within one second.
        stem = f"{utcnow():%Y%m%dT%H%M%S.%f}-{uuid.uuid4().hex[:8]}"
        (self.directory / f"{stem}.eml").write_bytes(bytes(msg))
        if out.html:
            (self.directory / f"{stem}.html").write_text(out.html, encoding="utf-8")
        return str(msg["Message-ID"])


class SmtpProvider(EmailProvider):
    name = "smtp"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, out: Outgoing) -> str:
        s = self.settings
        msg = build_message(out, s.email_from)
        password = s.smtp_password.get_secret_value() if s.smtp_password else ""
        context = ssl.create_default_context()
        try:
            if s.smtp_security == "ssl":
                server: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds,
                                                        context=context)
            else:
                server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
            with server:
                if s.smtp_security != "ssl":
                    server.starttls(context=context)
                if s.smtp_username:
                    server.login(s.smtp_username, password)
                refused = server.send_message(msg)
            if refused:
                raise EmailSendError("recipient_rejected", transient=False)
        except EmailSendError:
            raise
        except smtplib.SMTPAuthenticationError:
            raise EmailSendError("auth_failed", transient=False) from None
        except smtplib.SMTPRecipientsRefused:
            raise EmailSendError("recipient_rejected", transient=False) from None
        except smtplib.SMTPResponseException as exc:  # 4xx is temporary, 5xx permanent
            raise EmailSendError("smtp_temporary" if 400 <= exc.smtp_code < 500 else "smtp_rejected",
                                 transient=400 <= exc.smtp_code < 500) from None
        except TimeoutError:
            raise EmailSendError("timeout", transient=True) from None
        except (smtplib.SMTPException, OSError, ssl.SSLError):
            raise EmailSendError("connection_failed", transient=True) from None
        return str(msg["Message-ID"])


def capture_dir_writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    return os.access(directory, os.W_OK | os.X_OK)


def configuration_problems(settings: Settings) -> list[str]:
    """Why the configured provider cannot send (names of settings only, never their values)."""
    if settings.email_provider not in PROVIDERS:
        return [f"UNAR_EMAIL_PROVIDER must be one of {', '.join(PROVIDERS)}"]
    if settings.email_provider == "disabled":
        return ["UNAR_EMAIL_PROVIDER is disabled"]
    problems = []
    if not valid_address(settings.email_from):
        problems.append("UNAR_EMAIL_FROM must be a plain email address")
    if settings.email_provider == "capture" and not capture_dir_writable(settings.email_capture_dir):
        problems.append("UNAR_EMAIL_CAPTURE_DIR is not writable by the application user")
    if settings.email_provider == "smtp":
        if not settings.smtp_host.strip():
            problems.append("UNAR_SMTP_HOST is not set")
        if settings.smtp_security not in ("starttls", "ssl"):
            problems.append("UNAR_SMTP_SECURITY must be starttls or ssl")
        if settings.smtp_username and (settings.smtp_password is None
                                       or not settings.smtp_password.get_secret_value()):
            problems.append("UNAR_SMTP_PASSWORD is not set")
    return problems


def get_email_provider(settings: Settings | None = None) -> EmailProvider:
    settings = settings or get_settings()
    if configuration_problems(settings):
        return EmailProvider()
    if settings.email_provider == "capture":
        return CaptureProvider(settings.email_capture_dir, settings.email_from)
    return SmtpProvider(settings)
