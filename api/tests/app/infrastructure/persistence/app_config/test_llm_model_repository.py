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

"""模型目录 ORM 映射、仓储与领域转换单元测试。

覆盖部分唯一索引/外键声明、密钥加密边界、默认互斥语句顺序、
用量原子累加与审计读写映射，以及 `LLMModel.to_llm_config` 参数展开。
"""
from datetime import date, datetime
from typing import Any, List, Optional

import pytest
from sqlalchemy.dialects import postgresql

from app.domain.app_config.models.app_config import ThinkingMode
from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelCallAudit,
    ModelCallStatus,
    ModelHealthStatus,
    ModelProvider,
    ModelScope,
    ModelUsageRow,
    build_api_key_hint,
    to_vision_state_value,
)
from app.infrastructure.persistence.app_config.models.llm_model import (
    LLMCallAuditModel,
    LLMModelModel,
    LLMUsageDailyModel,
)
from app.infrastructure.persistence.app_config.repositories.db_llm_model_repository import (
    DBLLMModelRepository,
    DBLLMUsageRepository,
)


class _FakeResult:
    """SQLAlchemy 结果替身：支持仓储用到的读取形态"""

    def __init__(self, rows: Optional[List[Any]] = None, rowcount: int = 0) -> None:
        self._rows = list(rows or [])
        self.rowcount = rowcount

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> List[Any]:
        return self._rows

    def scalar_one_or_none(self) -> Optional[Any]:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        return self._rows[0]


class _FakeSession:
    """记录写入与执行语句的会话替身"""

    def __init__(self, results: Optional[List[_FakeResult]] = None) -> None:
        self.added: List[Any] = []
        self.executed: List[Any] = []
        self.removed: List[Any] = []
        self._results = list(results or [])

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def delete(self, obj: Any) -> None:
        self.removed.append(obj)

    async def flush(self) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeResult:
        self.executed.append(stmt)
        if self._results:
            return self._results.pop(0)
        return _FakeResult()


def _compiled(stmt: Any) -> str:
    """以 PostgreSQL 方言把语句编译为带字面量的 SQL 文本"""
    return str(stmt.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))


def _index(name: str):
    """按名称取 ORM 索引定义"""
    return {index.name: index for index in LLMModelModel.__table__.indexes}[name]


def _partial_where(name: str) -> str:
    """取部分唯一索引的 WHERE 谓词文本"""
    index = _index(name)
    return str(index.dialect_options["postgresql"]["where"])


def _admin_model(**overrides: Any) -> LLMModel:
    """构造官方模型领域对象"""
    payload = dict(
        scope=ModelScope.OFFICIAL,
        display_name="官方主模型",
        provider=ModelProvider.OPENAI,
        base_url="https://api.deepseek.com",
        model_name="deepseek-flash",
        api_key="sk-test-abcd",
        context_window=128000,
        max_output_tokens=16384,
        supports_vision="auto",
        is_default=True,
    )
    payload.update(overrides)
    return LLMModel(**payload)


def test_tables_and_partial_unique_indexes_declared():
    names = {
        LLMModelModel.__tablename__,
        LLMUsageDailyModel.__tablename__,
        LLMCallAuditModel.__tablename__,
    }
    assert names == {"llm_models", "llm_usage_daily", "llm_call_audit"}

    assert _index("uq_llm_models_official_name").unique
    assert "scope = 'official'" in _partial_where("uq_llm_models_official_name")
    assert _index("uq_llm_models_personal_name").unique
    assert "scope = 'personal'" in _partial_where("uq_llm_models_personal_name")
    assert _index("uq_llm_models_official_default").unique
    assert "is_default" in _partial_where("uq_llm_models_official_default")
    assert _index("uq_llm_models_personal_default").unique
    assert [c.name for c in _index("uq_llm_models_personal_default").columns] == ["owner_user_id"]
    assert "scope = 'personal' AND is_default" in _partial_where("uq_llm_models_personal_default")

    usage_pk = {c.name for c in LLMUsageDailyModel.__table__.primary_key.columns}
    assert usage_pk == {"user_id", "model_id", "usage_date"}


