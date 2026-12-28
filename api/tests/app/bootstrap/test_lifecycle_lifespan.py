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

"""进程生命周期 lifespan 特征测试：启动/关闭顺序、失败降级、迁移与重复关闭。"""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI

import app.core.system_settings as system_settings
from app.bootstrap import lifecycle


def _recorder(events, name, failures):
    async def _impl(*args, **kwargs):
        events.append(name)
        if name in failures:
            raise RuntimeError(f"{name} failed")
        return None

    return AsyncMock(side_effect=_impl)


def _patch_lifecycle(monkeypatch, failures=frozenset(), migration=False):
    events = []
    failures = set(failures)

    settings = SimpleNamespace(
        run_db_migration_on_startup=migration,
        amap_mcp_key="",
    )
    monkeypatch.setattr(lifecycle, "settings", settings)
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)

    def _sync(name):
        def _impl(*args, **kwargs):
            events.append(name)
            if name in failures:
                raise RuntimeError(f"{name} failed")
            return None
        return MagicMock(side_effect=_impl)

    monkeypatch.setattr(lifecycle, "setup_logging", _sync("setup_logging"))
    monkeypatch.setattr(lifecycle, "_seed_mcp_a2a_config", _recorder(events, "seed", failures))

    redis = SimpleNamespace(
        init=_recorder(events, "redis.init", failures),
        shutdown=_recorder(events, "redis.shutdown", failures),
    )
    postgres = SimpleNamespace(
        init=_recorder(events, "postgres.init", failures),
        shutdown=_recorder(events, "postgres.shutdown", failures),
    )
    agent = SimpleNamespace(
        _hibernate_session_sandbox=AsyncMock(),
        _destroy_session_sandbox=AsyncMock(),
        start_zombie_recovery=_recorder(events, "agent.start_zombie_recovery", failures),
        shutdown=_recorder(events, "agent.shutdown", failures),
    )
    ttl = SimpleNamespace(
        start_consumer=_recorder(events, "ttl.start_consumer", failures),
        stop_consumer=_recorder(events, "ttl.stop_consumer", failures),
    )
    scheduler = SimpleNamespace(
        start=_recorder(events, "scheduler.start", failures),
        shutdown=_recorder(events, "scheduler.shutdown", failures),
    )
    subscriber = SimpleNamespace(
        start=_recorder(events, "subscriber.start", failures),
        stop=_recorder(events, "subscriber.stop", failures),
    )
    pubsub_pool = SimpleNamespace(
        shutdown=_recorder(events, "pubsub.shutdown", failures),
    )
    inbound = SimpleNamespace(
        startup_recovery=_recorder(events, "a2a.recovery", failures),
    )
    monkeypatch.setattr(lifecycle, "get_redis", lambda: redis)
    monkeypatch.setattr(lifecycle, "get_postgres", lambda: postgres)
    monkeypatch.setattr(lifecycle, "get_agent_service", AsyncMock(return_value=agent))
    monkeypatch.setattr(lifecycle, "get_sandbox_ttl_manager", lambda: ttl)
    monkeypatch.setattr(lifecycle, "get_task_scheduler", AsyncMock(return_value=scheduler))
    monkeypatch.setattr(lifecycle, "get_mcp_event_subscriber", AsyncMock(return_value=subscriber))
    monkeypatch.setattr(lifecycle, "get_a2a_inbound_service", AsyncMock(return_value=inbound))
    monkeypatch.setattr(lifecycle, "get_session_pubsub_pool", lambda: pubsub_pool)
    monkeypatch.setattr(lifecycle, "get_skill_service", lambda: SimpleNamespace())
    monkeypatch.setattr(
        lifecycle,
        "SkillsPromptCache",
        SimpleNamespace(initialize=_recorder(events, "skills_cache", failures)),
    )

    monkeypatch.setattr(
        lifecycle, "reclaim_orphan_pool_sandboxes",
        _recorder(events, "reclaim_orphans", failures),
    )
    monkeypatch.setattr(
        lifecycle, "init_sandbox_pool",
        _recorder(events, "sandbox_pool.init", failures),
    )
    monkeypatch.setattr(
        lifecycle, "shutdown_sandbox_pool",
        _recorder(events, "sandbox_pool.shutdown", failures),
    )
    monkeypatch.setattr(
        lifecycle, "start_sandbox_ttl_reconcile",
        _recorder(events, "ttl_reconcile.start", failures),
    )
    monkeypatch.setattr(
        lifecycle, "stop_sandbox_ttl_reconcile",
        _recorder(events, "ttl_reconcile.stop", failures),
    )
    monkeypatch.setattr(lifecycle, "start_file_sync_worker", _sync("file_sync.start"))
    monkeypatch.setattr(
        lifecycle, "shutdown_file_sync_worker",
        _recorder(events, "file_sync.stop", failures),
    )
    monkeypatch.setattr(
        lifecycle, "start_account_cleanup_worker",
        _recorder(events, "account_cleanup.start", failures),
    )
    monkeypatch.setattr(
        lifecycle, "stop_account_cleanup_worker",
        _recorder(events, "account_cleanup.stop", failures),
    )
    monkeypatch.setattr(
        lifecycle, "start_queued_execution",
        _recorder(events, "queued.start", failures),
    )
    monkeypatch.setattr(
        lifecycle, "shutdown_queued_execution",
        _recorder(events, "queued.shutdown", failures),
    )
    monkeypatch.setattr(
        lifecycle, "start_model_health_probe",
        _recorder(events, "model_probe.start", failures),
    )
    monkeypatch.setattr(
        lifecycle, "stop_model_health_probe",
        _recorder(events, "model_probe.stop", failures),
    )

    monkeypatch.setattr(
        system_settings, "refresh_system_settings_overlay",
        _recorder(events, "overlay", failures),
    )

    from app.domain.bots.runtime import run_registry

    def _init_registry(**kwargs):
        events.append("run_registry")

    monkeypatch.setattr(run_registry, "init_bot_run_registry", _init_registry)

    from app.infrastructure.external.sandbox import sandbox_cleanup

    class _Cleaner:
        @classmethod
        def from_settings(cls):
            return cls()

        def cleanup(self):
            events.append("sandbox_cleanup")
            return SimpleNamespace(cleaned_count=0, skipped=[], failed=[])

    monkeypatch.setattr(sandbox_cleanup, "SandboxContainerCleaner", _Cleaner)

    lifecycle.Config = MagicMock(side_effect=lambda path: ("config", path))
    lifecycle.command = SimpleNamespace(
        upgrade=MagicMock(
            side_effect=lambda cfg, rev: events.append(("alembic.upgrade", cfg, rev)),
        ),
    )
    return events


