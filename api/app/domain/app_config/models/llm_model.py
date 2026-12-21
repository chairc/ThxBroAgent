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

"""模型目录领域模型。

定义官方/个人模型清单、能力标签、配额与健康状态，并提供运行时
`LLMConfig` 的转换出口；密钥明文只存在于领域对象，落库加密由仓储负责。
"""
import math
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Literal, Optional, Union

from pydantic import BaseModel, Field

from app.domain.app_config.models.app_config import (
    LLMConfig,
    LLMProvider,
    ThinkingMode,
    infer_image_support,
)


class ModelScope(str, Enum):
    """模型归属范围

    OFFICIAL: 平台官方模型，向所有用户开放（受配额约束，收费判定以积分倍率为准）
    PERSONAL: 用户个人模型，用户自带密钥，仅本人可用
    """

    OFFICIAL = "official"
    PERSONAL = "personal"


class ModelProvider(str, Enum):
    """模型接入协议

    OPENAI: OpenAI 兼容协议（涵盖 DeepSeek/GLM/Qwen/Kimi 等）
    ANTHROPIC: Anthropic Messages 协议
    GEMINI: Google Gemini 协议
    """

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"


class ModelHealthStatus(str, Enum):
    """模型健康状态

    UNKNOWN: 尚未巡检
    HEALTHY: 最近巡检成功
    UNHEALTHY: 连续两次巡检失败
    """

    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"


class ModelCallStatus(str, Enum):
    """单轮调用审计状态

    OK: 调用成功
    ERROR: 调用失败
    QUOTA_REJECTED: 配额预检拒绝，未发起真实调用
    """

    OK = "ok"
    ERROR = "error"
    QUOTA_REJECTED = "quota_rejected"


# 允许写入 params 的键白名单；未列出的键一律拒绝，避免未知参数污染运行时
MODEL_PARAM_KEYS = frozenset({
    "temperature",
    "thinking_mode",
    "reasoning_effort",
    "max_retries",
    "timeout_seconds",
    "max_concurrency",
    "credit_multiplier",
    "cached_token_weight",
    "extra_headers",
    "extra_body",
    # legacy 导入标记（planner/fast/vision 派生角色），仅内部使用
    "derived_role",
})


def build_api_key_hint(api_key: str) -> Optional[str]:
    """生成密钥提示串（仅供界面展示，不含完整密钥）

    Args:
        api_key: 密钥明文
    """
    key = (api_key or "").strip()
    if not key:
        return None
    if len(key) <= 4:
        return "****"
    return f"****{key[-4:]}"


def to_vision_state_value(value: Union[bool, str]) -> str:
    """把三态视觉能力规范为列存储值（auto/true/false）

    Args:
        value: 领域值
    """
    if value == "auto":
        return "auto"
    return "true" if bool(value) else "false"


class ModelQuota(BaseModel):
    """官方模型每日配额（0 表示不限制）"""

    daily_request_limit: int = Field(default=0, ge=0)
    daily_token_limit: int = Field(default=0, ge=0)


