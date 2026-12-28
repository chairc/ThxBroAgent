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

"""浏览器交互剩余职责特征测试：定位回退、输入、选择、滚动与控制台脚本。"""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.infrastructure.external.browser import playwright_browser_action_mixin as action_module
from app.infrastructure.external.browser.playwright_browser_interaction import (
    PlaywrightBrowserInteractionMixin,
)


class _Locator:
    """Playwright locator 最小替身"""

    def __init__(self, elements):
        self.elements = list(elements)

    async def count(self) -> int:
        return len(self.elements)

    @property
    def first(self):
        return self

    async def element_handle(self):
        return self.elements[0] if self.elements else None


class _ActionPage:
    """最小页面替身：按队列返回 evaluate 结果并记录交互调用"""

    def __init__(self, url: str = "https://example.com/") -> None:
        self.url = url
        self.mouse = SimpleNamespace(click=AsyncMock(), move=AsyncMock())
        self.keyboard = SimpleNamespace(press=AsyncMock(), type=AsyncMock())
        self.evaluated = []
        self.evaluate_responses = []
        self.query_results = {}
        self.roles = {}
        self.texts = {}
        self.handle_result = None
        self.interactive_elements_cache = []

    async def evaluate(self, script, *args):
        self.evaluated.append((script, args))
        if self.evaluate_responses:
            response = self.evaluate_responses.pop(0)
            if isinstance(response, Exception):
                raise response
            if callable(response):
                return await response()
            return response
        return {"url": self.url, "title": "测试页"}

    async def query_selector(self, selector):
        value = self.query_results.get(selector)
        if isinstance(value, Exception):
            raise value
        return value

    def get_by_role(self, role, name=None, exact=False):
        return self.roles.get((role, name)) or _Locator([])

    def get_by_text(self, text, exact=False):
        return self.texts.get((text, exact)) or _Locator([])

    async def evaluate_handle(self, _script, _target):
        return SimpleNamespace(as_element=lambda: self.handle_result)


class _Harness(PlaywrightBrowserInteractionMixin):
    """注入交互协作者的最小测试宿主"""

    def __init__(self, page) -> None:
        self.page = page
        self._snapshot_version = 3
        self._ref_map = {}
        self._operation_lock = asyncio.Lock()
        self.logs = []
        self.extract_calls = 0
        self.refresh_cache_calls = 0
        self.post_sync_calls = 0
        self.fail_page = False

    async def _ensure_page(self) -> None:
        if self.fail_page or self.page is None:
            raise RuntimeError("page closed")

    async def _post_action_sync(self) -> None:
        self.post_sync_calls += 1

    async def _extract_interactive_elements(self) -> None:
        self.extract_calls += 1

    async def _refresh_interactive_cache(self) -> None:
        self.refresh_cache_calls += 1

    async def _wait_for_content_ready(self, timeout: int = 5) -> None:
        return None

    def _log_action(self, action, success, duration, **kwargs) -> None:
        self.logs.append((action, success, kwargs))


class _Element:
    """通用元素替身"""

    def __init__(self, tag="div", click=None, fill=None, select_option=None):
        self.tag = tag
        self.click_mock = AsyncMock(side_effect=click)
        self.fill_mock = AsyncMock(side_effect=fill)
        self.select_option_mock = AsyncMock(side_effect=select_option)

    async def evaluate(self, script):
        if "tagName" in script:
            return self.tag
        return None

    async def click(self, **kwargs):
        return await self.click_mock(**kwargs)

    async def fill(self, text):
        return await self.fill_mock(text)

    async def select_option(self, **kwargs):
        return await self.select_option_mock(**kwargs)


def _no_sleep(monkeypatch) -> None:
    async def _sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", _sleep)


# ==================== 定位与工具函数 ====================

