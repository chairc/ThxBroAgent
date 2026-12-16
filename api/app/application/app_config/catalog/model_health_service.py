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

"""模型健康巡检应用服务。

对启用的官方模型发起最小探活并回写健康状态；连续两次失败才置
`unhealthy`（单次抖动不摘除可用性），成功后立即恢复 `healthy`。
"""
import logging
from datetime import timedelta
from typing import Callable, Dict, Optional

from app.application.app_config.catalog.model_catalog_service import ModelCatalogService
from app.application.errors.exceptions import NotFoundError
from app.core.i18n import localized
from app.core.timeutil import utc_now
from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelHealthStatus,
    ModelProbeResult,
)
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# 连续失败达到该次数才标记 unhealthy（单次网络抖动不摘模型）
_UNHEALTHY_AFTER_FAILURES = 2
# 审计保留天数：随巡检顺带清理，避免单独起清理任务
_DEFAULT_AUDIT_RETENTION_DAYS = 30
# health_error 落库长度上限（与仓储截断保持一致）
_MAX_ERROR_CHARS = 512


class ModelHealthService:
    """官方模型健康巡检与状态回写"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            catalog_service: ModelCatalogService,
            audit_retention_days: int = _DEFAULT_AUDIT_RETENTION_DAYS,
    ) -> None:
        """构造函数

        Args:
            uow_factory: UoW 工厂
            catalog_service: 模型目录服务（复用其探活实现）
            audit_retention_days: 调用审计保留天数
        """
        self._uow_factory = uow_factory
        self._catalog_service = catalog_service
        self._audit_retention_days = audit_retention_days
        # 进程内连续失败计数：仅用于"两次失败才异常"的判定，
        # 进程重启后从 0 重新累计（最迟再一个巡检周期收敛）
        self._failures: Dict[str, int] = {}

    async def probe_model(self, model_id: str) -> ModelProbeResult:
        """手动巡检单个模型并回写健康状态

        Args:
            model_id: 模型 ID

        Returns:
            探活结果

        Raises:
            NotFoundError: 模型不存在
        """
        async with self._uow_factory() as uow:
            model = await uow.llm_model.get(model_id)
        if model is None:
            raise NotFoundError(localized("Model not found"))
        return await self._probe_and_record(model)

    async def run_once(self) -> int:
        """巡检全部启用的官方模型，并顺带清理过期审计

        Returns:
            本次巡检判定为 unhealthy 的模型数量
        """
        async with self._uow_factory() as uow:
            models = await uow.llm_model.list_enabled_official()

        unhealthy = 0
        for model in models:
            try:
                result = await self._probe_and_record(model)
            except Exception as e:
                # 单个模型巡检失败不影响其余模型
                logger.warning("Model health probe failed: model=%s err=%s", model.model_name, e)
                continue
            if not result.success and model.health_status is ModelHealthStatus.UNHEALTHY:
                unhealthy += 1

        await self._cleanup_audit()
        logger.info(
            "Model health check finished: total=%s unhealthy=%s", len(models), unhealthy,
        )
        return unhealthy

    async def _probe_and_record(self, model: LLMModel) -> ModelProbeResult:
        """执行探活并回写状态

        Args:
            model: 待巡检模型
        """
        result = await self._catalog_service.probe(model)
        await self._apply_result(model, result)
        return result

    async def _apply_result(self, model: LLMModel, result: ModelProbeResult) -> None:
        """按探活结果更新连续失败计数与健康状态

        Args:
            model: 待巡检模型
            result: 探活结果
        """
        now = utc_now()
        if result.success:
            self._failures.pop(model.id, None)
            status = ModelHealthStatus.HEALTHY
            error: Optional[str] = None
        else:
            failures = self._failures.get(model.id, 0) + 1
            self._failures[model.id] = failures
            status = (
                ModelHealthStatus.UNHEALTHY
                if failures >= _UNHEALTHY_AFTER_FAILURES
                else model.health_status
            )
            error = (result.message or "")[:_MAX_ERROR_CHARS] or None

        async with self._uow_factory() as uow:
            await uow.llm_model.update_health(model.id, status, now, error)
        # 同步内存对象，便于调用方读取最新状态（本次进程内不再回查数据库）
        model.health_status = status
        model.health_checked_at = now
        model.health_error = error

    async def _cleanup_audit(self) -> None:
        """删除超过保留期的调用审计（失败仅告警）"""
        cutoff = utc_now() - timedelta(days=self._audit_retention_days)
        try:
            async with self._uow_factory() as uow:
                removed = await uow.llm_usage.cleanup_audit(cutoff)
            if removed:
                logger.info("Model call audit cleaned up: removed=%s", removed)
        except Exception as e:
            logger.warning("Model call audit cleanup failed (non-blocking): %s", e)
