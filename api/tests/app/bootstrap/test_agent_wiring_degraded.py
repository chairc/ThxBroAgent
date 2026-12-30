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

"""AgentService 降级装配测试。

未配置官方模型（仅个人模型）时装配不得抛错，主对话依赖每轮模型解析；
搜索栈缺少主模型配置时回落 SearXNG/WebContentFetcher。
"""
from types import SimpleNamespace

import pytest

from app.bootstrap.wiring import agents as agents_wiring
from app.bootstrap.wiring import config as config_wiring
from app.domain.app_config.models.app_config import (
    A2AConfig,
    AgentConfig,
    AppConfig,
    MCPConfig,
)


class _FakeAgentService:
    """捕获构造参数并跳过真实资源初始化的 AgentService 替身"""

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs


@pytest.mark.asyncio
async def test_build_agent_service_without_official_models(monkeypatch):
    """无官方部署模型时服务仍可构建，主对话回落每轮个人模型解析"""
    captured_search_configs = []

    def _build_search_stack(app_config, main_llm_config):
        captured_search_configs.append(main_llm_config)
        return "search-engine", "content-fetcher"

    async def _load_mcp_config():
        return MCPConfig()

    async def _load_a2a_config():
        return A2AConfig()

    async def _no_deployment():
        return None

    monkeypatch.setattr(agents_wiring, "AgentService", _FakeAgentService)
    monkeypatch.setattr(
        agents_wiring,
        "get_file_app_config_repository",
        lambda: SimpleNamespace(
            load=lambda: AppConfig(agent_config=AgentConfig()),
            signature=lambda: "sig",
        ),
    )
    monkeypatch.setattr(agents_wiring, "_load_mcp_config_from_db", _load_mcp_config)
    monkeypatch.setattr(agents_wiring, "_load_a2a_config_from_db", _load_a2a_config)
    monkeypatch.setattr(agents_wiring, "resolve_deployment_models", _no_deployment)
    monkeypatch.setattr(agents_wiring, "get_model_usage_service", lambda: object())
    monkeypatch.setattr(agents_wiring, "get_file_storage", lambda: object())
    monkeypatch.setattr(agents_wiring, "_build_search_stack", _build_search_stack)
    monkeypatch.setattr(agents_wiring, "get_redis", lambda: object())
    monkeypatch.setattr(agents_wiring, "get_prompt_cache", lambda: None)
    monkeypatch.setattr(agents_wiring, "get_sandbox_pool", lambda: None)
    monkeypatch.setattr(agents_wiring, "get_redis_session_lock", lambda: None)
    monkeypatch.setattr(agents_wiring, "get_sandbox_ttl_manager", lambda: None)
    monkeypatch.setattr(agents_wiring, "get_skill_service", lambda: object())
    monkeypatch.setattr(agents_wiring, "get_file_sync_worker", lambda: None)
    monkeypatch.setattr(agents_wiring, "get_knowledge_service", lambda: object())
    monkeypatch.setattr(
        agents_wiring,
        "get_mcp_service_token_service",
        lambda: SimpleNamespace(get_valid_token=lambda: None),
    )
    monkeypatch.setattr(agents_wiring, "get_credit_service", lambda: None)

    service = await agents_wiring._build_agent_service()

    assert isinstance(service, _FakeAgentService)
    kwargs = service.kwargs
    assert kwargs["llm"] is None
    assert kwargs["planner_llm"] is None
    assert kwargs["fast_llm"] is None
    assert kwargs["multimodal_llm"] is None
    assert kwargs["token_counter"] is None
    assert kwargs["context_window"] == 64000
    assert kwargs["llm_config"] is None
    assert kwargs["turn_model_resolver"] is not None
    assert kwargs["search_engine"] == "search-engine"
    assert captured_search_configs == [None]


@pytest.mark.asyncio
async def test_degraded_singleton_rebuilds_when_official_model_appears(monkeypatch):
    """降级单例在官方模型就绪后不再复用，触发重建恢复部署级档位"""
    monkeypatch.setattr(agents_wiring, "_agent_service_singleton", object())
    monkeypatch.setattr(agents_wiring, "_agent_service_config_signature", "sig")
    monkeypatch.setattr(agents_wiring, "_agent_service_degraded", True)

    async def _no_deployment():
        return None

    async def _deployment_ready():
        return object()

    monkeypatch.setattr(agents_wiring, "resolve_deployment_models", _no_deployment)
    assert await agents_wiring._can_reuse_agent_service("sig") is True

    monkeypatch.setattr(agents_wiring, "resolve_deployment_models", _deployment_ready)
    assert await agents_wiring._can_reuse_agent_service("sig") is False


def test_build_search_stack_without_main_model_falls_back(monkeypatch):
    monkeypatch.setattr(
        config_wiring, "WebContentFetcher", lambda **kwargs: "web-fetcher",
    )
    monkeypatch.setattr(config_wiring, "SearXNGSearchEngine", lambda: "searxng")
    app_config = AppConfig(agent_config=AgentConfig())

    engine, fetcher = config_wiring._build_search_stack(app_config, None)

    assert engine == "searxng"
    assert fetcher == "web-fetcher"
