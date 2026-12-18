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

"""管理端模型目录 DTO。

定义官方/个人模型列表项、创建更新请求与探活请求；响应一律不含密钥明文。
"""
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from app.application.admin.models import PaginationMeta
from app.application.app_config.catalog.model_catalog_service import AdminModelEntry
from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelCallAudit,
    ModelProvider,
    ModelUsageRow,
)


class LLMModelUpsertRequest(BaseModel):
    """官方模型创建/更新请求"""

    display_name: str
    provider: ModelProvider = ModelProvider.OPENAI
    base_url: str
    model_name: str
    api_key: Optional[str] = None  # 空=保持原密钥，仅新建时允许为空（待补配）
    context_window: int = Field(default=64000, gt=0)
    max_output_tokens: int = Field(default=8192, ge=0)
    supports_vision: Union[bool, Literal["auto"]] = "auto"
    supports_tools: bool = True
    supports_thinking: bool = True
    enabled: bool = True
    is_default: bool = False
    daily_request_limit: int = Field(default=0, ge=0)
    daily_token_limit: int = Field(default=0, ge=0)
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
            daily_request_limit=self.daily_request_limit,
            daily_token_limit=self.daily_token_limit,
            params=dict(self.params),
        )


class ModelTestRequest(BaseModel):
    """未落库的模型探活请求"""

    model_id: Optional[str] = None  # 编辑已保存模型时传入，密钥留空则复用库中密钥
    provider: ModelProvider = ModelProvider.OPENAI
    base_url: str
    model_name: str
    api_key: Optional[str] = None
    context_window: int = Field(default=64000, gt=0)
    max_output_tokens: int = Field(default=8192, ge=0)
    supports_vision: Union[bool, Literal["auto"]] = "auto"
    supports_tools: bool = True
    supports_thinking: bool = True
    params: Dict[str, Any] = Field(default_factory=dict)

    def to_domain(self) -> LLMModel:
        """转换为领域模型"""
        return LLMModel(
            display_name=self.model_name,
            provider=self.provider,
            base_url=self.base_url,
            model_name=self.model_name,
            api_key=self.api_key or "",
            context_window=self.context_window,
            max_output_tokens=self.max_output_tokens,
            supports_vision=self.supports_vision,
            supports_tools=self.supports_tools,
            supports_thinking=self.supports_thinking,
            params=dict(self.params),
        )


class AdminLLMModelItem(BaseModel):
    """管理端模型列表项（密钥仅回提示串）"""

    id: str
    scope: str
    owner_user_id: Optional[str] = None
    owner_username: Optional[str] = None
    owner_email: Optional[str] = None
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
    daily_request_limit: int
    daily_token_limit: int
    health_status: str
    health_checked_at: Optional[datetime] = None
    health_error: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @classmethod
    def from_model(cls, model: LLMModel) -> "AdminLLMModelItem":
        """由领域模型构造响应项（无所有者信息，用于单条写操作回显）

        Args:
            model: 模型领域对象
        """
        return cls.from_entry(AdminModelEntry(model=model))

    @classmethod
    def from_entry(cls, entry: AdminModelEntry) -> "AdminLLMModelItem":
        """由服务层条目构造响应项

        Args:
            entry: 模型条目
        """
        model = entry.model
        return cls(
            id=model.id,
            scope=model.scope.value,
            owner_user_id=model.owner_user_id,
            owner_username=entry.owner_username,
            owner_email=entry.owner_email,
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
            daily_request_limit=model.daily_request_limit,
            daily_token_limit=model.daily_token_limit,
            health_status=model.health_status.value,
            health_checked_at=model.health_checked_at,
            health_error=model.health_error,
            params=dict(model.params or {}),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )


class AdminLLMModelListResponse(BaseModel):
    """管理端模型列表响应"""

    models: List[AdminLLMModelItem] = Field(default_factory=list)
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(仅传分页参数时返回)")
    unhealthy_count: Optional[int] = Field(None, description="异常模型数(全量口径)")


class ClassificationModelResponse(BaseModel):
    """问题分类模型响应（model 为空表示未配置，使用主模型派生）"""

    model: Optional[AdminLLMModelItem] = None


class LLMModelEnabledRequest(BaseModel):
    """模型启停请求"""

    enabled: bool


class AdminModelUsageRow(BaseModel):
    """用量聚合报表行"""

    key: str
    label: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    @classmethod
    def from_row(cls, row: ModelUsageRow) -> "AdminModelUsageRow":
        """由领域聚合行构造响应项

        Args:
            row: 用量聚合行
        """
        return cls(
            key=row.key,
            label=row.label,
            request_count=row.request_count,
            prompt_tokens=row.prompt_tokens,
            completion_tokens=row.completion_tokens,
            total_tokens=row.total_tokens,
        )


class AdminModelUsageResponse(BaseModel):
    """用量聚合响应"""

    rows: List[AdminModelUsageRow] = Field(default_factory=list)
    from_date: str
    to_date: str
    group_by: str
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(仅传分页参数时返回)")


class AdminModelAuditItem(BaseModel):
    """单条调用审计"""

    id: Optional[int] = None
    user_id: Optional[str] = None
    model_id: Optional[str] = None
    model_name: str
    scope: str
    session_id: Optional[str] = None
    request_count: int = 1
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    status: str
    error_code: Optional[str] = None
    created_at: Optional[datetime] = None

    @classmethod
    def from_entry(cls, entry: ModelCallAudit) -> "AdminModelAuditItem":
        """由领域审计条目构造响应项

        Args:
            entry: 审计条目
        """
        return cls(
            id=entry.id,
            user_id=entry.user_id,
            model_id=entry.model_id,
            model_name=entry.model_name,
            scope=entry.scope.value,
            session_id=entry.session_id,
            request_count=entry.request_count,
            prompt_tokens=entry.prompt_tokens,
            completion_tokens=entry.completion_tokens,
            total_tokens=entry.prompt_tokens + entry.completion_tokens,
            latency_ms=entry.latency_ms,
            status=entry.status.value,
            error_code=entry.error_code,
            created_at=entry.created_at,
        )


class AdminModelAuditListResponse(BaseModel):
    """调用审计分页响应"""

    items: List[AdminModelAuditItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20
