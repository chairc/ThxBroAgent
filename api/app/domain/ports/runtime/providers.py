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

"""运行期能力端口

应用层与领域层运行期组件通过本模块调用缓存失效、运行时版本、Redis、会话列表
通知、LLM/SSO/本地节点/沙箱/任务回调/异步句柄注册表等能力；具体实现由组合根
`bootstrap/wiring/runtime.py` 在启动时注册，调用方不直接依赖 infrastructure 或
bootstrap。
"""
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Mapping, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuntimeConfigSources:
    """组合根读取的运行期配置原始来源快照

    Attributes:
        memory_config: config.yaml 中 memory_config 原始配置段
        context_state_block_env: 阶段切换压缩相关环境变量原始值
        tool_loading: config.yaml 中 tool_loading 原始配置段
        tool_loading_env: 工具加载模式相关环境变量原始值
    """

    memory_config: Mapping[str, Any] = field(default_factory=dict)
    context_state_block_env: Mapping[str, str] = field(default_factory=dict)
    tool_loading: Mapping[str, Any] = field(default_factory=dict)
    tool_loading_env: Mapping[str, str] = field(default_factory=dict)


_DEFAULT_CONFIG_SOURCES = RuntimeConfigSources()


@dataclass(frozen=True)
class RuntimeProviders:
    """组合根注册的运行期能力集合

    Attributes:
        invalidate_user_tool_config: 失效用户工具配置快照(None 表示全量)
        bump_mcp_runtime_version: 递增 MCP 运行时版本号
        get_redis: 获取 Redis 客户端
        get_uow: 获取请求级 Unit of Work 实例
        notify_session_list_updated: 通知前端会话列表刷新
        get_session_list_cache: 获取会话列表缓存
        create_llm: 按配置构建 LLM 客户端
        create_embedding_service: 构建嵌入服务
        get_oidc_client: 获取 OIDC 客户端单例
        get_online_node: 查询用户在线本地节点
        publish_node_notify: 向本地节点推送桌面通知
        create_local_node_sandbox: 构建本地节点沙箱
        create_task_callback_manager: 构建异步任务回调管理器
        create_async_handle_registry: 构建异步工具句柄注册表
        create_image_compressor: 构建图片压缩器
        create_session_spill_registry: 构建会话级溢出句柄共享登记
        extract_session_memories: 会话终局记忆提取(未注册时为 None)
        load_runtime_config_sources: 读取配置段与环境变量原始来源(未注册时返回空来源)
        load_experiment_config: 读取实验配置内容(未注册时返回 None)
    """

    invalidate_user_tool_config: Callable[[Optional[str]], Awaitable[None]]
    bump_mcp_runtime_version: Callable[[], Awaitable[None]]
    get_redis: Callable[[], Any]
    get_uow: Callable[[], Any]
    notify_session_list_updated: Callable[[Optional[str]], Awaitable[None]]
    get_session_list_cache: Callable[[], Any]
    create_llm: Callable[[Any], Any]
    create_embedding_service: Callable[..., Any]
    get_oidc_client: Callable[[], Any]
    get_online_node: Callable[[str], Awaitable[Optional[dict]]]
    publish_node_notify: Callable[[str, str, str, str], Awaitable[bool]]
    create_local_node_sandbox: Callable[..., Any]
    create_task_callback_manager: Callable[[], Any]
    create_async_handle_registry: Callable[[], Any]
    create_image_compressor: Callable[[], Any]
    create_session_spill_registry: Callable[[], Any]
    extract_session_memories: Optional[Callable[..., Awaitable[None]]] = None
    load_runtime_config_sources: Optional[Callable[[], RuntimeConfigSources]] = None
    load_experiment_config: Optional[Callable[[], Optional[Mapping[str, Any]]]] = None


_providers: Optional[RuntimeProviders] = None


def configure_runtime_providers(providers: RuntimeProviders) -> None:
    """由组合根注册运行期能力实现

    Args:
        providers: 运行期能力集合
    """
    global _providers
    _providers = providers
    logger.info("Runtime capability providers registered")


