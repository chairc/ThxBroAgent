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
