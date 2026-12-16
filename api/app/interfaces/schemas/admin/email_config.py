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
