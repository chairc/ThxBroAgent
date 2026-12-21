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

"""本轮积分用量累加器。

与 `TurnUsageAccumulator` 同款（llm_usage_scope 的同步 sink），
这里只累计本轮 token，任务结束时一次性调用 CreditService 结算扣减。
"""
import logging
from typing import Any, Optional

from app.domain.ports.llm.usage import LLMUsageStats

logger = logging.getLogger(__name__)


class CreditUsageAccumulator:
    """本轮 LLM 用量 → 积分结算累加器"""

    def __init__(
            self,
            credit_service: Any,
            user_id: Optional[str],
            session_id: Optional[str],
            model_id: str = "",
            feature: str = "chat",
            model_multiplier: Optional[float] = None,
            cached_token_weight: Optional[float] = None,
    ) -> None:
        """构造函数

        Args:
            credit_service: 积分服务（提供 consume）
            user_id: 当前用户
            session_id: 会话 ID（写入流水引用）
            model_id: 本轮模型 ID（用于模型倍率）
            feature: 功能场景（chat/agent 等）
            model_multiplier: 已解析的模型积分倍率（0 表示免费）
            cached_token_weight: 模型级缓存 token 权重（None 表示沿用全局配置）
        """
        self._credit_service = credit_service
        self._user_id = user_id
        self._session_id = session_id
        self._model_id = model_id
        self._feature = feature
        self._model_multiplier = model_multiplier
        self._cached_token_weight = cached_token_weight
        self._requests = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._cached_tokens = 0

    @property
    def has_usage(self) -> bool:
        """是否观察到至少一次模型调用"""
        return self._requests > 0

    def record(self, stats: LLMUsageStats) -> None:
        """同步累加一次调用的供应商侧用量

        Args:
            stats: 供应商返回的用量
        """
        self._requests += 1
        self._prompt_tokens += max(0, int(stats.prompt_tokens or 0))
        self._completion_tokens += max(0, int(stats.completion_tokens or 0))
        self._cached_tokens += max(0, int(getattr(stats, "cached_tokens", 0) or 0))

    async def flush(
            self,
            success: bool = True,
            error_code: Optional[str] = None,
            latency_ms: int = 0,
    ) -> None:
        """任务结束统一结算扣减（失败仅告警，不阻断任务收尾）

        Args:
            success: 本轮是否成功
            error_code: 失败错误码
            latency_ms: 本轮耗时
        """
        del success, error_code, latency_ms
        if not self._user_id or not self.has_usage:
            return
        try:
            await self._credit_service.consume(
                self._user_id,
                prompt_tokens=self._prompt_tokens,
                completion_tokens=self._completion_tokens,
                cached_tokens=self._cached_tokens,
                model_id=self._model_id,
                feature=self._feature,
                session_id=self._session_id,
                model_multiplier=self._model_multiplier,
                request_count=self._requests,
                cached_token_weight=self._cached_token_weight,
            )
        except Exception as exc:
            logger.warning(
                "credit usage flush failed (non-blocking): user=%s err=%s",
                self._user_id, exc,
            )