@pytest.mark.asyncio
async def test_lifespan_preserves_startup_and_shutdown_order(monkeypatch):
    events = _patch_lifecycle(monkeypatch)

    async with lifecycle.lifespan(FastAPI()):
        events.append("yield")

    assert events == [
        "setup_logging",
        "redis.init",
        "run_registry",
        "postgres.init",
        "seed",
        "overlay",
        "skills_cache",
        "reclaim_orphans",
        "sandbox_pool.init",
        "sandbox_cleanup",
        "ttl.start_consumer",
        "ttl_reconcile.start",
        "file_sync.start",
        "scheduler.start",
        "subscriber.start",
        "agent.start_zombie_recovery",
        "queued.start",
        "account_cleanup.start",
        "model_probe.start",
        "a2a.recovery",
        "yield",
        "account_cleanup.stop",
        "model_probe.stop",
        "queued.shutdown",
        "subscriber.stop",
        "scheduler.shutdown",
        "ttl.stop_consumer",
        "ttl_reconcile.stop",
        "file_sync.stop",
        "sandbox_pool.shutdown",
        "pubsub.shutdown",
        "agent.shutdown",
        "redis.shutdown",
        "postgres.shutdown",
    ]


@pytest.mark.asyncio
async def test_lifespan_continues_when_startup_steps_fail(monkeypatch):
    failures = {
        "overlay",
        "skills_cache",
        "reclaim_orphans",
        "sandbox_pool.init",
        "ttl.start_consumer",
        "ttl_reconcile.start",
        "file_sync.start",
        "scheduler.start",
        "subscriber.start",
        "agent.start_zombie_recovery",
        "queued.start",
        "account_cleanup.start",
        "model_probe.start",
        "a2a.recovery",
    }
    events = _patch_lifecycle(monkeypatch, failures=failures)

    async with lifecycle.lifespan(FastAPI()):
        events.append("yield")

    startup = events[:events.index("yield")]
    shutdown = events[events.index("yield") + 1:]
    assert startup[:5] == [
        "setup_logging", "redis.init", "run_registry", "postgres.init", "seed",
    ]
    assert "a2a.recovery" in startup
    assert shutdown == [
        "account_cleanup.stop",
        "model_probe.stop",
        "queued.shutdown",
        "subscriber.stop",
        "scheduler.shutdown",
        "ttl.stop_consumer",
        "ttl_reconcile.stop",
        "file_sync.stop",
        "sandbox_pool.shutdown",
        "pubsub.shutdown",
        "agent.shutdown",
        "redis.shutdown",
        "postgres.shutdown",
    ]


@pytest.mark.asyncio
async def test_lifespan_migration_reapplies_logging(monkeypatch):
    events = _patch_lifecycle(monkeypatch, migration=True)

    async with lifecycle.lifespan(FastAPI()):
        pass

    assert events[:4] == [
        "setup_logging",
        ("alembic.upgrade", ("config", "alembic.ini"), "head"),
        "setup_logging",
        "redis.init",
    ]


@pytest.mark.asyncio
async def test_lifespan_shutdown_continues_after_failures_and_timeout(monkeypatch):
    failures = {
        "account_cleanup.stop",
        "model_probe.stop",
        "subscriber.stop",
        "ttl.stop_consumer",
        "sandbox_pool.shutdown",
        "agent.shutdown",
    }
    events = _patch_lifecycle(monkeypatch, failures=failures)

    async def _timeout_shutdown(*args, **kwargs):
        events.append("agent.shutdown")
        raise asyncio.TimeoutError

    agent_service = await lifecycle.get_agent_service()
    agent_service.shutdown = AsyncMock(side_effect=_timeout_shutdown)

    async with lifecycle.lifespan(FastAPI()):
        events.append("yield")

    shutdown = events[events.index("yield") + 1:]
    assert shutdown == [
        "account_cleanup.stop",
        "model_probe.stop",
        "queued.shutdown",
        "subscriber.stop",
        "scheduler.shutdown",
        "ttl.stop_consumer",
        "ttl_reconcile.stop",
        "file_sync.stop",
        "sandbox_pool.shutdown",
        "pubsub.shutdown",
        "agent.shutdown",
        "redis.shutdown",
        "postgres.shutdown",
    ]


@pytest.mark.asyncio
async def test_lifespan_repeated_cycles_stay_safe(monkeypatch):
    events = _patch_lifecycle(monkeypatch)

    for _ in range(2):
        async with lifecycle.lifespan(FastAPI()):
            pass

    assert events.count("redis.init") == 2
    assert events.count("redis.shutdown") == 2
    assert events.count("agent.shutdown") == 2
    assert events.count("postgres.shutdown") == 2
