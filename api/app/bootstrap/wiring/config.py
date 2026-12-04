#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
from app.domain.app_config.models.app_config import ThinkingMode
from app.infrastructure.external.llm.factory import create_llm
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


def _build_search_stack(app_config, settings) -> tuple:
    """构建搜索引擎链与正文抓取链(CB轮, 2026-11-06: DeepSeek官方Search/Fetch驱动)

    引擎链: DeepSeek Search → SearXNG 二级降级(Bing已移除)
    抓取链: DeepSeek Fetch(服务端渲染Markdown) → WebContentFetcher(bs4去噪)
    生效条件: search_config.deepseek_search_enabled 且 LLM_API_KEY非空 且
    LLM端点为DeepSeek(api.deepseek.com);任一不满足时回落SearXNG自建实例,
    保证本地开发(无DeepSeek密钥)与生产环境行为均可预期。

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
    llm_base_url = str(app_config.llm_config.base_url or "").lower()
    deepseek_ready = (
        app_config.search_config.deepseek_search_enabled
        and settings.llm_api_key
        and "deepseek.com" in llm_base_url
    )
    if not deepseek_ready:
        return searxng, web_fetcher

    logger.info("Search stack using DeepSeek official Search/Fetch (fallback chain: SearXNG)")
    engine = FallbackSearchEngine(
        primary=DeepSeekSearchEngine(api_key=settings.llm_api_key),
        fallback=searxng,
    )
    fetcher = FallbackContentFetcher(
        primary=DeepSeekContentFetcher(
            api_key=settings.llm_api_key,
            max_chars=app_config.search_config.fetch_max_chars,
        ),
        fallback=web_fetcher,
    )
    return engine, fetcher


def get_file_app_config_repository() -> FileAppConfigRepository:
    """构建文件应用配置仓库(统一入口,注入环境变量敏感字段覆盖)

    LLM API密钥等环境差异敏感配置通过.env注入(LLM_API_KEY/PLANNER_LLM_API_KEY/
    MULTIMODAL_LLM_API_KEY,非空时优先于config.yaml,save时写保护还原文件原值),
    所有消费方必须经此工厂构建,避免散落的直接构造遗漏覆盖参数导致行为不一致。
    """
    return FileAppConfigRepository(
        config_path=settings.app_config_filepath,
        secret_overrides={
            "llm_config.api_key": settings.llm_api_key,
            "planner_llm_config.api_key": settings.planner_llm_api_key,
            "multimodal_llm_config.api_key": settings.multimodal_llm_api_key,
            # E1快慢分级: fast档密钥env注入(未配置时沿用yaml,零行为变化)
            "fast_llm_config.api_key": settings.fast_llm_api_key,
        },
    )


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
    """获取系统设置服务(DB覆盖项读写, 仅超管可写)"""
    return SystemSettingsService(uow_factory=get_uow)


def get_email_configuration_service() -> EmailConfigurationService:
    """Build the protected SMTP configuration application service."""
    return EmailConfigurationService(
        uow_factory=get_uow,
        cipher=get_credential_cipher(),
        sender_factory=SMTPEmailSender,
    )


def _resolve_lightweight_llm_chain():
    """解析轻量LLM档位链(fast→planner→main,同配置去重保序,思考统一关闭)

    蒸馏逐档升级用(二十一轮): 档位API故障(如422)时依次升级重试;
    - 同端点+模型视为重复档(fast与planner常配同模型,重试无意义)
    - 各档以thinking=DISABLED副本构建: 蒸馏是轻量提取任务且路由为同步请求,
      实测thinking ENABLED短轨迹11.9s/真实轨迹超20s超时,DISABLED 2.7s且
      输出标准双括号JSON——关闭思考在质量无损下约束同步时延
    """
    app_config = get_file_app_config_repository().load()
    chain, seen = [], set()
    for config in (app_config.fast_llm_config, app_config.planner_llm_config, app_config.llm_config):
        if config is None:
            continue
        no_think = config.model_copy(update={"thinking_mode": ThinkingMode.DISABLED})
        tier_signature = (
            no_think.provider, str(no_think.base_url), no_think.model_name, no_think.api_key,
        )
        if tier_signature in seen:
            continue
        seen.add(tier_signature)
        chain.append(create_llm(no_think))
    return chain
