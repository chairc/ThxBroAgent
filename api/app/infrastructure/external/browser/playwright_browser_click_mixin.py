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

"""Playwright 浏览器点击策略 Mixin。

承载五级 DOM 容错 + 视觉兜底、点击前可交互准备（遮挡/隐藏/禁用）、按 ref/
text/index 定位点击与点击后导航结果构建；`_click_impl` 主流程仍保留在
`playwright_browser_interaction.py` 门面中（由 browser-click-split 拆分完成）。
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple

from app.domain.agents.models.tool_result import ToolResult

from .playwright_browser_fun import (
    DISPATCH_CLICK_FUNC,
    GET_PAGE_STATE_FUNC,
)
from .visual_click import visual_click

logger = logging.getLogger(__name__)


class PlaywrightBrowserClickMixin:
    """Playwright 点击容错与目标定位职责"""

    async def _click_with_retry(
            self, element, timeout: int = 5000,
            target_description: Optional[str] = None,
    ) -> bool:
        """五级DOM容错策略+第六级视觉兜底
        target_description非空且LLM可用时,五级DOM策略全部失败后调用visual_click兜底。"""
        strategies = [
            self._strategy_normal_click,
            self._strategy_scroll_then_click,
            self._strategy_force_click,
            self._strategy_coordinate_click,
            self._strategy_js_dispatch_click,
        ]
        for attempt, strategy in enumerate(strategies):
            try:
                result = await strategy(element, timeout)
                if result:
                    return True
            except Exception as e:
                if attempt == len(strategies) - 1:
                    logger.error(f"Failed to click element (tried {len(strategies)} strategies): {str(e)}")
                await asyncio.sleep(0.3 * (attempt + 1))

        # 第六级视觉兜底: 五级DOM策略全部失败后,调用多模态LLM分析截图定位坐标
        # 强制使用multimodal_llm(视觉模型),严禁复用纯文本self.llm,避免文本模型返回垃圾坐标被误解析为错误点击
        if target_description and self.multimodal_llm is not None:
            logger.info(f"Five-level DOM strategy failed, trying visual fallback [{target_description}]")
            return await visual_click(self.page, self.multimodal_llm, target_description)
        return False

    async def _strategy_normal_click(self, element, timeout: int = 5000) -> bool:
        await element.click(timeout=timeout)
        return True

    async def _strategy_scroll_then_click(self, element, timeout: int = 5000) -> bool:
        await self._scroll_into_view(element)
        await asyncio.sleep(0.3)
        await element.click(timeout=timeout)
        return True

    async def _strategy_force_click(self, element, timeout: int = 5000) -> bool:
        await element.click(force=True, timeout=timeout)
        return True

    async def _strategy_coordinate_click(self, element, timeout: int = 5000) -> bool:
        box = await element.bounding_box()
        if not box:
            return False
        await self.page.mouse.click(
            box["x"] + box["width"] / 2,
            box["y"] + box["height"] / 2,
        )
        return True

    async def _strategy_js_dispatch_click(self, element, timeout: int = 5000) -> bool:
        await self.page.evaluate(DISPATCH_CLICK_FUNC, element)
        return True

    async def _scroll_into_view(self, element) -> bool:
        try:
            await self.page.evaluate(
                """(el) => { if(el) el.scrollIntoView({behavior:'smooth',block:'center'}) }""",
                element,
            )
            await asyncio.sleep(0.5)
            return True
        except Exception:
            return False

    async def _prepare_clickable_target(
            self,
            element: Any,
            *,
            label: str,
            refresh: Callable[[], Awaitable[Optional[Any]]],
    ) -> Tuple[Optional[Any], Optional[ToolResult]]:
        """检查元素可交互性并处理遮挡、滚动与禁用状态

        Args:
            element: 已定位元素
            label: 错误消息中的目标标签（如 `ref[@e1]`、`文本[提交]`、`索引0`）
            refresh: 消除阻塞元素后重新定位同一目标的协程工厂

        Returns:
            (处理后的元素, 失败 ToolResult)；成功时第二项为 None
        """
        interactable = await self._check_element_interactable(element)
        if interactable.get("interactable", True):
            return element, None

        reason = interactable.get("reason", "unknown")
        if reason == "occluded":
            dismissed = await self._auto_dismiss_blocking_elements()
            if dismissed:
                await asyncio.sleep(0.5)
                refreshed = await refresh()
                if not refreshed:
                    return None, ToolResult(
                        success=False,
                        message=f"消除阻塞元素后{label}的元素不存在",
                    )
                return refreshed, None
        elif reason in ("hidden", "zero_size"):
            await self._scroll_into_view(element)
            await asyncio.sleep(0.3)
        elif reason == "disabled":
            return None, ToolResult(
                success=False,
                message=f"{label}的元素已被禁用(disabled)",
            )
        elif reason == "pointer_events_none":
            pass
        return element, None

    async def _click_by_ref(self, ref_str: str) -> Optional[ToolResult]:
        """按语义引用定位并点击元素

        Args:
            ref_str: 去除首尾空白后的 ref 标识

        Returns:
            失败结果；点击成功返回 None（由主流程统一收尾）
        """
        element = await self._resolve_ref_validated(ref_str)
        if not element:
            ref_text = (self._ref_map.get(ref_str, {}) or {}).get("text", "")

            async def _text_fallback() -> Optional[Any]:
                if not ref_text:
                    return None
                logger.info(f"ref[{ref_str}] stale, falling back to text locator [{ref_text}]")
                found = await self._locate_element_by_text(ref_text)
                if found:
                    logger.info(f"ref[{ref_str}] located successfully via text fallback")
                return found

            element = await self._refresh_element(
                lambda: self._resolve_ref_validated(ref_str),
                f"ref[{ref_str}]",
                fallback=_text_fallback,
            )
            if not element:
                return ToolResult(
                    success=False,
                    message=f"ref[{ref_str}]对应的元素不存在或已失效"
                            + (f",文本[{ref_text}]也未找到" if ref_text else ""),
                )

        element, failure = await self._prepare_clickable_target(
            element,
            label=f"ref[{ref_str}]",
            refresh=lambda: self._resolve_ref_validated(ref_str),
        )
        if failure is not None:
            return failure

        # 非语义交互元素(span/div)攀升到可点击祖先(确保触发框架事件)
        element = await self._climb_to_clickable_ancestor(element)
        if not await self._click_with_retry(element, target_description=ref_str):
            return ToolResult(success=False, message=f"点击ref[{ref_str}]的元素失败(已尝试6种策略)")
        return None

    async def _click_by_text(self, text: str) -> Optional[ToolResult]:
        """按可见文本语义定位并点击元素

        Args:
            text: 文本定位目标（保持原始入参，不额外裁剪）

        Returns:
            失败结果；点击成功返回 None
        """
        element = await self._locate_element_by_text(text)
        if not element:
            element = await self._refresh_element(
                lambda: self._locate_element_by_text(text),
                f"text [{text}]",
            )
            if not element:
                return ToolResult(success=False, message=f"未找到文本为[{text}]的元素")

        element, failure = await self._prepare_clickable_target(
            element,
            label=f"文本[{text}]",
            refresh=lambda: self._locate_element_by_text(text),
        )
        if failure is not None:
            return failure

        if not await self._click_with_retry(element, target_description=text):
            return ToolResult(success=False, message=f"点击文本[{text}]的元素失败(已尝试6种策略)")
        return None

    async def _click_by_index(self, index: int) -> Optional[ToolResult]:
        """按交互元素索引定位并点击元素

        Args:
            index: 交互元素索引

        Returns:
            失败结果；点击成功返回 None
        """
        element = await self._get_element_by_id(index)
        if not element:
            element = await self._refresh_element(
                lambda: self._get_element_by_id(index),
                f"index {index}",
            )
            if not element:
                return ToolResult(success=False, message=f"索引{index}对应的元素不存在")

        element, failure = await self._prepare_clickable_target(
            element,
            label=f"索引{index}",
            refresh=lambda: self._get_element_by_id(index),
        )
        if failure is not None:
            return failure

        if not await self._click_with_retry(element):
            return ToolResult(
                success=False,
                message=f"点击索引{index}的元素失败(已尝试5种策略,索引无语义描述未启用视觉兜底)",
            )
        return None

    async def _build_click_result(self, url_before_click: Optional[str]) -> ToolResult:
        """构建点击成功结果并检测点击后导航

        导航检测：点击后URL变化说明触发了页面跳转(SPA路由切换或全页导航)。
        提供导航通知+新页面状态(URL/标题/滚动信息)，让LLM直接感知当前位置，
        无需额外browser_view确认，消除导航循环。

        Args:
            url_before_click: 点击前页面 URL

        Returns:
            点击成功 ToolResult（data 含 snapshot_version，导航时追加 navigation_info/page_state）
        """
        result_data: Dict[str, Any] = {"snapshot_version": self._snapshot_version}
        url_after_click = self.page.url if self.page else None
        if url_before_click is not None and url_after_click != url_before_click:
            try:
                state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
            except Exception:
                state = {"url": url_after_click, "title": ""}
            result_data["navigation_info"] = {
                "from_url": url_before_click,
                "to_url": url_after_click,
                "title": state.get("title", ""),
            }
            result_data["page_state"] = state
            logger.info(
                f"click triggered navigation: {url_before_click} -> {url_after_click} "
                f"(title={state.get('title', '')})"
            )
        return ToolResult(success=True, data=result_data)
