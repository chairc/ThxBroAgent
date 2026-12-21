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

"""每轮模型解析。

按消息级 `model_id` 解析出可用的官方/个人模型并构建运行时 LLM；
归属校验、停用与健康判断、实例缓存均在此收口。
显式指定不可用时抛 46003（不做隐式换模型），无任何可用模型时抛 46001。
"""
import logging
import time
from typing import Any, Callable, Dict, Optional, Tuple

from pydantic import BaseModel, Field

from app.application.errors.exceptions import (
    ModelNotAccessibleError,
    ModelNotConfiguredError,
)
from app.core.i18n import localized
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelHealthStatus,
    ModelScope,
)
from app.domain.ports.runtime.providers import create_llm
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# 数据库模型元数据缓存时长（秒）：管理员改配置后最迟该时长内生效
_DB_CACHE_TTL_SECONDS = 30.0
# LLM/TokenCounter 实例缓存上限，超限整体清空，避免长期运行无界增长
_INSTANCE_CACHE_LIMIT = 32


class ResolvedTurnModel(BaseModel):
    """本轮对话使用的模型解析结果"""

    model_id: str
    model_name: str
    display_name: str
    scope: ModelScope
    context_window: int
    supports_vision: bool
    supports_tools: bool
    daily_request_limit: int = 0
    daily_token_limit: int = 0
    credit_multiplier: float = 1.0
    cached_token_weight: Optional[float] = None
    llm: Any = Field(exclude=True)
    token_counter: Any = Field(exclude=True)


