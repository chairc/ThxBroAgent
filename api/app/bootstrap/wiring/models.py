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

"""模型目录服务装配。

把平台配置（私网 Base URL 开关、个人模型上限）注入应用服务；
UoW 与仓储实现由基础设施层提供。健康巡检循环也在此持有单例与生命周期钩子。
部署级模型（主/规划/轻快/视觉兜底）统一从模型目录解析，供 Agent、自动化与技能提炼复用。
"""
import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

from app.application.app_config.catalog.model_catalog_service import ModelCatalogService
from app.application.app_config.catalog.model_health_service import ModelHealthService
from app.application.app_config.usage.model_usage_service import ModelUsageService
from app.core.config import get_settings
from app.domain.agents.core.token_counter import TokenCounter
from app.domain.app_config.models.app_config import (
    LLMConfig,
    ThinkingMode,
    derive_vision_fallback_config,
)
from app.domain.app_config.models.llm_model import LLMModel
from app.infrastructure.external.llm.factory import create_llm
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

# 部署级模型缓存时长（秒）：管理端改模型后最迟该时长内生效
_DEPLOYMENT_CACHE_TTL_SECONDS = 30.0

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


@dataclass(frozen=True)
class DeploymentModels:
    """部署级模型集合（主/规划/轻快/视觉兜底）

    Attributes:
        main_llm: 主对话模型实例
        main_config: 主模型运行时配置（搜索栈密钥与 Bot 版本派生基底）
        token_counter: 主模型 token 计数器
        context_window: 主模型上下文窗口
        planner_llm: 规划专用模型（未单独配置时为 None，规划回退主模型）
        fast_llm: 轻量快档模型（未单独配置时由主模型派生：关闭思考、低强度）
        multimodal_llm: 视觉点击兜底模型（无视觉能力时为 None）
    """

    main_llm: Any
    main_config: LLMConfig
    token_counter: TokenCounter
    context_window: int
    planner_llm: Optional[Any]
    fast_llm: Optional[Any]
    multimodal_llm: Optional[Any]


_deployment_cache: Optional[Tuple[float, Optional[DeploymentModels]]] = None
_lightweight_chain_cache: Optional[Tuple[float, List[Any]]] = None


async def _load_official_models() -> List[LLMModel]:
    """读取启用中的官方模型（读取异常按无模型处理）

    Returns:
        官方模型列表（默认模型优先靠前由调用方挑选）
    """
    try:
        async with get_uow() as uow:
            return await uow.llm_model.list_enabled_official()
    except Exception as e:
        logger.warning("Deployment model resolution failed (treated as unconfigured): %s", e)
        return []


def _pick_derived_role(models: List[LLMModel], role: str) -> Optional[LLMModel]:
    """按模型目录中的 derived_role 标记挑选派生模型

    Args:
        models: 官方模型列表
        role: 派生角色（planner/fast/vision）
    """
    for model in models:
        if model.resolved_role == role:
            return model
    return None


def _build_llm(model: LLMModel) -> Any:
    """按目录条目构建 LLM 实例

    Args:
        model: 模型目录条目
    """
    return create_llm(model.to_llm_config())


def _derive_fast_config(main_config: LLMConfig) -> LLMConfig:
    """由主模型配置派生轻量快档配置（关闭思考、低推理强度）

    模型目录未配置独立 fast 档时使用，避免意图分类等一 token 级轻量任务
    回退到开启思考的主模型，额外引入数秒时延并频繁触发分类超时降级。

    Args:
        main_config: 主模型运行时配置

    Returns:
        派生后的轻量快档配置
    """
    return main_config.model_copy(update={
        "thinking_mode": ThinkingMode.DISABLED,
        "reasoning_effort": "low",
    })


