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

"""Domain contracts for outgoing verification messages."""
from dataclasses import dataclass
from typing import Protocol


class NotificationDeliveryError(RuntimeError):
    """Normalized delivery failure that does not contain provider details."""


@dataclass(frozen=True)
class EmailDeliveryConfig:
    """SMTP connection settings required by an email adapter."""

    host: str
    port: int
    username: str
    password: str
    sender: str
    use_ssl: bool = False
    use_starttls: bool = True
    timeout_seconds: float = 10


class EmailSender(Protocol):
    """Send an email without exposing provider-specific details to application code."""

    async def send(self, recipient: str, subject: str, text: str) -> None:
        """Send a plain-text email."""
        ...


class SmsSender(Protocol):
    """Send an SMS using a configured provider adapter."""

    async def send(self, recipient: str, text: str) -> None:
        """Send a plain-text SMS."""
        ...