class TurnModelResolver:
    """消息级模型解析器"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        """构造函数

        Args:
            uow_factory: UoW 工厂
        """
        self._uow_factory = uow_factory
        self._model_cache: Dict[str, Tuple[float, Optional[LLMModel]]] = {}
        self._llm_cache: Dict[str, Any] = {}
        self._token_counter_cache: Dict[str, TokenCounter] = {}

    def clear(self) -> None:
        """清空全部缓存（配置热更新或测试使用）"""
        self._model_cache.clear()
        self._llm_cache.clear()
        self._token_counter_cache.clear()

    async def resolve(self, user_id: Optional[str], model_id: Optional[str]) -> ResolvedTurnModel:
        """解析本轮模型

        Args:
            user_id: 当前用户 ID
            model_id: 消息级模型 ID（为空时按默认顺序选择）

        Returns:
            可用的模型解析结果

        Raises:
            ModelNotAccessibleError: 指定模型不存在/停用/不健康/越权（46003）
            ModelNotConfiguredError: 无任何可用模型（46001）
        """
        if not model_id:
            return await self.resolve_default(user_id)

        cache_key = f"{user_id or ''}:{model_id}"
        now = time.monotonic()
        cached = self._model_cache.get(cache_key)
        if cached is not None and now - cached[0] < _DB_CACHE_TTL_SECONDS:
            model = cached[1]
        else:
            model = await self._load_model(model_id)
            self._model_cache[cache_key] = (now, model)

        if model is None:
            raise ModelNotAccessibleError(
                localized("The selected model is unavailable"),
                model_id=model_id,
            )
        if model.resolved_role:
            logger.warning(
                "Turn model[%s] is a role model (%s), rejected for chat",
                model_id, model.resolved_role,
            )
            raise ModelNotAccessibleError(
                localized("The selected model is unavailable"),
                model_id=model_id,
            )
        if not self._is_usable(model, user_id):
            logger.warning(
                "Turn model[%s] unavailable (disabled/unhealthy/not owned), rejected",
                model_id,
            )
            raise ModelNotAccessibleError(
                localized("The selected model is unavailable"),
                model_id=model_id,
            )
        try:
            return self._build(model)
        except Exception as e:
            logger.warning("Turn model[%s] LLM build failed: %s", model_id, e)
            raise ModelNotAccessibleError(
                localized("The selected model is unavailable"),
                model_id=model_id,
            ) from e

    async def resolve_default(self, user_id: Optional[str]) -> ResolvedTurnModel:
        """按默认顺序选择本轮模型

        顺序：个人默认 → 官方默认 → 首个可用官方 → 首个可用个人；
        全无可用模型时返回 46001。

        Args:
            user_id: 当前用户 ID

        Raises:
            ModelNotConfiguredError: 无任何可用模型
        """
        async with self._uow_factory() as uow:
            personal = await uow.llm_model.list_by_scope(ModelScope.PERSONAL, user_id)
            official = [
                model for model in await uow.llm_model.list_enabled_official()
                if not model.resolved_role
            ]

        usable_personal = [
            m for m in personal
            if not m.resolved_role and self._is_usable(m, user_id)
        ]
        candidates = (
            [m for m in usable_personal if m.is_default]
            + [m for m in official if m.is_default]
            + official
            + usable_personal
        )
        for model in candidates:
            if self._is_usable(model, user_id):
                try:
                    return self._build(model)
                except Exception as e:
                    logger.warning("Default model[%s] build failed: %s", model.id, e)
        raise ModelNotConfiguredError(localized(
            "No model is configured. Please add one in Settings - Custom Models."
        ))

    @staticmethod
    def _is_usable(model: LLMModel, user_id: Optional[str]) -> bool:
        """判断模型是否可用于当前用户

        Args:
            model: 模型
            user_id: 当前用户
        """
        if not model.enabled or model.health_status is ModelHealthStatus.UNHEALTHY:
            return False
        if model.scope is ModelScope.PERSONAL:
            return bool(user_id) and model.owner_user_id == user_id
        return True

    def _build(self, model: LLMModel) -> ResolvedTurnModel:
        """构建解析结果（LLM 实例缓存复用）

        Args:
            model: 模型领域对象
        """
        return ResolvedTurnModel(
            model_id=model.id,
            model_name=model.model_name,
            display_name=model.display_name,
            scope=model.scope,
            context_window=model.context_window,
            supports_vision=model.resolved_supports_vision,
            supports_tools=model.supports_tools,
            daily_request_limit=model.daily_request_limit,
            daily_token_limit=model.daily_token_limit,
            credit_multiplier=model.credit_multiplier,
            cached_token_weight=model.cached_token_weight,
            llm=self._build_llm(model),
            token_counter=self._token_counter(model.model_name),
        )

    async def _load_model(self, model_id: str) -> Optional[LLMModel]:
        """从数据库读取模型（读取异常降级为 None，由调用方按不可用处理）

        Args:
            model_id: 模型 ID
        """
        try:
            async with self._uow_factory() as uow:
                return await uow.llm_model.get(model_id)
        except Exception as e:
            logger.warning("Turn model[%s] load failed: %s", model_id, e)
            return None

    def _build_llm(self, model: LLMModel):
        """按模型配置构建 LLM 实例（含 updated_at 缓存键）

        Args:
            model: 模型领域对象
        """
        updated = model.updated_at.isoformat() if model.updated_at else ""
        cache_key = f"{model.id}|{updated}"
        cached = self._llm_cache.get(cache_key)
        if cached is not None:
            return cached
        llm = create_llm(model.to_llm_config())
        if len(self._llm_cache) >= _INSTANCE_CACHE_LIMIT:
            self._llm_cache.clear()
        self._llm_cache[cache_key] = llm
        return llm

    def _token_counter(self, model_name: str) -> TokenCounter:
        """按模型名获取 token 计数器（编码器内部已按模型缓存）

        Args:
            model_name: 上游模型名
        """
        counter = self._token_counter_cache.get(model_name)
        if counter is not None:
            return counter
        counter = TokenCounter(model_name)
        if len(self._token_counter_cache) >= _INSTANCE_CACHE_LIMIT:
            self._token_counter_cache.clear()
        self._token_counter_cache[model_name] = counter
        return counter
