"""Docker Compose and image email configuration: off by default, forwarded only to the containers that send mail,
never baked into an image or handed to the frontend, and a capture directory the non-root user can write."""

import os
import re
from pathlib import Path

import pytest
import yaml

from app.config import Settings
from app.email import CaptureProvider, Outgoing, configuration_problems, get_email_provider

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "infra" / "docker-compose.yml"
EMAIL_KEYS = {"UNAR_EMAIL_PROVIDER", "UNAR_EMAIL_FROM", "UNAR_EMAIL_CAPTURE_DIR", "UNAR_SCHEDULED_EMAIL_ENABLED",
              "UNAR_SMTP_HOST", "UNAR_SMTP_PORT", "UNAR_SMTP_USERNAME", "UNAR_SMTP_PASSWORD", "UNAR_SMTP_SECURITY",
              "UNAR_SMTP_TIMEOUT_SECONDS"}


def services() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def env(service: str) -> dict:
    return services()[service].get("environment") or {}


def default(value: str) -> str:
    """The default of a Compose interpolation such as ${UNAR_EMAIL_PROVIDER:-disabled}."""
    m = re.fullmatch(r"\$\{\w+:-(.*)\}", str(value))
    return m[1] if m else str(value)


def test_every_email_setting_reaches_api_and_worker_from_the_environment():
    for name in ("api", "worker"):
        e = env(name)
        assert EMAIL_KEYS <= set(e), EMAIL_KEYS - set(e)
        for key in EMAIL_KEYS:
            assert str(e[key]).startswith("${" + key), f"{name}.{key} must come from the operator's environment"


def test_email_and_scheduled_delivery_are_disabled_by_default():
    e = env("api")
    assert default(e["UNAR_EMAIL_PROVIDER"]) == "disabled"
    assert default(e["UNAR_SCHEDULED_EMAIL_ENABLED"]) == "false"
    assert default(e["UNAR_SMTP_PASSWORD"]) == "" and default(e["UNAR_SMTP_USERNAME"]) == ""
    settings = Settings(_env_file=None)
    assert settings.email_provider == "disabled" and not settings.scheduled_email_enabled


def test_smtp_credentials_go_only_where_mail_is_sent():
    for name in ("migrate", "web", "db"):
        assert not (EMAIL_KEYS & set(env(name))), f"{name} must not receive email settings"


def test_capture_directory_is_a_volume_shared_by_api_and_worker():
    for name in ("api", "worker"):
        assert default(env(name)["UNAR_EMAIL_CAPTURE_DIR"]) == "/data/mail"
        assert "unar-mail:/data/mail" in services()[name]["volumes"]
    assert "unar-mail" in yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["volumes"]


def test_images_hold_no_email_secrets_and_the_capture_dir_belongs_to_the_runtime_user():
    backend = (ROOT / "infra" / "backend.Dockerfile").read_text(encoding="utf-8")
    frontend = (ROOT / "infra" / "frontend.Dockerfile").read_text(encoding="utf-8")
    for dockerfile in (backend, frontend):
        assert not re.search(r"(SMTP|EMAIL|API_KEY|PASSWORD)\w*\s*=", dockerfile)
    assert re.search(r"mkdir -p /data/mail && chown unar:unar /data/mail", backend)
    assert backend.index("chown unar:unar /data/mail") < backend.index("USER unar")


def test_frontend_code_never_reads_email_credentials():
    src = ROOT / "frontend" / "src"
    for path in src.rglob("*.ts*"):
        text = path.read_text(encoding="utf-8")
        assert "SMTP" not in text and "UNAR_EMAIL" not in text, path


def test_capture_mode_reports_an_unwritable_directory_by_name(tmp_path):
    blocker = tmp_path / "file-not-dir"
    blocker.write_text("x", encoding="utf-8")
    settings = Settings(_env_file=None, UNAR_EMAIL_PROVIDER="capture", UNAR_EMAIL_FROM="reports@example.com",
                        UNAR_EMAIL_CAPTURE_DIR=str(blocker / "mail"))
    problems = configuration_problems(settings)
    assert problems == ["UNAR_EMAIL_CAPTURE_DIR is not writable by the application user"]
    assert str(blocker) not in " ".join(problems)  # names the setting, never the value
    assert get_email_provider(settings).name == "disabled"  # an unusable capture dir sends nothing


def test_capture_mode_writes_the_message_into_the_directory(tmp_path):
    settings = Settings(_env_file=None, UNAR_EMAIL_PROVIDER="capture", UNAR_EMAIL_FROM="reports@example.com",
                        UNAR_EMAIL_CAPTURE_DIR=str(tmp_path / "mail"))
    assert configuration_problems(settings) == []
    provider = get_email_provider(settings)
    assert isinstance(provider, CaptureProvider)
    provider.send(Outgoing(to="owner@example.com", subject="Unar weekly report", text="வணக்கம்", html=None))
    files = list((tmp_path / "mail").glob("*.eml"))
    assert len(files) == 1 and os.access(files[0], os.R_OK)


@pytest.mark.parametrize("values, expected", [
    ({}, "provider=disabled (no email is sent)"),
    ({"UNAR_SCHEDULED_EMAIL_ENABLED": True}, "has no effect"),
    ({"UNAR_EMAIL_PROVIDER": "smtp", "UNAR_EMAIL_FROM": "reports@example.com"}, "not ready: UNAR_SMTP_HOST"),
])
def test_worker_logs_email_readiness_with_setting_names_only(values, expected):
    from app.worker import email_status

    status = email_status(Settings(_env_file=None, UNAR_SMTP_PASSWORD="hunter2-not-real", **values))
    assert expected in status and "hunter2" not in status
