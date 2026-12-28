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

"""工业级DOM浏览器实现 - 纯DOM结构驱动、CDP原生连接、SPA适配、上下文压缩、五级容错、并发安全、操作指标"""
import asyncio
import logging
import re
import time
from typing import Awaitable, Callable, Dict, Optional, Tuple, Any


from app.domain.agents.models.tool_result import ToolResult
from .accessibility_snapshot import (
    resolve_ref,
)
from .visual_click import visual_click
from .playwright_browser_fun import (
    INJECT_CONSOLE_LOGS_FUNC,
    GET_PAGE_STATE_FUNC,
    CHECK_ELEMENT_INTERACTABLE_FUNC,
    DISPATCH_CLICK_FUNC,
    SCROLL_TO_TEXT_FUNC,
    LOCATE_BY_SEMANTIC_FUNC,
)

logger = logging.getLogger(__name__)

from app.infrastructure.external.browser.playwright_browser_support import (
    _CONSOLE_EXEC_TIMEOUT,
    _RETURN_STMT_RE,
    _STMT_KEYWORD_RE,
)

class PlaywrightBrowserInteractionMixin:
    """Playwright 浏览器适配器的interaction职责。"""

    async def _get_element_by_id(self, index: int) -> Optional[Any]:
        """根据索引定位元素。主策略为data-manus-id属性选择器；
        严格CSP页面属性注入失效时，回退到语义属性选择器与XPath文本匹配。
        回退定位的元素会校验tag一致性，防止SPA重渲染导致索引错位误操作。"""
        if (
            not hasattr(self.page, "interactive_elements_cache")
            or not self.page.interactive_elements_cache
            or index >= len(self.page.interactive_elements_cache)
            or index < 0
        ):
            return None
        # 主策略：data-manus-id属性选择器(权威，属性为本次刷新时注入，无需校验tag)
        selector = f'[data-manus-id="manus-element-{index}"]'
        try:
            element = await self.page.query_selector(selector)
            if element:
                return element
        except Exception:
            pass

        # 回退定位：需校验tag一致性，SPA重渲染后同索引元素tag可能变化
        meta = self.page.interactive_elements_cache[index]
        expected_tag = (meta.get("tag") or "").lower()
        # 回退1：用缓存中的语义属性构建CSS选择器(aria-label/role/name等)
        element = await self._locate_by_semantic_attrs(meta)
        if element and await self._is_tag_match(element, expected_tag):
            return element
        # 回退2：tag+文本内容的XPath匹配(处理CSP拦截setAttribute的场景)
        element = await self._locate_by_xpath_text(meta)
        if element and await self._is_tag_match(element, expected_tag):
            return element
        return None

    @staticmethod
    async def _is_tag_match(element: Any, expected_tag: str) -> bool:
        """校验元素tag与期望tag是否一致(大小写不敏感)
        回退定位可能匹配到SPA重渲染后的错位元素，tag不一致则视为过期，
        返回False使上层走刷新缓存重试路径，避免误操作。"""
        if not expected_tag:
            return True
        try:
            actual = await element.evaluate("el => (el.tagName || '').toLowerCase()")
            if actual and actual != expected_tag:
                logger.warning(f"Element tag mismatch (expected {expected_tag}, actual {actual}), index may be stale")
                return False
        except Exception:
            pass
        return True

    async def _locate_by_semantic_attrs(self, meta: dict) -> Optional[Any]:
        """根据缓存元素的语义属性(aria-label/role/name/title)构建CSS选择器定位
        用于data-manus-id注入失败时的语义化回退。"""
        attrs = meta.get("semanticAttrs") or {}
        tag = meta.get("tag", "")
        if not attrs or not tag:
            return None
        # 优先用唯一性强的属性：aria-label > data-testid > name > title
        for attr_name in ("aria-label", "data-testid", "name", "title"):
            val = attrs.get(attr_name)
            if not val:
                continue
            try:
                esc_val = val.replace('"', '\\"')
                css = f'{tag}[{attr_name}="{esc_val}"]'
                element = await self.page.query_selector(css)
                if element:
                    return element
            except Exception:
                continue
        return None

    async def _locate_by_xpath_text(self, meta: dict) -> Optional[Any]:
        """根据缓存元素的tag与可见文本构建XPath定位
        文本截断到60字符并转义双引号，避免XPath注入与超长匹配失败。"""
        tag = meta.get("tag", "")
        text = (meta.get("text") or "").strip()
        if not tag or not text or text == "[No text]":
            return None
        # 截断并清洗文本，去掉placeholder/label前缀等噪声
        clean_text = text
        for prefix in ("[Placeholder:", "[Label:", "[Value:", "["):
            idx = clean_text.find(prefix)
            if idx == 0:
                clean_text = clean_text.split("]")[-1].strip()
                break
        clean_text = clean_text[:60].strip()
        if not clean_text:
            return None
        # 转义XPath字符串字面量中的双引号(用concat处理)
        if '"' in clean_text:
            parts = clean_text.split('"')
            concat_parts = [f'"{p}"' for p in parts if p]
            expr_text = ", '\"', ".join(concat_parts)
            xpath = f"//{tag}[contains(., concat({expr_text}))]"
        else:
            xpath = f'//{tag}[contains(., "{clean_text}")]'
        try:
            element = await self.page.query_selector(f"xpath={xpath}")
            if element:
                return element
        except Exception:
            return None
        return None

    async def _check_element_interactable(self, element) -> dict:
        try:
            return await self.page.evaluate(CHECK_ELEMENT_INTERACTABLE_FUNC, element)
        except Exception:
            return {"interactable": True}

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

    async def _locate_element_by_text(self, text: str) -> Optional[Any]:
        """通过文本语义定位元素,四级策略链(优先级从高到低):
        1. get_by_role(name=exact) - 遍历常见交互角色,accessible name含aria-label,最语义化
        2. get_by_text(exact) - 精确文本匹配,覆盖非role标注的可交互元素
        3. get_by_text(contains) - 子串匹配,仅当唯一匹配(count==1)时使用,避免歧义
        4. evaluate_handle(LOCATE_BY_SEMANTIC_FUNC) - JS回退,处理title/placeholder等属性
        每级策略用locator.count()检查存在性,locator.first.element_handle()获取ElementHandle。"""
        target = (text or "").strip()
        if not target:
            return None

        # 策略1: get_by_role with name=exact (accessible name含aria-label,最语义化)
        for role in ("button", "link", "menuitem", "tab", "option", "treeitem"):
            try:
                locator = self.page.get_by_role(role, name=target, exact=True)
                if await locator.count() > 0:
                    return await locator.first.element_handle()
            except Exception:
                continue

        # 策略2: get_by_text exact (精确文本匹配,覆盖非role标注元素)
        try:
            locator = self.page.get_by_text(target, exact=True)
            if await locator.count() > 0:
                return await locator.first.element_handle()
        except Exception:
            pass

        # 策略3: get_by_text contains (子串匹配,仅当唯一匹配时使用避免歧义)
        try:
            locator = self.page.get_by_text(target)
            if await locator.count() == 1:
                return await locator.first.element_handle()
        except Exception:
            pass

        # 策略4: JS语义属性回退 (aria-label/title/placeholder,处理图标按钮等无可见文本场景)
        try:
            handle = await self.page.evaluate_handle(LOCATE_BY_SEMANTIC_FUNC, target)
            element = handle.as_element() if handle else None
            if element:
                return element
        except Exception:
            pass

        return None

    async def _resolve_ref_validated(self, ref: str) -> Optional[Any]:
        """增强ref解析: data-manus-id定位 + tag校验 + 语义回退

        解决SPA异步重渲染导致data-manus-id过期/错位问题(会话ab17bf13根因:
        VitePress重渲染移除data-manus-id,刷新重试后index对应不同元素,
        LLM点击了错误区域的元素)。tag校验检测错位,语义回退保持LLM意图。
        """
        info = self._ref_map.get(ref)
        if not info:
            return None
        expected_tag = (info.get("tag") or "").lower()

        # 1.主策略: data-manus-id选择器(唯一,最快)
        element = await resolve_ref(self.page, ref, self._ref_map)
        if element and await self._is_tag_match(element, expected_tag):
            return element
        if element:
            logger.warning(f"ref[{ref}] tag mismatch (data-manus-id may be misaligned after SPA re-render), trying semantic fallback")

        # 2.语义回退: 用缓存中的语义信息定位(不刷新缓存,保持LLM意图)
        # 复用_get_element_by_id的回退链(semantic attrs + XPath text),避免刷新导致ref号漂移
        try:
            idx = int(ref[2:]) if ref.startswith("@e") else -1
        except ValueError:
            idx = -1
        if idx >= 0:
            element = await self._get_element_by_id(idx)
            if element and await self._is_tag_match(element, expected_tag):
                return element

        return None

    @staticmethod
    def _extract_label_from_ref_text(ref_text: str) -> str:
        """从ref_map缓存的格式化文本中提取标签文本,用于input ref失效时的文本回退定位

        input元素的ref_map text格式为"[Label:Name]"或"[Placeholder:xxx]"等,
        直接用格式化字符串搜索无法匹配页面实际文本,需提取括号内的标签内容。
        非input元素(如span/a)的text是原始页面文本,直接返回。
        """
        if not ref_text:
            return ""
        # 优先提取[Label:xxx](表单标签,最常见)
        m = re.search(r"\[Label:([^\]]+)\]", ref_text)
        if m:
            return m.group(1).strip()
        # 其次提取[Placeholder:xxx]
        m = re.search(r"\[Placeholder:([^\]]+)\]", ref_text)
        if m:
            return m.group(1).strip()
        # 非格式化文本(如span的"Left"): 直接返回,但过滤掉[No text]等占位符
        if ref_text.startswith("[") and ref_text.endswith("]"):
            return ""
        return ref_text.strip()

    async def _climb_to_clickable_ancestor(self, element) -> Any:
        """非语义交互元素(span/div/li等)向上攀升到最近的可点击祖先

        会话ab17bf13根因: @e372是<span>Left</span>(el-radio-button__inner),
        直接点击span可能不触发Vue radio选中事件。攀升到label/button祖先
        确保点击触发框架的事件绑定。最多向上查找5层,避免越过语义边界。
        """
        try:
            tag = await element.evaluate("el => (el.tagName || '').toLowerCase()")
        except Exception:
            return element
        # 原生交互标签直接返回(自身即可触发事件)
        if tag in ("a", "button", "input", "textarea", "select"):
            return element
        # 向上查找最近的可点击祖先(覆盖原生标签+ARIA角色+主流UI框架组件类)
        try:
            ancestor = await element.evaluate("""el => {
                const sel = 'label,button,[role="button"],[role="radio"],[role="checkbox"],[role="menuitem"],[role="tab"],[role="option"],.el-radio-button,.el-radio,.el-checkbox-button,.el-checkbox,.ant-radio-button,.ant-radio,.ant-checkbox-wrapper';
                let node = el;
                for (let i = 0; i < 5 && node; i++) {
                    if (node.matches && node.matches(sel)) return node;
                    node = node.parentElement;
                }
                return null;
            }""")
            if ancestor:
                logger.debug(f"Climbed to clickable ancestor (tag={tag}→{await ancestor.evaluate('el => el.tagName.toLowerCase()')})")
                return ancestor
        except Exception:
            pass
        return element

    async def _refresh_element(
            self,
            locate: Callable[[], Awaitable[Optional[Any]]],
            log_label: str,
            fallback: Optional[Callable[[], Awaitable[Optional[Any]]]] = None,
    ) -> Optional[Any]:
        """刷新交互元素缓存并重试定位

        Args:
            locate: 刷新后执行的定位协程工厂
            log_label: 快照刷新日志中的目标标签
            fallback: 刷新仍失败时的最终定位回退

        Returns:
            定位到的元素；未找到时返回 None
        """
        version_before = self._snapshot_version
        await self._extract_interactive_elements()
        element = await locate()
        if not element and fallback is not None:
            element = await fallback()
        if element and self._snapshot_version != version_before and self._snapshot_version > 0:
            logger.info(
                f"click {log_label} triggered snapshot refresh "
                f"(v{version_before}->v{self._snapshot_version})"
            )
        return element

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

