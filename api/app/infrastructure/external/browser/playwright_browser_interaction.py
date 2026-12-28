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

"""工业级DOM浏览器实现 - 纯DOM结构驱动、CDP原生连接、SPA适配、上下文压缩、五级容错、并发安全、操作指标

本模块为交互职责门面：元素定位、点击策略、输入/选择与对外动作分别拆分到同目录
Mixin；`_click_impl` 主流程保持 browser-click-split 产物不变，仅在此聚合导出。
"""
from typing import Optional

from app.domain.agents.models.tool_result import ToolResult

from .playwright_browser_action_mixin import PlaywrightBrowserActionMixin
from .playwright_browser_click_mixin import PlaywrightBrowserClickMixin
from .playwright_browser_input_mixin import PlaywrightBrowserInputMixin
from .playwright_browser_locator_mixin import PlaywrightBrowserLocatorMixin


class PlaywrightBrowserInteractionMixin(
        PlaywrightBrowserActionMixin,
        PlaywrightBrowserLocatorMixin,
        PlaywrightBrowserClickMixin,
        PlaywrightBrowserInputMixin,
):
    """Playwright 浏览器适配器的interaction职责。"""

    async def _click_impl(
            self,
            ref: Optional[str] = None,
            text: Optional[str] = None,
            index: Optional[int] = None,
            coordinate_x: Optional[float] = None,
            coordinate_y: Optional[float] = None,
    ) -> ToolResult:
        """点击实现(无锁)，五级容错策略+快照版本校验+导航检测

        参数优先级: ref > text > coordinate > index。
        ref为accessibility tree语义引用(最稳定)，text语义定位次之(LLM推理步骤少、不依赖易过期索引)。

        Args:
            ref: 语义引用
            text: 文本定位目标
            index: 交互元素索引
            coordinate_x: 坐标 x
            coordinate_y: 坐标 y

        Returns:
            点击结果 ToolResult
        """
        await self._ensure_page()
        url_before_click = self.page.url if self.page else None  # 记录点击前URL，用于检测意外导航
        try:
            failure: Optional[ToolResult] = None
            if ref is not None and ref.strip():
                # ref分支: 增强解析(data-manus-id+tag校验+语义回退,防SPA重渲染错位)
                failure = await self._click_by_ref(ref.strip())
            elif text is not None and text.strip():
                # text分支: 通过文本语义定位元素(Playwright locator API + JS回退)
                failure = await self._click_by_text(text)
            elif coordinate_x is not None and coordinate_y is not None:
                await self.page.mouse.click(coordinate_x, coordinate_y)
            elif index is not None:
                failure = await self._click_by_index(index)
            else:
                return ToolResult(success=False, message="请提供text、index或coordinate_x/coordinate_y参数")

            if failure is not None:
                return failure

            await self._post_action_sync()
            return await self._build_click_result(url_before_click)
        except Exception as e:
            return ToolResult(success=False, message=f"点击操作失败: {str(e)}")
