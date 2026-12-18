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

"""用户端模型配置 DTO。

定义个人模型创建/更新请求、个人模型列表项与聊天选择器数据；
任何响应都不包含密钥明文，仅回 `api_key_hint`。
"""
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from app.application.app_config.catalog.model_catalog_service import ChatModelEntry
from app.domain.app_config.models.llm_model import LLMModel, ModelProvider


class PersonalLLMModelUpsertRequest(BaseModel):
    """个人模型创建/更新请求"""

    display_name: str
    provider: ModelProvider = ModelProvider.OPENAI
    base_url: str
    model_name: str
    api_key: Optional[str] = None  # 空=保持原密钥
    context_window: int = Field(default=64000, gt=0)
    max_output_tokens: int = Field(default=8192, ge=0)
    supports_vision: Union[bool, Literal["auto"]] = "auto"
    supports_tools: bool = True
    supports_thinking: bool = True
    enabled: bool = True
    is_default: bool = False
    params: Dict[str, Any] = Field(default_factory=dict)

    def to_domain(self) -> LLMModel:
        """转换为领域模型"""
        return LLMModel(
            display_name=self.display_name,
            provider=self.provider,
            base_url=self.base_url,
            model_name=self.model_name,
            api_key=self.api_key or "",
            context_window=self.context_window,
            max_output_tokens=self.max_output_tokens,
            supports_vision=self.supports_vision,
            supports_tools=self.supports_tools,
            supports_thinking=self.supports_thinking,
            enabled=self.enabled,
            is_default=self.is_default,
            params=dict(self.params),
        )


class PersonalLLMModelItem(BaseModel):
    """个人模型列表项"""

    id: str
    display_name: str
    provider: str
    base_url: str
    model_name: str
    api_key_hint: Optional[str] = None
    context_window: int
    max_output_tokens: int
    supports_vision: Union[bool, Literal["auto"]]
    supports_tools: bool
    supports_thinking: bool
    is_default: bool
    enabled: bool
    health_status: str
    health_checked_at: Optional[datetime] = None
    health_error: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @classmethod
    def from_domain(cls, model: LLMModel) -> "PersonalLLMModelItem":
        """由领域模型构造响应项

        Args:
            model: 模型领域对象
        """
        return cls(
            id=model.id,
            display_name=model.display_name,
            provider=model.provider.value,
            base_url=model.base_url,
            model_name=model.model_name,
            api_key_hint=model.api_key_hint,
            context_window=model.context_window,
            max_output_tokens=model.max_output_tokens,
            supports_vision=model.supports_vision,
            supports_tools=model.supports_tools,
            supports_thinking=model.supports_thinking,
            is_default=model.is_default,
            enabled=model.enabled,
            health_status=model.health_status.value,
            health_checked_at=model.health_checked_at,
            health_error=model.health_error,
            params=dict(model.params or {}),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )


class PersonalLLMModelListResponse(BaseModel):
    """个人模型列表响应"""

    models: List[PersonalLLMModelItem] = Field(default_factory=list)


class ChatModelQuotaItem(BaseModel):
    """官方模型当日配额与用量"""

    daily_request_limit: int = 0
    used_requests: int = 0
    daily_token_limit: int = 0
    used_tokens: int = 0


class ChatModelItem(BaseModel):
    """聊天选择器模型项"""

    id: str
    scope: str
    display_name: str
    provider: str
    model_name: str
    supports_vision: bool
    supports_tools: bool
    health_status: str
    is_default: bool
    quota: Optional[ChatModelQuotaItem] = None
    credit_multiplier: float = 1.0

    @classmethod
    def from_entry(cls, entry: ChatModelEntry) -> "ChatModelItem":
        """由服务层条目构造响应项

        Args:
            entry: 模型条目
        """
        model = entry.model
        quota = None
        if entry.quota is not None:
            quota = ChatModelQuotaItem(
                daily_request_limit=model.daily_request_limit,
                used_requests=entry.quota.request_count,
                daily_token_limit=model.daily_token_limit,
                used_tokens=entry.quota.total_tokens,
            )
        return cls(
            id=model.id,
            scope=model.scope.value,
            display_name=model.display_name,
            provider=model.provider.value,
            model_name=model.model_name,
            supports_vision=model.resolved_supports_vision,
            supports_tools=model.supports_tools,
            health_status=model.health_status.value,
            is_default=model.is_default,
            quota=quota,
            credit_multiplier=model.credit_multiplier,
        )


class ChatModelListResponse(BaseModel):
    """聊天选择器数据"""

    official: List[ChatModelItem] = Field(default_factory=list)
    personal: List[ChatModelItem] = Field(default_factory=list)
    default_model_id: Optional[str] = None