def test_foreign_key_delete_rules():
    model_fks = {
        fk.parent.name: fk.ondelete for fk in LLMModelModel.__table__.foreign_keys
    }
    assert model_fks == {"owner_user_id": "CASCADE"}

    usage_fks = {
        fk.parent.name: fk.ondelete for fk in LLMUsageDailyModel.__table__.foreign_keys
    }
    assert usage_fks == {"user_id": "CASCADE", "model_id": "CASCADE"}

    audit_fks = {
        fk.parent.name: fk.ondelete for fk in LLMCallAuditModel.__table__.foreign_keys
    }
    assert audit_fks == {"model_id": "SET NULL"}


def test_vision_state_value_normalizes_three_states():
    assert to_vision_state_value("auto") == "auto"
    assert to_vision_state_value(True) == "true"
    assert to_vision_state_value(False) == "false"


def test_api_key_hint_only_exposes_suffix():
    assert build_api_key_hint("sk-1234567890abcd") == "****abcd"
    assert build_api_key_hint("abcd") == "****"
    assert build_api_key_hint("") is None


def test_to_llm_config_maps_params_and_capabilities():
    model = _admin_model(
        supports_thinking=False,
        max_output_tokens=4096,
        params={
            "temperature": 0.3,
            "reasoning_effort": "low",
            "max_retries": 3,
            "timeout_seconds": 120,
            "max_concurrency": 8,
            "extra_headers": {"X-Route": "gw"},
            "extra_body": {"top_p": 0.9},
        },
    )

    config = model.to_llm_config()

    assert config.model_name == "deepseek-flash"
    assert config.api_key == "sk-test-abcd"
    assert config.temperature == 0.3
    assert config.max_tokens == 4096
    assert config.context_window == 128000
    assert config.max_retries == 3
    assert config.timeout_seconds == 120
    assert config.max_concurrency == 8
    assert config.extra_headers == {"X-Route": "gw"}
    assert config.extra_body == {"top_p": 0.9}
    # supports_thinking=false 时不注入思考参数
    assert config.thinking_mode is ThinkingMode.OFF


def test_resolved_supports_vision_follows_registry_for_auto():
    assert _admin_model(model_name="deepseek-flash").resolved_supports_vision is True
    assert _admin_model(model_name="deepseek-v4-pro").resolved_supports_vision is False
    assert _admin_model(model_name="unknown-model", supports_vision=True).resolved_supports_vision is True
    assert _admin_model(model_name="gpt-4o", supports_vision=False).resolved_supports_vision is False


@pytest.mark.asyncio
async def test_create_encrypts_api_key_and_keeps_hint():
    session = _FakeSession()
    repo = DBLLMModelRepository(session)

    await repo.create(_admin_model())

    stored = next(obj for obj in session.added if isinstance(obj, LLMModelModel))
    assert stored.api_key_cipher.startswith("enc:v1:")
    assert "sk-test-abcd" not in stored.api_key_cipher
    assert stored.api_key_hint == "****abcd"
    assert stored.supports_vision == "auto"
    assert stored.scope == "official"


@pytest.mark.asyncio
async def test_update_without_key_keeps_existing_cipher():
    existing = LLMModelModel.from_domain(_admin_model(), "enc:v1:key:token")
    existing.api_key_hint = "****abcd"
    session = _FakeSession([_FakeResult([existing])])
    repo = DBLLMModelRepository(session)

    await repo.update(_admin_model(api_key="", display_name="改名后"))

    assert existing.display_name == "改名后"
    assert existing.api_key_cipher == "enc:v1:key:token"
    assert existing.api_key_hint == "****abcd"


