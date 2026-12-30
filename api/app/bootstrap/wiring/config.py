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

"""应用配置与文件配置仓库的装配（config.yaml + DB 覆盖）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import Optional

from app.application.app_config.service import AppConfigService
from app.application.admin.settings.service import SystemSettingsService
from app.application.admin.settings.email_service import EmailConfigurationService
from app.infrastructure.external.email.smtp_sender import SMTPEmailSender
from app.infrastructure.security.credential_cipher import get_credential_cipher
from app.core.config import get_settings
from app.infrastructure.external.search.content_fetcher import WebContentFetcher
from app.infrastructure.external.search.deepseek_search import (
    DeepSeekContentFetcher,
    DeepSeekSearchEngine,
    FallbackContentFetcher,
)
from app.infrastructure.external.search.fallback_search import FallbackSearchEngine
from app.infrastructure.external.search.searxng_search import SearXNGSearchEngine
from app.infrastructure.persistence.app_config.repositories.file_app_config_repository import (
    FileAppConfigRepository,
)
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis
from app.infrastructure.storage.session_prompt_cache import SessionPromptCache

logger = logging.getLogger(__name__)
settings = get_settings()


def _build_search_stack(app_config, main_llm_config) -> tuple:
    """构建搜索引擎链与正文抓取链(CB轮, 2026-11-06: DeepSeek官方Search/Fetch驱动)

    引擎链: DeepSeek Search → SearXNG 二级降级(Bing已移除)
    抓取链: DeepSeek Fetch(服务端渲染Markdown) → WebContentFetcher(bs4去噪)
    生效条件: search_config.deepseek_search_enabled 且主模型密钥非空 且
    主模型端点为DeepSeek(api.deepseek.com);任一不满足时回落SearXNG自建实例,
    保证本地开发(无DeepSeek密钥)与生产环境行为均可预期。

    Args:
        app_config: 应用配置
        main_llm_config: 模型目录解析出的主模型运行时配置;无官方模型时为 None

    Returns:
        (search_engine, content_fetcher) 二元组
    """
    web_fetcher = WebContentFetcher(
        timeout=app_config.search_config.fetch_timeout,
        max_retries=app_config.search_config.fetch_max_retries,
        max_chars=app_config.search_config.fetch_max_chars,
        max_concurrency=app_config.search_config.fetch_max_concurrency,
        connect_timeout=app_config.search_config.fetch_connect_timeout,
        host_failure_threshold=app_config.search_config.fetch_host_failure_threshold,
        host_cooldown_seconds=app_config.search_config.fetch_host_cooldown_seconds,
        host_denylist=app_config.search_config.fetch_host_denylist,
    )
    searxng = SearXNGSearchEngine()
    # base_url 可能是 pydantic HttpUrl 类型(非str),统一 str() 后再小写比较
    llm_base_url = str(main_llm_config.base_url or "").lower() if main_llm_config else ""
    deepseek_ready = (
        main_llm_config is not None
        and app_config.search_config.deepseek_search_enabled
        and main_llm_config.api_key
        and "deepseek.com" in llm_base_url
    )
    if not deepseek_ready:
        return searxng, web_fetcher

    logger.info("Search stack using DeepSeek official Search/Fetch (fallback chain: SearXNG)")
    engine = FallbackSearchEngine(
        primary=DeepSeekSearchEngine(api_key=main_llm_config.api_key),
        fallback=searxng,
    )
    fetcher = FallbackContentFetcher(
        primary=DeepSeekContentFetcher(
            api_key=main_llm_config.api_key,
            max_chars=app_config.search_config.fetch_max_chars,
        ),
        fallback=web_fetcher,
    )
    return engine, fetcher


def get_file_app_config_repository() -> FileAppConfigRepository:
    """构建文件应用配置仓库(统一入口)

    模型配置已迁到数据库模型目录，文件仅承载 Agent/搜索等非模型配置；
    所有消费方必须经此工厂构建，避免散落的直接构造导致行为不一致。
    """
    return FileAppConfigRepository(config_path=settings.app_config_filepath)


# 模块级单例: 会话级提示词缓存(进程内共享,L1内存+L2 Redis)
# 避免重复读取配置与重复获取Redis连接;首次调用惰性初始化,后续直接复用
# 使用哨兵对象区分"未初始化"与"初始化为None(配置关闭/Redis不可用)",避免重复读配置
_PROMPT_CACHE_UNINITIALIZED = object()  # 哨兵: 尚未初始化
_prompt_cache_singleton: Optional[SessionPromptCache] = _PROMPT_CACHE_UNINITIALIZED  # type: ignore[assignment]


def get_prompt_cache() -> Optional[SessionPromptCache]:
    """获取会话级提示词缓存单例(可选,L1内存+L2 Redis)

    持久化MCP搜索/描述结果、Skills技能指南、A2A Agent卡片到Redis,
    避免长会话中LLM上下文压缩遗忘后重复search/describe,降低token消耗。
    配置未启用或Redis不可用时返回None,调用方降级为纯内存缓存。

    单例语义: 进程内共享同一实例,L1内存缓存跨组件复用(如SkillService与MCPTool);
    None结果同样缓存(通过哨兵区分),避免配置未启用时每次调用都重复读取配置文件。
    """
    global _prompt_cache_singleton
    if _prompt_cache_singleton is not _PROMPT_CACHE_UNINITIALIZED:
        return _prompt_cache_singleton  # 已初始化(可能是None或有效实例)

    # 首次初始化: 读取配置并构建缓存实例
    # 注意: 直接使用FileAppConfigRepository.load()加载配置(与get_agent_service保持一致),
    # AppConfigService是配置服务层,不暴露load方法
    app_config = get_file_app_config_repository().load()
    cache_config = app_config.session_prompt_cache_config
    if not cache_config.enabled:
        _prompt_cache_singleton = None  # 配置关闭,缓存None结果
        logger.info("Session-level prompt cache disabled (config enabled=false), falling back to in-memory only")
        return None
    try:
        redis_client = get_redis()
        _prompt_cache_singleton = SessionPromptCache(
            redis_client=redis_client,
            ttl=cache_config.ttl_seconds,
            key_prefix=cache_config.key_prefix,
            enabled=cache_config.enabled,
        )
        logger.info(
            f"Session-level prompt cache enabled: ttl={cache_config.ttl_seconds}s, "
            f"key_prefix={cache_config.key_prefix}"
        )
        return _prompt_cache_singleton
    except Exception as e:
        logger.warning(f"Session-level prompt cache initialization failed, falling back to in-memory only: {e}")
        _prompt_cache_singleton = None
        return None


def get_app_config_service() -> AppConfigService:
    """获取应用配置服务(MCP/A2A配置从DB读写,LLM/Agent配置从文件读写)"""
    logger.info("Loading AppConfigService")
    file_app_config_repository = get_file_app_config_repository()
    return AppConfigService(
        app_config_repository=file_app_config_repository,
        uow_factory=get_uow,
        prompt_cache=get_prompt_cache(),
    )


def get_system_settings_service() -> SystemSettingsService:
    """获取系统设置服务(DB覆盖项读写, 写权限由调用方路由策略决定)"""
    return SystemSettingsService(uow_factory=get_uow)


def get_email_configuration_service() -> EmailConfigurationService:
    """Build the protected SMTP configuration application service."""
    return EmailConfigurationService(
        uow_factory=get_uow,
        cipher=get_credential_cipher(),
        sender_factory=SMTPEmailSender,
    )