async def resolve_deployment_models(force: bool = False) -> Optional[DeploymentModels]:
    """从模型目录解析部署级模型

    优先级：默认官方模型 → 首个启用官方模型；规划/轻快/视觉按 legacy 导入的
    `derived_role` 标记选取，未标记时规划回退主模型、轻快由主模型派生
    （关闭思考）、视觉按主模型能力派生。
    目录中没有任何可用官方模型时返回 None（由调用方按"未配置模型"处理）。

    Args:
        force: 跳过进程内缓存强制重读

    Returns:
        部署级模型集合；无可用模型时为 None
    """
    global _deployment_cache
    now = time.monotonic()
    if not force and _deployment_cache is not None and now - _deployment_cache[0] < _DEPLOYMENT_CACHE_TTL_SECONDS:
        return _deployment_cache[1]

    models = await _load_official_models()
    bundle = _build_deployment(models)
    _deployment_cache = (now, bundle)
    return bundle


def _build_deployment(models: List[LLMModel]) -> Optional[DeploymentModels]:
    """由官方模型列表构建部署级实例集合

    Args:
        models: 启用中的官方模型
    """
    if not models:
        return None
    # 角色记录（分类/规划/视觉）不参与主问答模型选择
    chat_models = [model for model in models if not model.resolved_role]
    if not chat_models:
        return None
    main = next((model for model in chat_models if model.is_default), chat_models[0])
    main_config = main.to_llm_config()
    planner = _pick_derived_role(models, "planner")
    fast = _pick_derived_role(models, "fast")
    vision = _pick_derived_role(models, "vision")

    planner_llm = _build_llm(planner) if planner is not None and planner.id != main.id else None
    fast_llm = _build_llm(fast) if fast is not None and fast.id != main.id else None
    if fast_llm is None:
        # 无独立 fast 档时由主模型派生轻量实例：意图分类/重排等轻任务只需
        # 一个短输出，若用开启思考的主模型会平白多出数秒时延
        fast_llm = create_llm(_derive_fast_config(main_config))
        logger.info(
            "No dedicated fast model, deriving lightweight fast tier from main model [%s] (thinking disabled)",
            main.model_name,
        )
    if vision is not None:
        multimodal_llm = _build_llm(vision)
    elif main.resolved_supports_vision:
        multimodal_llm = create_llm(derive_vision_fallback_config(main_config))
        logger.info(
            "No dedicated vision model, deriving lightweight vision fallback from main model [%s]",
            main.model_name,
        )
    else:
        multimodal_llm = None

    return DeploymentModels(
        main_llm=create_llm(main_config),
        main_config=main_config,
        token_counter=TokenCounter(main.model_name),
        context_window=main.context_window,
        planner_llm=planner_llm,
        fast_llm=fast_llm,
        multimodal_llm=multimodal_llm,
    )


async def resolve_lightweight_llm_chain(force: bool = False) -> List[Any]:
    """解析轻量任务档位链（fast→planner→main，同配置去重保序，思考统一关闭）

    供技能提炼、例程蒸馏与 webhook 语义过滤按档位顺序降级重试。

    Args:
        force: 跳过进程内缓存强制重读

    Returns:
        LLM 实例列表；无可用模型时为空列表
    """
    global _lightweight_chain_cache
    now = time.monotonic()
    if (
        not force
        and _lightweight_chain_cache is not None
        and now - _lightweight_chain_cache[0] < _DEPLOYMENT_CACHE_TTL_SECONDS
    ):
        return _lightweight_chain_cache[1]

    models = await _load_official_models()
    chat_models = [model for model in models if not model.resolved_role]
    fallback = next(
        (m for m in chat_models if m.is_default),
        chat_models[0] if chat_models else None,
    )
    ordered: List[LLMModel] = []
    for model in (
        _pick_derived_role(models, "fast"),
        _pick_derived_role(models, "planner"),
        fallback,
    ):
        if model is not None and model.id not in {item.id for item in ordered}:
            ordered.append(model)

    chain: List[Any] = []
    seen = set()
    for model in ordered:
        config = model.to_llm_config().model_copy(update={"thinking_mode": ThinkingMode.DISABLED})
        signature = (config.provider, str(config.base_url), config.model_name, config.api_key)
        if signature in seen:
            continue
        seen.add(signature)
        try:
            chain.append(create_llm(config))
        except Exception as e:
            logger.warning("Lightweight LLM tier build failed (skipped): %s", e)
    _lightweight_chain_cache = (now, chain)
    return chain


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
    """在应用生命周期内启动健康巡检（重复调用保持单例）"""
    global _health_task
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
