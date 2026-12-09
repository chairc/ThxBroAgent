#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端模型目录 DTO。

定义官方/个人模型列表项、创建更新请求与探活请求；响应一律不含密钥明文。
"""
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from app.application.app_config.catalog.model_catalog_service import AdminModelEntry
from app.domain.app_config.models.llm_model import LLMModel, ModelProvider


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


class LLMModelEnabledRequest(BaseModel):
    """模型启停请求"""

    enabled: bool
