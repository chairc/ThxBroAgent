# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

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
