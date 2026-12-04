"""受保护的出站电子邮件配置模式。"""
from pydantic import BaseModel, Field, SecretStr


class EmailConfigUpdateRequest(BaseModel):
    """SMTP设置；空密码将保持已保存的秘密不变

    此处允许空连接字段，以便应用层可以
    返回本地化、面向用户的验证消息，而非原始数据
    422模式错误。
    """

    host: str = Field(default="", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = Field(default="", max_length=255)
    password: SecretStr = Field(default=SecretStr(""), max_length=1024)
    sender: str = Field(default="", max_length=320)
    use_ssl: bool = False
    use_starttls: bool = True


class EmailConfigResponse(BaseModel):
    """适用于管理界面的SMTP设置"""

    host: str = ""
    port: int = 587
    username: str = ""
    sender: str = ""
    use_ssl: bool = False
    use_starttls: bool = True
    has_password: bool = False