@pytest.mark.asyncio
async def test_to_domain_decrypts_key(monkeypatch):
    repo = DBLLMModelRepository(_FakeSession())
    row = LLMModelModel.from_domain(_admin_model(), "enc:v1:key:token")
    monkeypatch.setattr(
        "app.infrastructure.persistence.app_config.repositories.db_llm_model_repository"
        ".decrypt_secret_value",
        lambda value: "sk-test-abcd",
    )

    model = repo._to_domain(row)

    assert model.api_key == "sk-test-abcd"
    assert model.scope is ModelScope.OFFICIAL
    assert model.health_status is ModelHealthStatus.UNKNOWN


@pytest.mark.asyncio
async def test_set_default_clears_siblings_before_setting_flag():
    row = LLMModelModel.from_domain(_admin_model(), None)
    session = _FakeSession([_FakeResult([row])])
    repo = DBLLMModelRepository(session)

    await repo.set_default(row.id)

    assert len(session.executed) == 3  # select + 两条 update
    clear_sql = _compiled(session.executed[1])
    set_sql = _compiled(session.executed[2])
    assert "is_default=false" in clear_sql
    assert "scope" in clear_sql
    assert "is_default=true" in set_sql
    assert row.id in set_sql


@pytest.mark.asyncio
async def test_add_usage_uses_atomic_upsert():
    session = _FakeSession()
    repo = DBLLMUsageRepository(session)

    await repo.add_usage("u1", "m1", date(2026, 12, 9), 1, 100, 50)

    assert len(session.executed) == 1
    sql = _compiled(session.executed[0])
    assert "ON CONFLICT" in sql
    assert "request_count" in sql
    assert "prompt_tokens" in sql
    assert "completion_tokens" in sql


@pytest.mark.asyncio
async def test_get_snapshot_defaults_to_zero_when_absent():
    session = _FakeSession([_FakeResult([])])
    repo = DBLLMUsageRepository(session)

    snapshot = await repo.get_snapshot("u1", "m1", date(2026, 12, 9))

    assert snapshot.request_count == 0
    assert snapshot.total_tokens == 0


@pytest.mark.asyncio
async def test_aggregate_group_by_day_maps_rows():
    session = _FakeSession([_FakeResult([(date(2026, 12, 9), 2, 100, 50)])])
    repo = DBLLMUsageRepository(session)

    rows = await repo.aggregate(date(2026, 12, 1), date(2026, 12, 9), "day")

    assert rows == [ModelUsageRow(
        key="2026-12-09", label="2026-12-09",
        request_count=2, prompt_tokens=100, completion_tokens=50,
    )]
    assert rows[0].total_tokens == 150


@pytest.mark.asyncio
async def test_audit_write_and_list_mapping():
    session = _FakeSession([
        _FakeResult([2]),
        _FakeResult([LLMCallAuditModel(
            id=7, user_id="u1", model_id="m1", model_name="deepseek-flash",
            scope="official", session_id="s1", request_count=1,
            prompt_tokens=10, completion_tokens=5, latency_ms=120,
            status="ok", error_code=None, created_at=datetime(2026, 12, 9, 10, 0, 0),
        )]),
    ])
    repo = DBLLMUsageRepository(session)

    await repo.add_audit(ModelCallAudit(
        user_id="u1", model_id="m1", model_name="deepseek-flash",
        scope=ModelScope.OFFICIAL, status=ModelCallStatus.OK,
    ))
    entries, total = await repo.list_audit(None, None, None, None, 0, 20)

    stored = next(obj for obj in session.added if isinstance(obj, LLMCallAuditModel))
    assert stored.scope == "official"
    assert stored.status == "ok"
    assert stored.created_at is not None

    assert total == 2
    assert entries[0].model_name == "deepseek-flash"
    assert entries[0].scope is ModelScope.OFFICIAL
    assert entries[0].status is ModelCallStatus.OK
    assert entries[0].latency_ms == 120


@pytest.mark.asyncio
async def test_cleanup_audit_returns_deleted_count():
    session = _FakeSession([_FakeResult([], rowcount=3)])
    repo = DBLLMUsageRepository(session)

    deleted = await repo.cleanup_audit(datetime(2026, 11, 9))

    assert deleted == 3
    assert "DELETE FROM llm_call_audit" in _compiled(session.executed[0])