@pytest.mark.asyncio
async def test_get_element_by_id_uses_primary_then_semantic_fallback():
    page = _ActionPage()
    harness = _Harness(page)
    assert await harness._get_element_by_id(0) is None

    meta = {"tag": "button", "semanticAttrs": {"aria-label": "Go"}}
    page.interactive_elements_cache = [meta]
    primary = _Element("button")
    page.query_results['[data-manus-id="manus-element-0"]'] = primary
    assert await harness._get_element_by_id(0) is primary

    page.query_results['[data-manus-id="manus-element-0"]'] = None
    semantic = _Element("button")
    page.query_results['button[aria-label="Go"]'] = semantic
    assert await harness._get_element_by_id(0) is semantic

    wrong_tag = _Element("a")
    page.query_results['button[aria-label="Go"]'] = wrong_tag
    assert await harness._get_element_by_id(0) is None

    page.interactive_elements_cache = [{"tag": "button", "text": 'He said "hi"'}]
    page.query_results['[data-manus-id="manus-element-0"]'] = None
    xpath_element = _Element("button")
    xpath_key = 'xpath=//button[contains(., concat("He said ", \'"\', "hi"))]'
    page.query_results[xpath_key] = xpath_element
    assert await harness._get_element_by_id(0) is xpath_element


@pytest.mark.asyncio
async def test_locate_element_by_text_strategy_priority():
    page = _ActionPage()
    harness = _Harness(page)
    role_el = _Element("button")
    page.roles[("button", "Submit")] = _Locator([role_el])
    assert await harness._locate_element_by_text(" Submit ") is role_el

    page = _ActionPage()
    harness = _Harness(page)
    text_el = _Element("span")
    page.texts[("Submit", True)] = _Locator([text_el])
    assert await harness._locate_element_by_text("Submit") is text_el

    page = _ActionPage()
    harness = _Harness(page)
    page.texts[("Submit", False)] = _Locator([_Element(), _Element()])
    page.handle_result = _Element("div")
    assert await harness._locate_element_by_text("Submit") is page.handle_result

    page.roles.clear()
    assert await harness._locate_element_by_text("   ") is None


def test_extract_label_from_ref_text_variants():
    assert PlaywrightBrowserInteractionMixin._extract_label_from_ref_text("[Label:Name]") == "Name"
    assert PlaywrightBrowserInteractionMixin._extract_label_from_ref_text(
        "[Placeholder:Search]",
    ) == "Search"
    assert PlaywrightBrowserInteractionMixin._extract_label_from_ref_text("[No text]") == ""
    assert PlaywrightBrowserInteractionMixin._extract_label_from_ref_text("Left") == "Left"
    assert PlaywrightBrowserInteractionMixin._extract_label_from_ref_text("") == ""


@pytest.mark.asyncio
async def test_climb_to_clickable_ancestor_and_refresh_element(monkeypatch):
    page = _ActionPage()
    harness = _Harness(page)
    parent = _Element("label")
    child = _Element("span")

    async def _child_eval(script):
        if "tagName" in script:
            return "span"
        if "el-radio" in script:
            return parent
        return None

    async def _parent_eval(script):
        return "label"

    child.evaluate = _child_eval
    parent.evaluate = _parent_eval
    assert await harness._climb_to_clickable_ancestor(child) is parent

    button = _Element("button")
    assert await harness._climb_to_clickable_ancestor(button) is button

    calls = []

    async def _locate():
        calls.append("locate")
        return None

    async def _fallback():
        calls.append("fallback")
        return button

    result = await harness._refresh_element(_locate, "text[x]", fallback=_fallback)
    assert result is button
    assert calls == ["locate", "fallback"]
    assert harness.extract_calls == 1


# ==================== 输入与选择 ====================

@pytest.mark.asyncio
async def test_input_impl_stale_ref_falls_back_to_label_and_presses_enter(monkeypatch):
    page = _ActionPage()
    harness = _Harness(page)
    harness._ref_map = {"@e1": {"text": "[Label:Password]"}}
    element = _Element("input")
    page.roles[("button", "Password")] = _Locator([element])
    harness._resolve_ref_validated = AsyncMock(return_value=None)
    _no_sleep(monkeypatch)

    result = await harness._input_impl(
        "secret", True, ref=" @e1 ",
    )

    assert result.success is True
    assert result.data == {"snapshot_version": 3}
    assert harness.extract_calls == 1
    element.click_mock.assert_awaited_once_with()
    page.keyboard.press.assert_any_await("Enter")
    page.keyboard.type.assert_awaited_once_with("secret")
    assert harness.post_sync_calls == 1


