#!/usr/bin/env python
# -*- coding: utf-8 -*-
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

"""用户助理风格设置接口模型。

读写当前登录用户的回复语气与人设；响应只含本人设置，不含任何账户敏感字段。
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.domain.identity.models.assistant_style import AssistantStyle
from app.interfaces.schemas.base import as_utc


class AssistantStyleResponse(BaseModel):
    """助理风格设置响应"""

    tone: str = "default"
    persona_preset: str = "none"
    persona_text: str = ""
    updated_at: Optional[datetime] = None

    @classmethod
    def from_domain(cls, style: AssistantStyle) -> "AssistantStyleResponse":
        """由领域模型构造响应

        Args:
            style: 归一化后的风格设置
        """
        return cls(
            tone=style.tone.value,
            persona_preset=style.persona_preset.value,
            persona_text=style.persona_text,
            updated_at=as_utc(style.updated_at),
        )


class AssistantStyleUpdateRequest(BaseModel):
    """助理风格设置更新请求（缺省字段保持原值）"""

    tone: Optional[str] = Field(default=None, description="回复语气档位")
    persona_preset: Optional[str] = Field(default=None, description="人设预设")
    persona_text: Optional[str] = Field(default=None, description="自定义人设文本")
