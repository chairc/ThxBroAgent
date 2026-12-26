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

"""运行期能力注册：把基础设施实现注册到应用层端口。

组合根职责：应用层只依赖 `app.domain.ports.runtime.providers`，具体实现由本
模块在启动时注册，避免应用层反向依赖 infrastructure 或 bootstrap。

同时承担领域层运行期配置来源的读取（config.yaml / experiments.yaml / 环境变量），
领域侧只接收已解析的原始配置快照并保留默认值与非法输入降级语义。
"""
import logging
import os
from pathlib import Path
from typing import Any, Mapping, Optional

import yaml

from app.domain.ports.runtime.providers import (
    RuntimeConfigSources,
    RuntimeProviders,
    configure_runtime_providers,
)
from app.infrastructure.connector.local_node_bridge import bridge
from app.infrastructure.external.llm.embeddings import EmbeddingService
from app.infrastructure.external.image.image_compressor import ImageCompressorAdapter
from app.infrastructure.external.llm.factory import create_llm
from app.infrastructure.external.sandbox.local_node_sandbox import LocalNodeSandbox
from app.infrastructure.external.sso.oidc_client import get_oidc_client
from app.infrastructure.external.task_callback import RedisStreamTaskCallbackManager
from app.infrastructure.storage.async_handle_registry import RedisAsyncHandleRegistry
from app.infrastructure.storage.mcp_runtime_version import bump_mcp_runtime_version
from app.infrastructure.storage.redis import get_redis
from app.infrastructure.storage.postgres import get_uow as _get_uow
from app.infrastructure.storage.context_spill_registry import SessionSpillRegistry
from app.infrastructure.storage.user_tool_config_cache import invalidate_user_tool_config

logger = logging.getLogger(__name__)


async def _publish_node_notify(
        user_id: str, event: str, title: str, message: str,
) -> bool:
    """向本地节点推送桌面通知

    Args:
        user_id: 用户 ID
        event: 事件名
        title: 通知标题
        message: 通知内容

    Returns:
        是否已投递
    """
    return await bridge.publish_notify(user_id, event, title, message)


def _notify_session_list_updated(user_id: Optional[str]) -> Any:
    """通知会话列表缓存失效(惰性导入,避免注册前加载领域记忆模型)

    Args:
        user_id: 用户 ID；None 表示全量通知

    Returns:
        可等待的通知结果
    """
    from app.infrastructure.storage.session_list_cache import notify_session_list_updated

    return notify_session_list_updated(user_id)


def _get_session_list_cache() -> Any:
    """获取会话列表缓存单例(惰性导入,避免注册前加载领域记忆模型)

    Returns:
        会话列表缓存实例
    """
    from app.infrastructure.storage.session_list_cache import get_session_list_cache

    return get_session_list_cache()


def _create_embedding_service(**kwargs: Any) -> Any:
    """构建嵌入服务

    Args:
        **kwargs: 嵌入服务构造参数

    Returns:
        嵌入服务实例
    """
    return EmbeddingService(**kwargs)


def _create_local_node_sandbox(**kwargs: Any) -> Any:
    """构建本地节点沙箱

    Args:
        **kwargs: 沙箱构造参数

    Returns:
        本地节点沙箱实例
    """
    return LocalNodeSandbox(**kwargs)


def _create_task_callback_manager() -> Any:
    """构建异步任务回调管理器"""
    return RedisStreamTaskCallbackManager()


def _create_async_handle_registry() -> Any:
    """构建异步工具句柄注册表"""
    return RedisAsyncHandleRegistry()


def _create_image_compressor() -> Any:
    """构建图片压缩器"""
    return ImageCompressorAdapter()


def _create_session_spill_registry() -> Any:
    """构建会话级溢出句柄共享登记(Redis 实现,失败时调用方降级进程内)"""
    return SessionSpillRegistry()


async def _extract_session_memories(
        uow_factory: Any,
        session_id: str,
        planner_llm: Any,
        memory_scope: str,
        bot_id: str,
) -> None:
    """会话终局记忆提取(惰性导入应用层, 避免启动期循环依赖)

    Args:
        uow_factory: UnitOfWork 工厂
        session_id: 会话 ID
        planner_llm: 规划 Agent LLM
        memory_scope: 记忆分域
        bot_id: Bot ID
    """
    from app.application.memory.extraction.service import MemoryExtractionService

    await MemoryExtractionService(uow_factory=uow_factory).extract_for_session(
        session_id,
        planner_llm,
        memory_scope=memory_scope,
        bot_id=bot_id,
    )


def _read_app_config_yaml() -> Mapping[str, Any]:
    """读取 APP_CONFIG_FILEPATH 指向的配置文件

    读取/解析失败或顶层不是映射时返回空映射，由调用方按默认值降级。

    Returns:
        config.yaml 顶层映射
    """
    config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _load_runtime_config_sources() -> RuntimeConfigSources:
    """读取领域运行配置的原始来源快照

    Returns:
        memory_config / tool_loading 配置段与环境变量原始值
    """
    loaded = _read_app_config_yaml()
    memory_section = loaded.get("memory_config", {})
    if not isinstance(memory_section, dict):
        memory_section = {}
    tool_loading = loaded.get("tool_loading", {})
    if not isinstance(tool_loading, dict):
        tool_loading = {}
    return RuntimeConfigSources(
        memory_config=memory_section,
        context_state_block_env={
            "enabled": os.environ.get("CONTEXT_STATE_BLOCK_ENABLED", ""),
            "max_chars": os.environ.get("CONTEXT_STATE_BLOCK_MAX_CHARS", ""),
        },
        tool_loading=tool_loading,
        tool_loading_env={
            "mode": os.environ.get("TOOL_LOADING_MODE", ""),
            "groups": os.environ.get("TOOL_LOADING_GROUPS", ""),
        },
    )


def _load_experiment_config() -> Optional[Mapping[str, Any]]:
    """读取实验配置 experiments.yaml

    按既有部署路径顺序探测；文件不存在或解析失败返回 None（降级到默认预算）。

    Returns:
        实验配置映射或 None
    """
    try:
        for config_path in (
            Path("config/experiments.yaml"),
            Path("api/config/experiments.yaml"),
            Path("/app/config/experiments.yaml"),
        ):
            if config_path.exists():
                with open(config_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                    logger.info(f"Experiment config loaded: {config_path}")
                    return data
    except Exception as e:
        logger.debug(f"Experiment config load failed (degraded to default): {e}")
    return None


def register_runtime_providers() -> None:
    """注册运行期能力实现(幂等，可重复调用)"""
    configure_runtime_providers(
        RuntimeProviders(
            invalidate_user_tool_config=invalidate_user_tool_config,
            bump_mcp_runtime_version=bump_mcp_runtime_version,
            get_redis=get_redis,
            get_uow=_get_uow,
            notify_session_list_updated=_notify_session_list_updated,
            get_session_list_cache=_get_session_list_cache,
            create_llm=create_llm,
            create_embedding_service=_create_embedding_service,
            get_oidc_client=get_oidc_client,
            get_online_node=bridge.get_online_node,
            publish_node_notify=_publish_node_notify,
            create_local_node_sandbox=_create_local_node_sandbox,
            create_task_callback_manager=_create_task_callback_manager,
            create_async_handle_registry=_create_async_handle_registry,
            create_image_compressor=_create_image_compressor,
            create_session_spill_registry=_create_session_spill_registry,
            extract_session_memories=_extract_session_memories,
            load_runtime_config_sources=_load_runtime_config_sources,
            load_experiment_config=_load_experiment_config,
        )
    )


register_runtime_providers()
