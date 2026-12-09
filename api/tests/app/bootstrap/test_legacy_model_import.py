# -*- coding: utf-8 -*-
"""旧版模型配置导入单元测试。

覆盖四档配置导入、环境变量优先级、幂等跳过、密钥加密与单条失败继续。
"""
from typing import Any, List, Optional

import pytest

from app.bootstrap.legacy_model_import import import_legacy_models
from app.domain.app_config.models.llm_model import LLMModel, ModelScope
from app.infrastructure.persistence.app_config.models.llm_model import (
    LLMCallAuditModel,
    LLMModelModel,
)
from app.infrastructure.persistence.app_config.repositories.db_llm_model_repository import (
    DBLLMModelRepository,
    DBLLMUsageRepository,
)


class _FakeResult:
    """SQLAlchemy 结果替身"""

    def __init__(self, rows: Optional[List[Any]] = None) -> None:
        self._rows = list(rows or [])
        self.rowcount = 0

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> List[Any]:
        return self._rows

    def scalar_one_or_none(self) -> Optional[Any]:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        return self._rows[0]


class _FakeSession:
    """记录写入的会话替身"""

    def __init__(self, results: Optional[List[_FakeResult]] = None) -> None:
        self.added: List[Any] = []
        self.executed: List[Any] = []
        self._results = list(results or [])

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def delete(self, obj: Any) -> None:
        return None

    async def flush(self) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeResult:
        self.executed.append(stmt)
        if self._results:
            return self._results.pop(0)
        return _FakeResult()


class _FakeUow:
    """最小 UoW：只装配模型目录与用量仓储"""

    def __init__(self, session: _FakeSession) -> None:
        self.llm_model = DBLLMModelRepository(session)
        self.llm_usage = DBLLMUsageRepository(session)

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


_LEGACY_YAML = """
llm_config:
  provider: openai
  base_url: https://api.deepseek.com/
  api_key: yaml-main-key-1111
  model_name: deepseek-flash
  temperature: 0.7
  max_tokens: 16384
  thinking_mode: enabled
  reasoning_effort: medium
  context_window: 128000
  max_retries: 5
  timeout_seconds: 300
  supports_image_input: true
  max_concurrency: 100
planner_llm_config: null
fast_llm_config:
  provider: openai
  base_url: https://api.deepseek.com/
  api_key: yaml-fast-key-2222
  model_name: deepseek-flash
  temperature: 0.3
  max_tokens: 4096
  thinking_mode: disabled
  reasoning_effort: low
  context_window: 128000
multimodal_llm_config:
  provider: openai
  base_url: https://api.example.com/
  api_key: yaml-vision-key-3333
  model_name: qwen-vl-max
  temperature: 0.2
  max_tokens: 1024
  thinking_mode: off
  context_window: 32000
"""


def _write_config(tmp_path, content: str) -> str:
    """写入临时 config.yaml"""
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    return str(path)


@pytest.mark.asyncio
async def test_imports_all_sections_with_env_override(tmp_path):
    session = _FakeSession([_FakeResult([])])
    uow = _FakeUow(session)
    path = _write_config(tmp_path, _LEGACY_YAML)

    imported = await import_legacy_models(
        path, lambda: uow,
        environ={"LLM_API_KEY": "env-main-key-9999"},
    )

    assert imported == 3
    rows = [obj for obj in session.added if isinstance(obj, LLMModelModel)]
    assert len(rows) == 3
    by_name = {row.display_name: row for row in rows}
    assert set(by_name) == {"deepseek-flash", "deepseek-flash (fast)", "qwen-vl-max (vision)"}

    main = by_name["deepseek-flash"]
    assert main.is_default is True
    assert main.scope == "official"
    assert main.provider == "openai"
    assert main.api_key_cipher.startswith("enc:v1:")
    assert "env-main-key-9999" not in main.api_key_cipher
    assert main.api_key_hint == "****9999"
    assert main.supports_vision == "true"
    assert main.params["temperature"] == 0.7
    assert "derived_role" not in main.params

    fast = by_name["deepseek-flash (fast)"]
    assert fast.is_default is False
    assert fast.params["derived_role"] == "fast"
    assert fast.api_key_hint == "****2222"

    vision = by_name["qwen-vl-max (vision)"]
    assert vision.params["derived_role"] == "vision"
    assert vision.params["thinking_mode"] == "off"
    assert vision.supports_thinking is False
    assert vision.supports_vision == "auto"

    audit = [obj for obj in session.added if isinstance(obj, LLMCallAuditModel)]
    assert len(audit) == 1
    assert audit[0].model_name == "legacy-import"
    assert audit[0].request_count == 3
    assert audit[0].status == "ok"


@pytest.mark.asyncio
async def test_import_skips_when_table_not_empty(tmp_path):
    existing = LLMModelModel.from_domain(
        LLMModel(
            scope=ModelScope.OFFICIAL,
            display_name="already-there",
            base_url="https://api.deepseek.com",
            model_name="deepseek-flash",
        ),
        None,
    )
    session = _FakeSession([_FakeResult([existing])])
    uow = _FakeUow(session)
    path = _write_config(tmp_path, _LEGACY_YAML)

    imported = await import_legacy_models(path, lambda: uow)

    assert imported == 0
    assert [obj for obj in session.added if isinstance(obj, LLMModelModel)] == []
    assert [obj for obj in session.added if isinstance(obj, LLMCallAuditModel)] == []


@pytest.mark.asyncio
async def test_invalid_section_does_not_block_others(tmp_path):
    content = """
llm_config:
  base_url: https://api.deepseek.com/
  model_name: deepseek-flash
fast_llm_config:
  provider: openai
  model_name: broken-no-url
"""
    session = _FakeSession([_FakeResult([])])
    uow = _FakeUow(session)

    imported = await import_legacy_models(_write_config(tmp_path, content), lambda: uow)

    assert imported == 1
    rows = [obj for obj in session.added if isinstance(obj, LLMModelModel)]
    assert [row.display_name for row in rows] == ["deepseek-flash"]


@pytest.mark.asyncio
async def test_missing_config_file_returns_zero(tmp_path):
    session = _FakeSession()
    uow = _FakeUow(session)

    imported = await import_legacy_models(
        str(tmp_path / "missing.yaml"), lambda: uow,
    )

    assert imported == 0
    assert session.added == []
