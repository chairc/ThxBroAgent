#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""每轮模型解析。

按消息级 `model_id` 解析出可用的官方/个人模型并构建运行时 LLM；
归属校验、停用判断与实例缓存在此收口，解析失败一律回退部署主模型。
"""
import logging
import time
from typing import Any, Callable, Dict, Optional, Tuple

from pydantic import BaseModel, Field

from app.domain.agents.core.token_counter import TokenCounter
from app.domain.app_config.models.llm_model import LLMModel, ModelScope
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

    async def resolve(self, user_id: Optional[str], model_id: Optional[str]) -> Optional[ResolvedTurnModel]:
        """解析本轮模型

        Args:
            user_id: 当前用户 ID
            model_id: 消息级模型 ID

        Returns:
            解析结果；模型不存在/停用/无权限/构建失败时返回 None（调用方回退部署模型）
        """
        if not model_id:
            return None
        cache_key = f"{user_id or ''}:{model_id}"
        now = time.monotonic()
        cached = self._model_cache.get(cache_key)
        if cached is not None and now - cached[0] < _DB_CACHE_TTL_SECONDS:
            model = cached[1]
        else:
            model = await self._load_model(model_id)
            self._model_cache[cache_key] = (now, model)

        if model is None:
            logger.warning("Turn model[%s] not found, falling back to deployment model", model_id)
            return None
        if not model.enabled:
            logger.warning("Turn model[%s] disabled, falling back to deployment model", model_id)
            return None
        if model.scope is ModelScope.PERSONAL and model.owner_user_id != user_id:
            logger.warning(
                "Turn model[%s] belongs to another user, falling back to deployment model",
                model_id,
            )
            return None

        try:
            llm = self._build_llm(model)
        except Exception as e:
            logger.warning("Turn model[%s] LLM build failed (falling back): %s", model_id, e)
            return None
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
            llm=llm,
            token_counter=self._token_counter(model.model_name),
        )

    async def _load_model(self, model_id: str) -> Optional[LLMModel]:
        """从数据库读取模型（异常降级为 None）

        Args:
            model_id: 模型 ID
        """
        try:
            async with self._uow_factory() as uow:
                return await uow.llm_model.get(model_id)
        except Exception as e:
            logger.warning("Turn model[%s] load failed (falling back): %s", model_id, e)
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
