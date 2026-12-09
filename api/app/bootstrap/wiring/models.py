#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""模型目录服务装配。

把平台配置（私网 Base URL 开关、个人模型上限）注入应用服务；
UoW 与仓储实现由基础设施层提供。健康巡检循环也在此持有单例与生命周期钩子。
"""
import asyncio
import logging
from typing import Optional

from app.application.app_config.catalog.model_catalog_service import ModelCatalogService
from app.application.app_config.catalog.model_health_service import ModelHealthService
from app.application.app_config.usage.model_usage_service import ModelUsageService
from app.core.config import get_settings
from app.core.features import is_model_catalog_enabled
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

# 巡检周期（秒）：15 分钟一轮，多副本经 Redis SET NX 去重
_HEALTH_PROBE_INTERVAL_SECONDS = 900
# 启动后首轮延迟：避开启动期资源初始化与流量高峰
_HEALTH_PROBE_INITIAL_DELAY_SECONDS = 60
# 锁 TTL 小于巡检周期，避免持锁副本异常退出后长期无人巡检
_HEALTH_PROBE_LOCK_TTL_SECONDS = 840
_HEALTH_PROBE_LOCK_KEY = "llm:model:health:probe"

_health_service: Optional[ModelHealthService] = None
_health_task: Optional[asyncio.Task] = None


def get_model_catalog_service() -> ModelCatalogService:
    """构建模型目录服务"""
    settings = get_settings()
    return ModelCatalogService(
        uow_factory=get_uow,
        allow_private_base_url=settings.model_allow_private_base_url,
        personal_model_limit=settings.model_personal_max_count,
    )


def get_model_usage_service() -> ModelUsageService:
    """构建模型用量服务"""
    return ModelUsageService(uow_factory=get_uow)


def get_model_health_service() -> ModelHealthService:
    """获取健康巡检服务（进程内单例，保留连续失败计数）"""
    global _health_service
    if _health_service is None:
        _health_service = ModelHealthService(
            uow_factory=get_uow,
            catalog_service=get_model_catalog_service(),
        )
    return _health_service


async def _try_acquire_probe_lock() -> bool:
    """获取本轮巡检锁（Redis 异常降级为放行，避免巡检永久停摆）"""
    try:
        return bool(await get_redis().client.set(
            _HEALTH_PROBE_LOCK_KEY, "1", nx=True, ex=_HEALTH_PROBE_LOCK_TTL_SECONDS,
        ))
    except Exception as e:
        logger.warning("Model health probe lock unavailable, running locally: %s", e)
        return True


async def _health_probe_loop() -> None:
    """周期巡检官方模型；失败只记录日志，不中断进程"""
    service = get_model_health_service()
    await asyncio.sleep(_HEALTH_PROBE_INITIAL_DELAY_SECONDS)
    while True:
        try:
            if await _try_acquire_probe_lock():
                await service.run_once()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("Model health probe loop iteration failed (non-blocking): %s", e)
        await asyncio.sleep(_HEALTH_PROBE_INTERVAL_SECONDS)


async def start_model_health_probe() -> None:
    """在应用生命周期内启动健康巡检（模型目录关闭时零行为变化）"""
    global _health_task
    if not is_model_catalog_enabled():
        return
    if _health_task is not None and not _health_task.done():
        return
    _health_task = asyncio.create_task(_health_probe_loop(), name="model-health-probe")


async def stop_model_health_probe() -> None:
    """停止健康巡检"""
    global _health_task
    task = _health_task
    _health_task = None
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        return
    except Exception as e:
        logger.warning("Model health probe shutdown failed (non-blocking): %s", e)
