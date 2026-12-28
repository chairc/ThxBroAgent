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

"""浏览器点击异步路径行为特征测试（不依赖真实 Playwright 页面）。"""
from types import SimpleNamespace
from typing import Any, List, Optional
from unittest.mock import AsyncMock

import pytest

from app.infrastructure.external.browser import playwright_browser_interaction as interaction
from app.infrastructure.external.browser.playwright_browser_interaction import (
    PlaywrightBrowserInteractionMixin,
)


class _FakePage:
    """最小页面替身，仅提供点击路径读取的 URL 与状态接口"""

    def __init__(self, url: str) -> None:
        self.url = url
        self.mouse = SimpleNamespace(click=AsyncMock())
        self.state = {"url": url, "title": "首页"}

    async def evaluate(self, _script: str, *_args: Any) -> dict:
        return self.state


class _Harness(PlaywrightBrowserInteractionMixin):
    """注入点击路径协作者的最小测试宿主"""

    def __init__(self, page: _FakePage) -> None:
        self.page = page
        self._snapshot_version = 7
        self._ref_map: dict = {}
        self.resolved: List[Optional[Any]] = []
        self.text_results: List[Optional[Any]] = []
        self.interactable_responses: List[dict] = []
        self.dismiss_result = False
        self.clicks: List[tuple] = []
        self.climbs: List[Any] = []
        self.extract_calls = 0
        self.next_url: Optional[str] = None

    async def _ensure_page(self) -> None:
        return None

    async def _resolve_ref_validated(self, _ref: str) -> Optional[Any]:
        return self.resolved.pop(0) if self.resolved else None

    async def _extract_interactive_elements(self) -> None:
        self.extract_calls += 1

    async def _locate_element_by_text(self, _text: str) -> Optional[Any]:
        return self.text_results.pop(0) if self.text_results else None

    async def _check_element_interactable(self, _element: Any) -> dict:
        if self.interactable_responses:
            return self.interactable_responses.pop(0)
        return {"interactable": True}

    async def _auto_dismiss_blocking_elements(self) -> bool:
        return self.dismiss_result

    async def _climb_to_clickable_ancestor(self, element: Any) -> Any:
        self.climbs.append(element)
        return element

    async def _click_with_retry(
            self, element: Any, target_description: Optional[str] = None,
    ) -> bool:
        self.clicks.append((element, target_description))
        if self.next_url:
            self.page.url = self.next_url
            self.page.state = {"url": self.next_url, "title": "下一页"}
        return True

    async def _post_action_sync(self) -> None:
        return None


@pytest.mark.asyncio
async def test_click_impl_ref_success_reports_navigation():
    page = _FakePage("https://example.com/")
    harness = _Harness(page)
    element = object()
    harness.resolved = [element]
    harness.next_url = "https://example.com/next"

    result = await harness._click_impl(ref=" @e1 ")

    assert result.success is True
    assert harness.clicks == [(element, "@e1")]
    assert result.data["snapshot_version"] == 7
    assert result.data["navigation_info"] == {
        "from_url": "https://example.com/",
        "to_url": "https://example.com/next",
        "title": "下一页",
    }
    assert result.data["page_state"]["url"] == "https://example.com/next"


@pytest.mark.asyncio
async def test_click_impl_stale_ref_falls_back_and_reports_failure():
    page = _FakePage("https://example.com/")
    harness = _Harness(page)
    harness.resolved = [None, None]
    harness._ref_map = {"@e1": {"text": "Left"}}

    result = await harness._click_impl(ref="@e1")

    assert result.success is False
    assert harness.extract_calls == 1
    assert "ref[@e1]对应的元素不存在或已失效" in result.message
    assert "文本[Left]也未找到" in result.message
    assert harness.clicks == []


@pytest.mark.asyncio
async def test_click_impl_ref_disabled_reports_failure():
    page = _FakePage("https://example.com/")
    harness = _Harness(page)
    element = object()
    harness.resolved = [element]
    harness.interactable_responses = [{"interactable": False, "reason": "disabled"}]

    result = await harness._click_impl(ref="@e1")

    assert result.success is False
    assert result.message == "ref[@e1]的元素已被禁用(disabled)"
    assert harness.clicks == []


@pytest.mark.asyncio
async def test_click_impl_occluded_dismissed_retries_ref_click(monkeypatch):
    page = _FakePage("https://example.com/")
    harness = _Harness(page)
    stale, fresh = object(), object()
    harness.resolved = [stale, fresh]
    harness.interactable_responses = [{"interactable": False, "reason": "occluded"}]
    harness.dismiss_result = True

    async def _no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(interaction.asyncio, "sleep", _no_sleep)

    result = await harness._click_impl(ref="@e1")

    assert result.success is True
    assert harness.clicks == [(fresh, "@e1")]
    assert harness.climbs == [fresh]


@pytest.mark.asyncio
async def test_click_impl_text_success_without_ancestor_climb():
    page = _FakePage("https://example.com/")
    harness = _Harness(page)
    element = object()
    harness.text_results = [element]

    result = await harness._click_impl(text="提交")

    assert result.success is True
    assert harness.clicks == [(element, "提交")]
    assert harness.climbs == []


@pytest.mark.asyncio
async def test_click_impl_coordinate_clicks_mouse():
    page = _FakePage("https://example.com/")
    harness = _Harness(page)

    result = await harness._click_impl(coordinate_x=12.5, coordinate_y=34.5)

    assert result.success is True
    page.mouse.click.assert_awaited_once_with(12.5, 34.5)
