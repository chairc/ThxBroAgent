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

"""Playwright 浏览器元素定位 Mixin。

承载索引/语义/文本/ref 定位与 SPA 重渲染回退、tag 一致性校验及交互元素
缓存刷新重试，保持原五级容错前置定位语义。
"""
import logging
import re
from typing import Any, Awaitable, Callable, Optional

from app.domain.agents.models.tool_result import ToolResult

from .accessibility_snapshot import (
    resolve_ref,
)
from .playwright_browser_fun import (
    CHECK_ELEMENT_INTERACTABLE_FUNC,
    LOCATE_BY_SEMANTIC_FUNC,
)

logger = logging.getLogger(__name__)


class PlaywrightBrowserLocatorMixin:
    """Playwright 元素定位职责"""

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
