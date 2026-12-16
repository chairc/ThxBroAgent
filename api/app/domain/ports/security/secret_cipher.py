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

"""Port for encrypting sensitive values before persistence."""
from typing import Protocol


class SecretCipher(Protocol):
    """Encrypt and decrypt secrets using a deployment-managed key."""

    def encrypt(self, value: str) -> str:
        """Return an encrypted representation of a plaintext secret."""
        ...

    def decrypt(self, value: str) -> str:
        """Decrypt a value previously returned by ``encrypt``."""
        ...