@pytest.mark.asyncio
async def test_input_impl_missing_target_and_error_mapping():
    page = _ActionPage()
    harness = _Harness(page)
    result = await harness._input_impl("x", False)
    assert result.success is False
    assert "请提供" in result.message

    page.keyboard.type = AsyncMock(side_effect=RuntimeError("boom"))
    result = await harness._input_impl("x", False, coordinate_x=1.0, coordinate_y=2.0)
    assert result.success is False
    assert result.message == "输入操作失败: boom"
    page.mouse.click.assert_awaited_once_with(1.0, 2.0)


@pytest.mark.asyncio
async def test_input_text_uses_fill_and_js_fallbacks():
    page = _ActionPage()
    harness = _Harness(page)
    element = _Element("input", click=RuntimeError("no click"))
    await PlaywrightBrowserInteractionMixin._input_text_to_element(
        harness, element, "abc",
    )
    element.fill_mock.assert_awaited_once_with("abc")

    page = _ActionPage()
    harness = _Harness(page)
    element = _Element(
        "input",
        click=RuntimeError("no click"),
        fill=RuntimeError("no fill"),
    )
    await PlaywrightBrowserInteractionMixin._input_text_to_element(
        harness, element, "abc",
    )
    assert page.evaluated
    assert "el.value = txt" in page.evaluated[0][0]
    assert page.evaluated[0][1] == (element, "abc")


@pytest.mark.asyncio
async def test_select_option_text_index_value_and_js_paths():
    page = _ActionPage()
    harness = _Harness(page)
    element = _Element("select")
    harness._get_element_by_id = AsyncMock(return_value=element)

    result = await harness._select_option_impl(0, option=1, text="A")
    assert result.success is True
    assert result.data == {"method": "text", "text": "A"}

    element.select_option_mock = AsyncMock(side_effect=[None])
    result = await harness._select_option_impl(0, option=2)
    assert result.data == {"method": "index", "option": 2}

    element.select_option_mock = AsyncMock(side_effect=[RuntimeError("x"), None])
    result = await harness._select_option_impl(0, option=2)
    assert result.data == {"method": "value", "value": "2"}

    page = _ActionPage()
    harness = _Harness(page)
    element = _Element("select", select_option=RuntimeError("always"))
    harness._get_element_by_id = AsyncMock(return_value=element)
    result = await harness._select_option_impl(0, option=2)
    assert result.data == {"method": "js", "value": "2"}
    assert "el.value = val" in page.evaluated[-1][0]


@pytest.mark.asyncio
async def test_select_option_missing_element_or_params():
    page = _ActionPage()
    harness = _Harness(page)
    harness._get_element_by_id = AsyncMock(return_value=None)
    result = await harness._select_option_impl(5, option=1)
    assert result.success is False
    assert result.message == "索引[5]对应的下拉菜单元素不存在"

    element = _Element("select")
    harness._get_element_by_id = AsyncMock(return_value=element)
    result = await harness._select_option_impl(0)
    assert result.success is False
    assert result.message == "请提供option序号或text文本参数"


# ==================== 滚动 ====================

@pytest.mark.asyncio
async def test_scroll_to_text_empty_not_found_and_success(monkeypatch):
    page = _ActionPage()
    harness = _Harness(page)
    result = await harness._scroll_to_text_impl("   ")
    assert result.success is False
    assert result.message == "text参数不能为空"

    page.evaluate_responses = [None]
    result = await harness._scroll_to_text_impl("abc")
    assert result.success is False
    assert "未找到包含文本的元素: abc" in result.message

    _no_sleep(monkeypatch)
    page.evaluate_responses = [
        {"inViewport": True, "text": "abc"},
        {"url": page.url, "title": "T"},
    ]
    result = await harness._scroll_to_text_impl("abc")
    assert result.success is True
    assert result.data == {
        "page_state": {"url": page.url, "title": "T"},
        "matched_text": "abc",
        "target_visible": True,
        "target_text": "abc",
    }
    assert harness.refresh_cache_calls == 1

    page.evaluate_responses = [RuntimeError("boom")]
    result = await harness._scroll_to_text_impl("abc")
    assert result.success is False
    assert result.message == "滚动至文本失败: boom"