def _require() -> RuntimeProviders:
    """获取已注册的能力集合

    Returns:
        运行期能力集合

    Raises:
        RuntimeError: 组合根尚未注册实现
    """
    if _providers is None:
        raise RuntimeError(
            "运行期能力提供者未注册: 应由 bootstrap.wiring.runtime 在启动时注册"
        )
    return _providers


def get_redis() -> Any:
    """获取 Redis 客户端"""
    return _require().get_redis()


def get_uow() -> Any:
    """获取请求级 Unit of Work 实例

    Returns:
        满足 `IUnitOfWork` 的实例
    """
    return _require().get_uow()


async def invalidate_user_tool_config(user_id: Optional[str] = None) -> None:
    """失效用户工具配置快照

    Args:
        user_id: 用户 ID；None 表示全量失效
    """
    await _require().invalidate_user_tool_config(user_id)


async def bump_mcp_runtime_version() -> None:
    """递增 MCP 运行时版本号"""
    await _require().bump_mcp_runtime_version()


async def notify_session_list_updated(user_id: Optional[str]) -> None:
    """通知前端会话列表刷新

    Args:
        user_id: 用户 ID
    """
    await _require().notify_session_list_updated(user_id)


def get_session_list_cache() -> Any:
    """获取会话列表缓存"""
    return _require().get_session_list_cache()


def create_llm(config: Any) -> Any:
    """按配置构建 LLM 客户端

    Args:
        config: LLM 配置

    Returns:
        LLM 客户端
    """
    return _require().create_llm(config)


def create_embedding_service(**kwargs: Any) -> Any:
    """构建嵌入服务

    Args:
        **kwargs: 嵌入服务构造参数

    Returns:
        嵌入服务实例
    """
    return _require().create_embedding_service(**kwargs)


def get_oidc_client() -> Any:
    """获取 OIDC 客户端单例"""
    return _require().get_oidc_client()


async def get_online_node(user_id: str) -> Optional[dict]:
    """查询用户在线本地节点

    Args:
        user_id: 用户 ID

    Returns:
        在线节点信息；离线返回 None
    """
    return await _require().get_online_node(user_id)


async def publish_node_notify(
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
    return await _require().publish_node_notify(user_id, event, title, message)


def create_local_node_sandbox(**kwargs: Any) -> Any:
    """构建本地节点沙箱

    Args:
        **kwargs: 沙箱构造参数

    Returns:
        本地节点沙箱实例
    """
    return _require().create_local_node_sandbox(**kwargs)


def create_task_callback_manager() -> Any:
    """构建异步任务回调管理器"""
    return _require().create_task_callback_manager()


def create_async_handle_registry() -> Any:
    """构建异步工具句柄注册表

    Returns:
        满足 `IAsyncHandleRegistry` 的注册表实例
    """
    return _require().create_async_handle_registry()


def create_image_compressor() -> Any:
    """构建图片压缩器

    Returns:
        满足 `IImageCompressor` 的压缩器实例
    """
    return _require().create_image_compressor()


def create_session_spill_registry() -> Any:
    """构建会话级溢出句柄共享登记

    Returns:
        满足 `ISessionSpillRegistry` 的登记实现
    """
    return _require().create_session_spill_registry()


def get_memory_extractor() -> Optional[Callable[..., Awaitable[None]]]:
    """获取会话终局记忆提取器

    Returns:
        提取器可调用对象；组合根未注册时返回 None
    """
    if _providers is None:
        return None
    return _providers.extract_session_memories


def load_runtime_config_sources() -> RuntimeConfigSources:
    """读取运行期配置段与环境变量原始来源

    组合根未注册或未提供配置来源时返回空来源，由调用方按既有默认值降级。

    Returns:
        配置原始来源快照
    """
    if _providers is None:
        return _DEFAULT_CONFIG_SOURCES
    loader = getattr(_providers, "load_runtime_config_sources", None)
    if loader is None:
        return _DEFAULT_CONFIG_SOURCES
    return loader()


def load_experiment_config() -> Optional[Mapping[str, Any]]:
    """读取实验配置内容

    组合根未注册或未提供实验配置时返回 None，由调用方降级到默认预算。

    Returns:
        实验配置映射；缺失返回 None
    """
    if _providers is None:
        return None
    loader = getattr(_providers, "load_experiment_config", None)
    if loader is None:
        return None
    return loader()
