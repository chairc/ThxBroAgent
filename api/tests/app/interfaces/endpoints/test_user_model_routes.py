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

"""用户端模型路由契约单元测试。

覆盖删除/设默认/启停三个无数据返回的接口：响应 `data` 必须为 `None`，
避免 `Response[None]` 在 FastAPI 响应校验时因默认空字典而 500。
"""
from types import SimpleNamespace

import pytest

from app.interfaces.http.app_config.user_model_routes import (
    delete_my_model,
    set_my_default_model,
    set_my_model_enabled,
)
from app.interfaces.schemas.admin.llm_model import LLMModelEnabledRequest
from app.interfaces.schemas.base import Response


class _FakeModelCatalogService:
    """仅记录调用的模型目录服务替身"""

    def __init__(self) -> None:
        self.calls = []

    async def delete_personal(self, user_id: str, model_id: str) -> None:
        self.calls.append(("delete", user_id, model_id))

    async def set_personal_default(self, user_id: str, model_id: str) -> None:
        self.calls.append(("default", user_id, model_id))

    async def set_personal_enabled(
            self, user_id: str, model_id: str, enabled: bool,
    ) -> None:
        self.calls.append(("enabled", user_id, model_id, enabled))


@pytest.mark.asyncio
async def test_null_data_routes_return_none_for_response_model():
    service = _FakeModelCatalogService()
    user = SimpleNamespace(id="u1")

    results = [
        await delete_my_model("m1", service, user),
        await set_my_default_model("m1", service, user),
        await set_my_model_enabled(
            "m1", LLMModelEnabledRequest(enabled=False), service, user,
        ),
    ]

    for result in results:
        assert result.code == 200
        assert result.data is None
        # FastAPI 用该模型校验响应；data 为 {} 会触发 none_required 校验错误
        assert Response[None].model_validate(result.model_dump()).data is None

    assert service.calls == [
        ("delete", "u1", "m1"),
        ("default", "u1", "m1"),
        ("enabled", "u1", "m1", False),
    ]
