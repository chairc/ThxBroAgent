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

"""Playwright 浏览器对外交互动作 Mixin。

承载 click/input/move_mouse/press_key/select_option/scroll_* 与 console_exec
等对外动作入口，统一加操作锁与耗时指标记录，并保持动作后同步与错误映射。
"""
import asyncio
import re
import time
from typing import Any, Dict, Optional

from app.domain.agents.models.tool_result import ToolResult

from .playwright_browser_fun import (
    GET_PAGE_STATE_FUNC,
    INJECT_CONSOLE_LOGS_FUNC,
    SCROLL_TO_TEXT_FUNC,
)
from .playwright_browser_support import (
    _CONSOLE_EXEC_TIMEOUT,
    _RETURN_STMT_RE,
    _STMT_KEYWORD_RE,
)


class PlaywrightBrowserActionMixin:
    """Playwright 对外交互动作职责"""

    async def click(
            self,
            ref: Optional[str] = None,
            text: Optional[str] = None,
            index: Optional[int] = None,
            coordinate_x: Optional[float] = None,
            coordinate_y: Optional[float] = None,
    ) -> ToolResult:
        """点击页面元素

        Args:
            ref: 引用
            text: 文本内容
            index: 索引
            coordinate_x: coordinate x
            coordinate_y: coordinate y
        """
        start = time.monotonic()
        async with self._operation_lock:
            result = await self._click_impl(ref, text, index, coordinate_x, coordinate_y)
        self._log_action(
            "click", result.success, time.monotonic() - start,
            ref=ref, text=text, index=index, x=coordinate_x, y=coordinate_y,
        )
        return result

    async def input(
        self,
        text: str,
        press_enter: bool,
        ref: Optional[str] = None,
        text_locator: Optional[str] = None,
        index: Optional[int] = None,
        coordinate_x: Optional[float] = None,
        coordinate_y: Optional[float] = None,
    ) -> ToolResult:
        """输入文本

        Args:
            text: 文本内容
            press_enter: 按键 enter
            ref: 引用
            text_locator: 文本定位器
            index: 索引
            coordinate_x: coordinate x
            coordinate_y: coordinate y
        """
        start = time.monotonic()
        async with self._operation_lock:
            result = await self._input_impl(
                text, press_enter, ref, text_locator, index, coordinate_x, coordinate_y,
            )
        self._log_action(
            "input", result.success, time.monotonic() - start,
            ref=ref, index=index, press_enter=press_enter,
        )
        return result

    async def move_mouse(self, coordinate_x: float, coordinate_y: float) -> ToolResult:
        """移动鼠标

        Args:
            coordinate_x: coordinate x
            coordinate_y: coordinate y
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                await self.page.mouse.move(coordinate_x, coordinate_y)
                result = ToolResult(success=True)
            except Exception as e:
                result = ToolResult(success=False, message=f"移动鼠标失败: {str(e)}")
        self._log_action("move_mouse", result.success, time.monotonic() - start, x=coordinate_x, y=coordinate_y)
        return result

    async def press_key(self, key: str) -> ToolResult:
        """模拟按键

        Args:
            key: 键
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                await self.page.keyboard.press(key)
                await self._post_action_sync()
                result = ToolResult(success=True)
            except Exception as e:
                result = ToolResult(success=False, message=f"按键操作失败: {str(e)}")
        self._log_action("press_key", result.success, time.monotonic() - start, key=key)
        return result

    async def select_option(
            self, index: int, option: Optional[int] = None, text: Optional[str] = None,
    ) -> ToolResult:
        """选择选项

        Args:
            index: 索引
            option: 选项
            text: 文本内容
        """
        start = time.monotonic()
        async with self._operation_lock:
            result = await self._select_option_impl(index, option, text)
        self._log_action(
            "select_option", result.success, time.monotonic() - start,
            index=index, option=option, text=text,
        )
        return result

    async def _scroll_dialog(self, direction: str, to_end: bool = False) -> bool:
        """滚动弹窗内容(Element UI/Ant Design弹窗体),返回是否实际滚动了弹窗
        direction: 'down'|'up',to_end: True表示滚动到底/顶。"""
        try:
            scrolled = await self.page.evaluate(
                """(args) => {
                    const dialog = document.querySelector(
                        '.el-dialog__wrapper:not([style*="display: none"]) .el-dialog, ' +
                        '.el-drawer__container:not([style*="display: none"]) .el-drawer, ' +
                        '.ant-modal-wrap:not([style*="display: none"]) .ant-modal'
                    );
                    if (!dialog) return false;
                    const body = dialog.querySelector('.el-dialog__body, .el-drawer__body, .ant-modal-body') || dialog;
                    if (!body) return false;
                    const step = body.clientHeight * 0.8;
                    if (args.to_end) {
                        body.scrollTop = args.direction === 'down' ? body.scrollHeight : 0;
                    } else {
                        body.scrollTop += args.direction === 'down' ? step : -step;
                    }
                    return true;
                }""",
                {"direction": direction, "to_end": to_end},
            )
            return bool(scrolled)
        except Exception:
            return False

    async def scroll_up(self, to_top: Optional[bool] = None) -> ToolResult:
        """向上滚动

        Args:
            to_top: 滚动到顶部
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                # 弹窗打开时优先滚动弹窗内容,否则滚动主窗口
                dialog_scrolled = await self._scroll_dialog("up", to_top or False)
                if not dialog_scrolled:
                    if to_top:
                        await self.page.evaluate("window.scrollTo(0, 0)")
                    else:
                        await self.page.evaluate("window.scrollBy(0, -window.innerHeight)")
                await asyncio.sleep(0.5)
                await self._refresh_interactive_cache()
                state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
                result = ToolResult(success=True, data={"page_state": state})
            except Exception as e:
                result = ToolResult(success=False, message=f"向上滚动失败: {str(e)}")
        self._log_action("scroll_up", result.success, time.monotonic() - start, to_top=to_top)
        return result

    async def scroll_down(self, to_down: Optional[bool] = None) -> ToolResult:
        """向下滚动

        Args:
            to_down: 向下滚动
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                # 弹窗打开时优先滚动弹窗内容,否则滚动主窗口
                dialog_scrolled = await self._scroll_dialog("down", to_down or False)
                if not dialog_scrolled:
                    if to_down:
                        await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    else:
                        await self.page.evaluate("window.scrollBy(0, window.innerHeight)")
                await asyncio.sleep(0.5)
                await self._refresh_interactive_cache()
                state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
                result = ToolResult(success=True, data={"page_state": state})
            except Exception as e:
                result = ToolResult(success=False, message=f"向下滚动失败: {str(e)}")
        self._log_action("scroll_down", result.success, time.monotonic() - start, to_down=to_down)
        return result

    async def _scroll_to_text_impl(self, text: str) -> ToolResult:
        """滚动至包含目标文本的元素(无锁实现)
        通过TreeWalker遍历文本节点定位目标，相比固定像素滚动更精准：
        长页面中目标元素位置不确定，文本匹配滚动一次到位，避免反复试错。
        滚动后刷新交互元素缓存，使新视口内的可交互元素索引可用。

        增强返回(会话252d3f44优化): 携带target_visible和target_text字段,
        让LLM直接确认目标元素是否已进入视口及匹配是否正确,减少冗余browser_view调用。
        """
        target = (text or "").strip()
        if not target:
            return ToolResult(success=False, message="text参数不能为空")
        try:
            await self._ensure_page()
            matched = await self.page.evaluate(SCROLL_TO_TEXT_FUNC, target)
            if not matched:
                return ToolResult(success=False, message=f"未找到包含文本的元素: {target[:50]}")
            await asyncio.sleep(0.5)
            await self._refresh_interactive_cache()
            state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
            # 增强返回: 目标元素视口可见性 + 匹配文本片段,减少LLM额外browser_view确认
            result_data: Dict[str, Any] = {"page_state": state, "matched_text": target}
            if isinstance(matched, dict):
                result_data["target_visible"] = matched.get("inViewport", False)
                result_data["target_text"] = matched.get("text", "")
            return ToolResult(success=True, data=result_data)
        except Exception as e:
            return ToolResult(success=False, message=f"滚动至文本失败: {str(e)}")

    async def scroll_to_text(self, text: str) -> ToolResult:
        """滚动至包含指定文本的元素，长页面精准定位目标位置

        Args:
            text: 文本内容
        """
        start = time.monotonic()
        async with self._operation_lock:
            result = await self._scroll_to_text_impl(text)
        self._log_action("scroll_to_text", result.success, time.monotonic() - start, text=text)
        return result

    async def console_exec(self, javascript: str) -> ToolResult:
        """控制台执行

        Args:
            javascript: JavaScript 代码
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                # SPA内容就绪等待(替代单纯DOM稳定等待):
                # 路由切换中DOM可能短暂稳定(空app div)但execution context未就绪,
                # page.evaluate返回undefined(非异常),LLM误判浏览器故障触发restart。
                # 等待内容就绪确保JS在已渲染页面上执行(会话e5cce96a根因:
                # click导航后"return document.title"返回空→LLM滥用console_exec探测)
                await self._wait_for_content_ready(timeout=5)
                try:
                    await self.page.evaluate(INJECT_CONSOLE_LOGS_FUNC)
                except Exception:
                    pass
                # 智能包装: LLM常发送"return document.title"形式的代码,
                # 但Playwright page.evaluate()在顶层脚本中不支持return语句,
                # 会抛出"Illegal return statement"错误。
                # 检测顶层return并自动包装为箭头函数: () => { <code> }
                wrapped_js = self._wrap_js_if_needed(javascript)
                # 超时保护:防止恶意/超长JS(死循环、巨大计算)阻塞浏览器实例
                try:
                    result_data = await asyncio.wait_for(
                        self.page.evaluate(wrapped_js), timeout=_CONSOLE_EXEC_TIMEOUT,
                    )
                except asyncio.TimeoutError:
                    self._log_action(
                        "console_exec", False, time.monotonic() - start,
                        timeout=_CONSOLE_EXEC_TIMEOUT,
                    )
                    return ToolResult(
                        success=False,
                        message=f"JS执行超时(超过{_CONSOLE_EXEC_TIMEOUT}秒)",
                    )
                result = ToolResult(success=True, data={"result": result_data})
            except Exception as e:
                result = ToolResult(success=False, message=f"JS执行失败: {str(e)}")
        self._log_action("console_exec", result.success, time.monotonic() - start)
        return result

    @staticmethod
    def _wrap_js_if_needed(code: str) -> str:
        """智能包装JavaScript代码,处理顶层return语句与多语句代码

        Playwright的page.evaluate()在顶层脚本中不支持return语句,
        会抛出SyntaxError: Illegal return statement。
        多语句代码(含const/let/var声明)若不以函数形式包裹也会SyntaxError。

        策略:
        1. 代码已是函数形式(以()=>或function开头) → 不包装
        2. 代码包含顶层return语句 → 包装为 () => { <code> }
        3. 多语句代码(含;分隔或换行分隔的多条语句) → 包装为 () => { <code> }
        4. 纯表达式(单条无return) → 不包装,直接作为表达式求值

        检测顶层return: 使用正则匹配return关键字后跟非标识符字符,覆盖所有变体:
        - "return document.title" (空格)  - "return{...}" (花括号,无空格)
        - "return(...)" (括号)           - "return[...]" (方括号)
        会话4b2ad987暴露: 旧版仅检测"return "(带空格),漏掉"return{"等变体导致SyntaxError
        """
        stripped = code.strip()
        if not stripped:
            return code
        # 已是函数形式,无需包装(覆盖三种常见写法: ()=>{...}, () =>{...}, function(){...})
        if (stripped.startswith("()=>")
                or stripped.startswith("() =>")
                or stripped.startswith("function")):
            return code
        # 按换行和分号分割为语句列表(覆盖单行多语句: "const x=1; return x;")
        statements = [s.strip() for s in stripped.replace("\n", ";").split(";") if s.strip()]
        # 检测顶层return: 正则匹配return关键字后跟非标识符字符(覆盖return+/return(/return{/return[等)
        # returnValue等标识符不匹配(\b确保return后是单词边界)
        has_top_level_return = any(
            _RETURN_STMT_RE.match(s) is not None for s in statements
        )
        # 检测多语句: 多条语句,或单条语句以声明关键字开头(const/let/var声明是语句而非表达式)
        is_multi_statement = len(statements) > 1 or (
            len(statements) == 1
            and _STMT_KEYWORD_RE.match(statements[0]) is not None
        )
        if has_top_level_return or is_multi_statement:
            return f"() => {{ {stripped} }}"
        return code
