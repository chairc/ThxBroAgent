"""Schemas for protected outbound email configuration."""
from pydantic import BaseModel, Field, SecretStr


class EmailConfigUpdateRequest(BaseModel):
    """SMTP settings; an empty password keeps the saved secret unchanged."""

    host: str = Field(..., min_length=1, max_length=255)
    port: int = Field(..., ge=1, le=65535)
    username: str = Field(..., min_length=1, max_length=255)
    password: SecretStr = Field(default=SecretStr(""), max_length=1024)
    sender: str = Field(..., min_length=3, max_length=320)
    use_ssl: bool = False
    use_starttls: bool = True


class EmailConfigResponse(BaseModel):
    """SMTP settings safe for an administrative interface."""

    host: str = ""
    port: int = 587
    username: str = ""
    sender: str = ""
    use_ssl: bool = False
    use_starttls: bool = True
    has_password: bool = False
