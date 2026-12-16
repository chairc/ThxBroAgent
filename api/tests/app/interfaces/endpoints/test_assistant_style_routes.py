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

"""用户助理风格设置路由契约单元测试。

覆盖默认值读取、部分更新与登录依赖：两条路由都必须声明 `get_current_user_id`，
用户 ID 只取自令牌（不接受请求体传入）。
"""
import inspect
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core.security import get_current_user_id
from app.domain.identity.models.assistant_style import (
    AssistantPersonaPreset,
    AssistantStyle,
    AssistantTone,
)
from app.interfaces.http.user_settings.assistant_style_routes import (
    get_assistant_style,
    update_assistant_style,
)
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.identity.assistant_style import (
    AssistantStyleResponse,
    AssistantStyleUpdateRequest,
)


class _FakeAssistantStyleService:
    """记录调用的风格设置服务替身"""

    def __init__(self) -> None:
        self.style = AssistantStyle()
        self.calls: list[tuple] = []

    async def get(self, user_id: str) -> AssistantStyle:
        self.calls.append(("get", user_id))
        return self.style

    async def update(self, user_id: str, payload: dict) -> AssistantStyle:
        self.calls.append(("update", user_id, payload))
        self.style = AssistantStyle(
            tone=AssistantTone(payload.get("tone", self.style.tone.value)),
            persona_preset=AssistantPersonaPreset(
                payload.get("persona_preset", self.style.persona_preset.value),
            ),
            persona_text=payload.get("persona_text", self.style.persona_text),
            updated_at=datetime(2026, 12, 10, 10, 0, 0),
        )
        return self.style


def _declares_current_user_dependency(route) -> bool:
    parameter = inspect.signature(route).parameters.get("current_user_id")
    return bool(parameter) and parameter.default.dependency is get_current_user_id


def test_both_routes_require_login_and_ignore_body_user_id():
    assert _declares_current_user_dependency(get_assistant_style)
    assert _declares_current_user_dependency(update_assistant_style)
    assert "user_id" not in AssistantStyleUpdateRequest.model_fields


@pytest.mark.asyncio
async def test_get_returns_default_style_payload():
    service = _FakeAssistantStyleService()

    result = await get_assistant_style("u1", service)

    assert isinstance(result, Response)
    assert result.code == 200
    assert result.data.tone == "default"
    assert result.data.persona_preset == "none"
    assert result.data.persona_text == ""
    assert service.calls == [("get", "u1")]


@pytest.mark.asyncio
async def test_update_keeps_omitted_fields_out_of_payload():
    service = _FakeAssistantStyleService()

    result = await update_assistant_style(
        AssistantStyleUpdateRequest(tone="concise"), "u1", service,
    )

    assert result.data.tone == "concise"
    assert service.calls == [("update", "u1", {"tone": "concise"})]


@pytest.mark.asyncio
async def test_response_serializes_updated_at_as_utc_aware_iso():
    service = _FakeAssistantStyleService()

    result = await update_assistant_style(
        AssistantStyleUpdateRequest(tone="warm"), "u1", service,
    )
    payload = result.data.model_dump()

    assert isinstance(payload["updated_at"], datetime)
    parsed = AssistantStyleResponse.model_validate(payload)
    assert parsed.updated_at is not None
    assert parsed.updated_at.tzinfo is not None
    assert AssistantStyleResponse.from_domain(
        SimpleNamespace(tone=AssistantTone.WARM, persona_preset=AssistantPersonaPreset.NONE,
                        persona_text="", updated_at=None),
    ).updated_at is None