@pytest.mark.asyncio
async def test_scroll_up_and_down_prefer_dialog_then_window(monkeypatch):
    _no_sleep(monkeypatch)
    page = _ActionPage()
    harness = _Harness(page)
    page.evaluate_responses = [True, {"url": page.url, "title": "T"}]

    result = await harness.scroll_up(to_top=True)

    assert result.success is True
    assert not any("window.scrollTo" in script for script, _ in page.evaluated)
    assert harness.refresh_cache_calls == 1
    assert harness.logs[-1][0] == "scroll_up"

    page = _ActionPage()
    harness = _Harness(page)
    page.evaluate_responses = [False, None, {"url": page.url, "title": "T"}]
    result = await harness.scroll_down(to_down=True)
    assert result.success is True
    assert any(
        "window.scrollTo(0, document.body.scrollHeight)" in script
        for script, _ in page.evaluated
    )
    assert harness.logs[-1][0] == "scroll_down"

    harness.fail_page = True
    result = await harness.scroll_up()
    assert result.success is False
    assert result.message == "向上滚动失败: page closed"


# ==================== 控制台脚本与基础动作 ====================

@pytest.mark.asyncio
async def test_console_exec_wraps_js_and_ignores_inject_failure():
    page = _ActionPage()
    harness = _Harness(page)
    page.evaluate_responses = [RuntimeError("inject failed"), "Demo"]

    result = await harness.console_exec("return document.title")

    assert result.success is True
    assert result.data == {"result": "Demo"}
    assert "() => { return document.title }" == page.evaluated[-1][0]
    assert harness.logs[-1][0] == "console_exec"


@pytest.mark.asyncio
async def test_console_exec_timeout_and_error_mapping(monkeypatch):
    page = _ActionPage()

    async def _hang():
        await asyncio.sleep(1)

    page.evaluate_responses = [None, _hang]
    harness = _Harness(page)
    monkeypatch.setattr(action_module, "_CONSOLE_EXEC_TIMEOUT", 0.01)

    result = await harness.console_exec("return 1")

    assert result.success is False
    assert result.message.startswith("JS执行超时")

    page = _ActionPage()
    page.evaluate_responses = [None, RuntimeError("boom")]
    harness = _Harness(page)
    result = await harness.console_exec("return 1")
    assert result.success is False
    assert result.message == "JS执行失败: boom"


def test_wrap_js_if_needed_variants():
    wrap = PlaywrightBrowserInteractionMixin._wrap_js_if_needed

    assert wrap("") == ""
    assert wrap("() => 1") == "() => 1"
    assert wrap("async function run() {}") == "async function run() {}"
    assert wrap("return document.title") == "() => { return document.title }"
    assert wrap("const x = 1; return x;") == "() => { const x = 1; return x; }"
    assert wrap("document.title") == "document.title"


@pytest.mark.asyncio
async def test_move_mouse_and_press_key_success_and_error():
    page = _ActionPage()
    harness = _Harness(page)

    move_result = await harness.move_mouse(3.0, 4.0)
    key_result = await harness.press_key("Enter")

    assert move_result.success is True
    page.mouse.move.assert_awaited_once_with(3.0, 4.0)
    assert key_result.success is True
    page.keyboard.press.assert_awaited_once_with("Enter")
    assert harness.post_sync_calls == 1
    assert [log[0] for log in harness.logs] == ["move_mouse", "press_key"]

    harness.fail_page = True
    move_result = await harness.move_mouse(1.0, 2.0)
    key_result = await harness.press_key("Tab")
    assert move_result.success is False
    assert move_result.message == "移动鼠标失败: page closed"
    assert key_result.success is False
    assert key_result.message == "按键操作失败: page closed"


@pytest.mark.asyncio
async def test_wrapper_releases_operation_lock_on_cancel():
    page = _ActionPage()
    harness = _Harness(page)

    async def _cancelled(*_args, **_kwargs):
        raise asyncio.CancelledError()

    harness._input_impl = _cancelled
    with pytest.raises(asyncio.CancelledError):
        await harness.input("x", False)

    assert harness._operation_lock.locked() is False
