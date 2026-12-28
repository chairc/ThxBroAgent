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

"""Playwright 浏览器输入与下拉选择 Mixin。

承载三级输入策略（键盘→fill→JS）、输入参数分支与快照刷新回退，
以及下拉选择的 text→index→value→JS 四级容错。
"""
import asyncio
import logging
from typing import Optional

from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)


class PlaywrightBrowserInputMixin:
    """Playwright 文本输入与选项选择职责"""

    async def _input_text_to_element(self, element, text: str) -> None:
        """对指定元素执行三级输入策略(keyboard→fill→JS)
        keyboard.type优先:模拟真实键盘输入触发完整事件链(keydown/input/keyup),Angular/Element/React均兼容;
        fill次选:Playwright原生fill快速但可能绕过框架监听器;
        JS兜底:补全keyup+blur事件,兼容NgZone变更检测。"""
        try:
            # 策略1: 模拟真实键盘输入(click→全选→删除→type),触发完整事件链,框架兼容性最好
            await element.click()
            await self.page.keyboard.press("Control+a")
            await self.page.keyboard.press("Backspace")
            await self.page.keyboard.type(text)
        except Exception:
            try:
                # 策略2: Playwright原生fill,快速但可能绕过框架监听器
                await element.fill(text)
            except Exception:
                # 策略3: JS赋值+完整事件序列(input+change+keyup+blur),兼容Angular/Element NgZone变更检测
                await self.page.evaluate(
                    """(el, txt) => {
                        el.focus();
                        el.value = txt;
                        el.dispatchEvent(new Event('input', {bubbles: true}));
                        el.dispatchEvent(new Event('change', {bubbles: true}));
                        el.dispatchEvent(new KeyboardEvent('keyup', {bubbles: true}));
                        el.dispatchEvent(new Event('blur', {bubbles: true}));
                    }""",
                    element, text,
                )

    async def _input_impl(
            self,
            text: str,
            press_enter: bool,
            ref: Optional[str] = None,
            text_locator: Optional[str] = None,
            index: Optional[int] = None,
            coordinate_x: Optional[float] = None,
            coordinate_y: Optional[float] = None,
    ) -> ToolResult:
        """输入实现(无锁)，三级输入策略(keyboard→fill→JS)+快照版本校验
        参数优先级: ref > text_locator > coordinate > index。
        ref为accessibility tree语义引用(最稳定),text_locator为文本定位兜底。"""
        await self._ensure_page()
        try:
            if ref is not None and ref.strip():
                # ref分支: 增强解析(data-manus-id+tag校验+语义回退,防SPA重渲染错位)
                ref_str = ref.strip()
                element = await self._resolve_ref_validated(ref_str)
                if not element:
                    version_before = self._snapshot_version
                    await self._extract_interactive_elements()
                    element = await self._resolve_ref_validated(ref_str)
                    if not element:
                        # 最终回退: 用ref_map中缓存的文本语义定位(与_click_impl同理,
                        # SPA重渲染后ref号漂移。input的text格式为[Label:xxx],需提取标签)
                        ref_text = (self._ref_map.get(ref_str, {}) or {}).get("text", "")
                        search_text = self._extract_label_from_ref_text(ref_text)
                        if search_text:
                            logger.info(f"input ref[{ref_str}] stale, falling back to text locator [{search_text}]")
                            element = await self._locate_element_by_text(search_text)
                        if not element:
                            return ToolResult(
                                success=False,
                                message=f"ref[{ref_str}]对应的输入元素不存在或已失效"
                                        + (f",文本[{search_text}]也未找到" if search_text else ""),
                            )
                        logger.info(f"input ref[{ref_str}] located successfully via text fallback")
                    if self._snapshot_version != version_before and self._snapshot_version > 0:
                        logger.info(f"input ref[{ref_str}] triggered snapshot refresh (v{version_before}->v{self._snapshot_version})")
                await self._input_text_to_element(element, text)
            elif text_locator is not None and text_locator.strip():
                # text_locator分支: 通过文本语义定位输入元素(适用于输入框带label/placeholder场景)
                element = await self._locate_element_by_text(text_locator)
                if not element:
                    version_before = self._snapshot_version
                    await self._extract_interactive_elements()
                    element = await self._locate_element_by_text(text_locator)
                    if not element:
                        return ToolResult(success=False, message=f"未找到文本为[{text_locator}]的输入元素")
                    if self._snapshot_version != version_before and self._snapshot_version > 0:
                        logger.info(f"input text_locator [{text_locator}] triggered snapshot refresh (v{version_before}->v{self._snapshot_version})")
                await self._input_text_to_element(element, text)
            elif coordinate_x is not None and coordinate_y is not None:
                await self.page.mouse.click(coordinate_x, coordinate_y)
                await asyncio.sleep(0.2)
                await self.page.keyboard.type(text)
            elif index is not None:
                element = await self._get_element_by_id(index)
                if not element:
                    # 索引可能过期，刷新后重试一次
                    version_before = self._snapshot_version
                    await self._extract_interactive_elements()
                    element = await self._get_element_by_id(index)
                    if not element:
                        return ToolResult(success=False, message=f"索引{index}对应的输入元素不存在")
                    if self._snapshot_version != version_before and self._snapshot_version > 0:
                        logger.info(f"input index {index} triggered snapshot refresh (v{version_before}->v{self._snapshot_version})")
                await self._input_text_to_element(element, text)
            else:
                return ToolResult(success=False, message="请提供ref、text_locator、index或coordinate_x/coordinate_y参数")

            if press_enter:
                await self.page.keyboard.press("Enter")

            await self._post_action_sync()
            return ToolResult(success=True, data={"snapshot_version": self._snapshot_version})
        except Exception as e:
            return ToolResult(success=False, message=f"输入操作失败: {str(e)}")

    async def _select_option_impl(
            self, index: int, option: Optional[int] = None, text: Optional[str] = None,
    ) -> ToolResult:
        """下拉选项选择实现(无锁)，支持按文本与按序号两种模式
        text优先(更直观、LLM推理步骤少)，回退到option序号。
        容错策略：按text→按index→按value→JS赋值+事件派发。"""
        await self._ensure_page()
        try:
            element = await self._get_element_by_id(index)
            if not element:
                return ToolResult(success=False, message=f"索引[{index}]对应的下拉菜单元素不存在")

            # 策略1: 按文本选择(优先，LLM直接读选项文本无需数序号)
            if text:
                try:
                    await element.select_option(label=text)
                    await self._post_action_sync()
                    return ToolResult(success=True, data={"method": "text", "text": text})
                except Exception:
                    pass

            # 策略2: 按序号选择(原生select index参数)
            if option is not None:
                try:
                    await element.select_option(index=option)
                    await self._post_action_sync()
                    return ToolResult(success=True, data={"method": "index", "option": option})
                except Exception:
                    pass

                # 策略3: 按值选择(部分自定义组件以value匹配)
                try:
                    await element.select_option(value=str(option))
                    await self._post_action_sync()
                    return ToolResult(success=True, data={"method": "value", "value": str(option)})
                except Exception:
                    pass

            # 策略4: JS赋值+事件派发(兼容自定义下拉组件)
            target_value = text if text else str(option) if option is not None else None
            if target_value:
                try:
                    await self.page.evaluate(
                        """(el, val) => {
                            el.value = val;
                            el.dispatchEvent(new Event('change', {bubbles: true}));
                            el.dispatchEvent(new Event('input', {bubbles: true}));
                        }""",
                        element, target_value,
                    )
                    await self._post_action_sync()
                    return ToolResult(success=True, data={"method": "js", "value": target_value})
                except Exception as e:
                    return ToolResult(
                        success=False,
                        message=f"选择下拉菜单选项失败(已尝试4种策略): {str(e)}",
                    )

            return ToolResult(success=False, message="请提供option序号或text文本参数")
        except Exception as e:
            return ToolResult(success=False, message=f"选择下拉菜单选项失败: {str(e)}")
