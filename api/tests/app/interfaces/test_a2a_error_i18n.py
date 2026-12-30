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

"""A2A 入站错误 hint 的国际化（按请求语言渲染，开关关闭态保持中文）"""
from typing import Any, Dict

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.interfaces.http.a2a import a2a_inbound_routes as routes


class _FakeTask:
    """最小任务视图：只提供路由读取失败信息所需的 to_public_dict"""

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "id": "t-1",
            "status": "failed",
            "error": {"code": "A2A_TASK_FAILED", "message": "Task execution failed"},
        }


class _FakeService:
    """只实现被测路径依赖的查询方法"""

    async def get_task_status(self, **kwargs: Any) -> _FakeTask:
        return _FakeTask()


def _client(
        monkeypatch: pytest.MonkeyPatch, *, failure_card: bool = True,
) -> TestClient:
    async def _factory() -> _FakeService:
        return _FakeService()

    monkeypatch.setattr(routes, "_service_factory", _factory)
    monkeypatch.setattr(routes, "is_a2a_inbound_enabled", lambda: True)
    monkeypatch.setattr(routes, "is_failure_card_enabled", lambda: failure_card)
    app = FastAPI()
    app.include_router(routes.router, prefix="/api")
    return TestClient(app)


def _poll(client: TestClient, headers: Dict[str, str]) -> Dict[str, Any]:
    response = client.post(
        "/api/a2a/bots/demo/tasks/get", json={"task_id": "t-1"}, headers=headers,
    )
    assert response.status_code == 200
    return response.json()["task"]["error"]


def test_task_error_hint_follows_request_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("I18N_MODE", "on")
    client = _client(monkeypatch)

    en = _poll(client, {"Accept-Language": "en-US"})
    zh = _poll(client, {"Accept-Language": "zh-CN"})
    explicit = _poll(client, {"X-Locale": "zh-CN", "Accept-Language": "en-US"})

    assert "retry later" in en["hint"]
    assert en["suggested_action"] == "retry_later"
    assert "稍后重试" in zh["hint"]
    assert explicit["hint"] == zh["hint"]


def test_task_error_message_follows_request_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("I18N_MODE", "on")
    client = _client(monkeypatch)

    assert _poll(client, {"Accept-Language": "en-US"})["message"] == "Task execution failed"
    assert _poll(client, {"Accept-Language": "zh-CN"})["message"] == "任务执行失败"


def test_inbound_error_message_follows_request_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("I18N_MODE", "on")
    client = _client(monkeypatch)

    def _bad_request(headers: Dict[str, str]) -> Dict[str, Any]:
        response = client.post(
            "/api/a2a/bots/demo/message/send", content=b"not-json", headers=headers,
        )
        assert response.status_code == 400
        return response.json()["error"]

    assert _bad_request({"Accept-Language": "en-US"})["message"] == "Request body must be a JSON object"
    assert _bad_request({"Accept-Language": "zh-CN"})["message"] == "请求体必须是 JSON 对象"


def test_undeclared_language_uses_i18n_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("I18N_MODE", "on")
    assert "retry later" in _poll(_client(monkeypatch), {})["hint"]


def test_legacy_chinese_when_i18n_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("I18N_MODE", "off")
    error = _poll(_client(monkeypatch), {"Accept-Language": "en-US"})
    assert "任务执行失败" in error["hint"]
    assert error["message"] == "任务执行失败"


def test_hint_absent_when_failure_card_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("I18N_MODE", "on")
    error = _poll(
        _client(monkeypatch, failure_card=False), {"Accept-Language": "en-US"},
    )
    assert "hint" not in error and "suggested_action" not in error
