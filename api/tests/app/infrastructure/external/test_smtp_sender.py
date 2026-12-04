"""Tests for SMTP delivery error normalization."""
import smtplib
import asyncio

import pytest

from app.domain.ports.notifications.delivery import NotificationDeliveryError
from app.domain.ports.notifications.delivery import EmailDeliveryConfig
from app.infrastructure.external.email.smtp_sender import SMTPEmailSender


@pytest.mark.asyncio
async def test_smtp_sender_hides_provider_error_and_credentials(monkeypatch):
    def fail(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"bad secret password")

    monkeypatch.setattr(smtplib, "SMTP", fail)

    async def run_without_thread(function, *args):
        return function(*args)

    monkeypatch.setattr("app.infrastructure.external.email.smtp_sender.asyncio.to_thread", run_without_thread)
    sender = SMTPEmailSender(EmailDeliveryConfig(
        host="smtp.example.test",
        port=587,
        username="user",
        password="private-secret",
        sender="noreply@example.test",
    ))

    with pytest.raises(NotificationDeliveryError) as error:
        await sender.send("person@example.test", "Subject", "Body")

    assert "private-secret" not in error.value.args[0]
    assert "bad secret password" not in error.value.args[0]


@pytest.mark.asyncio
async def test_smtp_sender_normalizes_timeout(monkeypatch):
    async def timeout(awaitable, *args, **kwargs):
        awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr("app.infrastructure.external.email.smtp_sender.asyncio.wait_for", timeout)
    sender = SMTPEmailSender(EmailDeliveryConfig(
        host="smtp.example.test",
        port=587,
        username="user",
        password="private-secret",
        sender="noreply@example.test",
    ))

    with pytest.raises(NotificationDeliveryError, match="unavailable"):
        await sender.send("person@example.test", "Subject", "Body")
