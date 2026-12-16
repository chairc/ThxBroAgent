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

"""单轮用量累加器。

`llm_usage_scope` 的 sink 是同步回调，这里先内存累加供应商侧真实用量，
任务结束时一次性落库（用量按天聚合 + 单轮审计）。
"""
import logging
from typing import Optional

from app.application.app_config.catalog.model_resolver import ResolvedTurnModel
from app.application.app_config.usage.model_usage_service import ModelUsageService
from app.domain.app_config.models.llm_model import ModelCallAudit, ModelCallStatus
from app.domain.ports.llm.usage import LLMUsageStats

logger = logging.getLogger(__name__)


class TurnUsageAccumulator:
    """本轮模型用量累加器"""

    def __init__(
            self,
            service: ModelUsageService,
            user_id: Optional[str],
            model: ResolvedTurnModel,
            session_id: Optional[str] = None,
    ) -> None:
        """构造函数

        Args:
            service: 用量服务
            user_id: 当前用户
            model: 本轮模型
            session_id: 会话 ID（写入审计）
        """
        self._service = service
        self._user_id = user_id
        self._model = model
        self._session_id = session_id
        self._requests = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0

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

    async def flush(
            self,
            success: bool = True,
            error_code: Optional[str] = None,
            latency_ms: int = 0,
    ) -> None:
        """任务结束统一落库（失败仅告警，不阻断任务收尾）

        Args:
            success: 本轮是否成功（失败时即使无用量也写审计）
            error_code: 失败错误码
            latency_ms: 本轮耗时
        """
        if not self._user_id:
            return
        if not self.has_usage and success:
            return
        status = ModelCallStatus.OK if success else ModelCallStatus.ERROR
        try:
            if self.has_usage:
                await self._service.record(
                    self._user_id, self._model.model_id,
                    self._requests, self._prompt_tokens, self._completion_tokens,
                )
            await self._service.record_audit(ModelCallAudit(
                user_id=self._user_id,
                model_id=self._model.model_id,
                model_name=self._model.model_name,
                scope=self._model.scope,
                session_id=self._session_id,
                request_count=self._requests,
                prompt_tokens=self._prompt_tokens,
                completion_tokens=self._completion_tokens,
                latency_ms=max(0, latency_ms),
                status=status,
                error_code=error_code,
            ))
        except Exception as e:
            logger.warning(
                "Turn usage flush failed (non-blocking): model=%s err=%s",
                self._model.model_id, e,
            )