class LLMModel(BaseModel):
    """模型目录条目（官方/个人共用）

    `api_key` 为明文，仅存在于领域对象与调用链路；持久化层负责加密为
    `api_key_cipher` 并只回写 `api_key_hint`。
    """

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    scope: ModelScope = ModelScope.PERSONAL
    owner_user_id: Optional[str] = None
    display_name: str
    provider: ModelProvider = ModelProvider.OPENAI
    base_url: str
    model_name: str
    api_key: str = ""
    api_key_hint: Optional[str] = None
    context_window: int = Field(default=64000, gt=0)
    max_output_tokens: int = Field(default=8192, ge=0)
    supports_vision: Union[bool, Literal["auto"]] = "auto"
    supports_tools: bool = True
    supports_thinking: bool = True
    is_default: bool = False
    enabled: bool = True
    daily_request_limit: int = Field(default=0, ge=0)
    daily_token_limit: int = Field(default=0, ge=0)
    health_status: ModelHealthStatus = ModelHealthStatus.UNKNOWN
    health_checked_at: Optional[datetime] = None
    health_error: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @property
    def is_official(self) -> bool:
        """是否为平台官方模型"""
        return self.scope is ModelScope.OFFICIAL

    @property
    def resolved_role(self) -> str:
        """模型目录角色（fast/planner/vision，空串表示问答模型）

        角色记录只服务特定链路（问题分类/规划/视觉兜底），不进入
        问答模型列表与聊天选择器。
        """
        return str((self.params or {}).get("derived_role") or "").strip()

    @property
    def credit_multiplier(self) -> float:
        """解析积分消耗倍率（0 表示免费模型，缺省或非法值回退 1.0）"""
        raw = (self.params or {}).get("credit_multiplier")
        if (
            isinstance(raw, (int, float))
            and not isinstance(raw, bool)
            and math.isfinite(raw)
            and raw >= 0
        ):
            return float(raw)
        return 1.0

    @property
    def is_free_model(self) -> bool:
        """是否免费模型（积分消耗倍率为 0）"""
        return self.credit_multiplier == 0

    @property
    def cached_token_weight(self) -> Optional[float]:
        """解析模型级缓存 token 权重（缺省或非法值返回 None，表示沿用全局配置）"""
        raw = (self.params or {}).get("cached_token_weight")
        if (
            isinstance(raw, (int, float))
            and not isinstance(raw, bool)
            and math.isfinite(raw)
            and 0 <= raw <= 1
        ):
            return float(raw)
        return None

    @property
    def resolved_supports_vision(self) -> bool:
        """解析最终视觉能力布尔值（auto 按模型名注册表推断）"""
        if self.supports_vision == "auto":
            return infer_image_support(self.model_name)
        return bool(self.supports_vision)

    @property
    def quota(self) -> ModelQuota:
        """官方模型配额（个人模型恒为不限）"""
        if not self.is_official:
            return ModelQuota()
        return ModelQuota(
            daily_request_limit=self.daily_request_limit,
            daily_token_limit=self.daily_token_limit,
        )

    def to_llm_config(self) -> LLMConfig:
        """转换为运行时 `LLMConfig`

        `params` 中的生成参数覆盖默认值；`supports_thinking=false` 时强制
        `thinking_mode=off`（不注入思考参数，兼容第三方网关）。

        Returns:
            运行时 LLM 配置
        """
        params = self.params or {}
        thinking_mode = params.get("thinking_mode", ThinkingMode.ENABLED.value)
        if not self.supports_thinking:
            thinking_mode = ThinkingMode.OFF.value
        return LLMConfig(
            provider=LLMProvider(self.provider.value),
            base_url=self.base_url,
            api_key=self.api_key,
            model_name=self.model_name,
            temperature=float(params.get("temperature", 0.7)),
            max_tokens=self.max_output_tokens,
            thinking_mode=ThinkingMode(thinking_mode),
            reasoning_effort=str(params.get("reasoning_effort", "high")),
            context_window=self.context_window,
            max_retries=int(params.get("max_retries", 5)),
            timeout_seconds=int(params.get("timeout_seconds", 300)),
            supports_image_input=self.supports_vision,
            max_concurrency=int(params.get("max_concurrency", 0)),
            extra_headers=dict(params.get("extra_headers") or {}),
            extra_body=dict(params.get("extra_body") or {}),
        )


class ModelUsageDay(BaseModel):
    """按天聚合的模型用量条目"""

    user_id: str
    model_id: str
    usage_date: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """输入与输出 token 之和"""
        return self.prompt_tokens + self.completion_tokens


class ModelUsageSnapshot(BaseModel):
    """单模型单日用量快照（配额预检用）"""

    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """输入与输出 token 之和"""
        return self.prompt_tokens + self.completion_tokens


class ModelUsageRow(BaseModel):
    """用量聚合报表行（按模型/用户/天分组）"""

    key: str
    label: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """输入与输出 token 之和"""
        return self.prompt_tokens + self.completion_tokens


class ModelCallAudit(BaseModel):
    """单轮调用审计条目"""

    id: Optional[int] = None
    user_id: Optional[str] = None
    model_id: Optional[str] = None
    model_name: str = ""
    scope: ModelScope = ModelScope.OFFICIAL
    session_id: Optional[str] = None
    request_count: int = 1
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    status: ModelCallStatus = ModelCallStatus.OK
    error_code: Optional[str] = None
    created_at: Optional[datetime] = None


class ModelProbeResult(BaseModel):
    """模型探活结果"""

    success: bool
    message: str
    latency_ms: int = 0
