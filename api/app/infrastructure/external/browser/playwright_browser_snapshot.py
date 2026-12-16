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
import base64
import json
import logging
import time
from typing import Optional, List, Any, Dict

from markdownify import markdownify

from app.domain.agents.models.tool_result import ToolResult
from .accessibility_snapshot import (
    build_ref_map,
    format_refs_for_llm,
    _OFFSCREEN_MAX_DISPLAY,
    _VISIBLE_ELEMENTS_SAFETY_CEILING,
)
from .playwright_browser_fun import (
    GET_VISIBLE_CONTENT_FUNC,
    GET_INTERACTIVE_ELEMENTS_FUNC,
    GET_PAGE_STATE_FUNC,
    EXTRACT_SPA_CONTENT_FUNC,
    EXTRACT_DOC_CONTENT_FUNC,
    DETECT_DOC_CONTAINER_FUNC,
)

logger = logging.getLogger(__name__)

from app.infrastructure.external.browser.playwright_browser_support import (
    _ACCESSIBILITY_MAX_NODES,
    _CONTENT_SUMMARY,
    _FALLBACK_INTERACTIVE_FUNC,
    _MAX_CONTENT_LENGTH,
    _RETURN_SCREENSHOT,
    _SCREENSHOT_RETRIES,
)

class PlaywrightBrowserSnapshotMixin:
    """Playwright 浏览器适配器的snapshot职责。"""

    async def _take_view_screenshot(self) -> Optional[str]:
        """截取当前视口图片并转base64 jpeg，供多模态LLM视觉辅助

        失败时返回None不影响主流程；体积经字节预算压缩(cbfaf8d7: 质量阶梯
        +宽度折半压制在512KB内, 防大请求体被中间设备截断→网关
        "Invalid base64 data"400中断会话)。
        PIL不可用时降级返回原始PNG base64(体积较大, 由LLM网关拒图自愈兜底)。"""
        if not _RETURN_SCREENSHOT:
            return None
        try:
            png_bytes = await self.page.screenshot(type="png", full_page=False)
            if not png_bytes:
                return None
            # 转jpeg降低体积(浏览器截图场景png通常远大于jpeg)
            try:
                from PIL import Image
                import io
                from app.infrastructure.external.image.image_compressor import (
                    jpeg_bytes_within_budget,
                )
                img = Image.open(io.BytesIO(png_bytes))
                return base64.b64encode(jpeg_bytes_within_budget(img)).decode("ascii")
            except ImportError:
                # PIL不可用: 降级返回原始PNG base64(体积较大但保证视觉信息可用)
                logger.debug("PIL unavailable, view_page screenshot falling back to raw PNG")
                return base64.b64encode(png_bytes).decode("ascii")
        except Exception as e:
            logger.debug(f"view_page screenshot failed (non-blocking): {str(e)}")
            return None

    async def _extract_accessibility_tree(self) -> str:
        """提取Playwright原生accessibility语义树并文本化
        与DOM文本并行返回，弥补纯DOM丢失的ARIA语义层级。
        巨型页面截断到_ACCESSIBILITY_MAX_NODES节点防止上下文膨胀。"""
        try:
            snapshot = await self.page.accessibility.snapshot()
            if not snapshot:
                return ""
            lines: List[str] = []
            self._flatten_accessibility(snapshot, 0, lines)
            return "\n".join(lines)
        except Exception as e:
            logger.debug(f"accessibility tree extraction failed (non-blocking): {str(e)}")
            return ""

    def _flatten_accessibility(self, node: Dict[str, Any], depth: int, lines: List[str]) -> None:
        """递归拍平accessibility快照为缩进文本，保留role/name/value/checked等语义字段"""
        if not isinstance(node, dict) or len(lines) >= _ACCESSIBILITY_MAX_NODES:
            return
        role = node.get("role", "")
        name = node.get("name", "")
        value = node.get("value", "")
        checked = node.get("checked")
        selected = node.get("selected")
        parts = [f"{'  ' * depth}- {role}"]
        if name:
            parts.append(f'"{name}"')
        if value:
            parts.append(f"value={value}")
        if checked is not None:
            parts.append("checked" if checked else "unchecked")
        if selected is not None:
            parts.append("selected" if selected else "unselected")
        lines.append(" ".join(parts))
        for child in node.get("children", []) or []:
            self._flatten_accessibility(child, depth + 1, lines)

    async def _refresh_interactive_cache(self) -> None:
        """操作后刷新可交互元素缓存，避免元素索引过期"""
        try:
            await self._extract_interactive_elements()
        except Exception as e:
            logger.debug(f"Failed to refresh interactive element cache (non-blocking): {str(e)}")

    async def _extract_content(self) -> str:
        await self._ensure_page()
        content = ""

        # 文档容器优先路径: 文档型页面(.vp-doc/main/article等容器)使用视口感知提取。
        # 根因(会话4f441827/6794ac3c): DOM树遍历对文档型SPA返回全body文本(含导航/侧边栏/页脚~50KB),
        # 截断后35%保底预算(~4KB)只够导航文本,LLM看不到文档正文("对齐方式"章节),被迫51次操作绕过浏览器。
        # 文档容器检测命中时走EXTRACT_DOC_CONTENT_FUNC(容器范围+视口感知+8KB上限),
        # 跳过DOM树遍历,既保留文档正文又降低提取开销。
        # 容器优先级覆盖: VitePress标准(.vp-doc) + Element Plus自定义主题(main) + 通用语义(article)。
        if not content.strip():
            try:
                doc_source = await self.page.evaluate(DETECT_DOC_CONTAINER_FUNC)
                if doc_source:
                    doc_content = await self.page.evaluate(EXTRACT_DOC_CONTENT_FUNC)
                    if doc_content and doc_content.strip():
                        content = doc_content
                        logger.info(
                            f"Document container viewport-aware extraction succeeded (source={doc_source}, length={len(content)})"
                        )
            except Exception as doc_err:
                logger.debug(f"Document container extraction failed, falling back to DOM tree traversal: {str(doc_err)}")

        # 通用路径: DOM树结构化遍历(保留交互元素语义,适用于Web App/传统页面)
        if not content.strip():
            try:
                dom_json = await self.page.evaluate(GET_VISIBLE_CONTENT_FUNC)
                dom_tree = json.loads(dom_json) if dom_json else {}
                content = self._dom_tree_to_text(dom_tree)
            except Exception as e:
                logger.warning(f"DOM structure extraction failed, falling back to HTML mode: {str(e)}")
                try:
                    html = await self.page.content()
                    content = markdownify(html) if html else ""
                except Exception:
                    content = ""

        # 空内容回退链(按优先级):
        # 1. SPA容器直取: VitePress(.vp-doc/.VPContent)等框架内容容器innerText
        # 2. body.innerText: 通用SPA回退
        # (会话e5cce96a根因: DOM树遍历对VitePress页面返回空,body.innerText也为空,
        #  但.vp-doc容器innerText可直接获取文档内容)
        if not content.strip():
            try:
                spa_content = await self.page.evaluate(EXTRACT_SPA_CONTENT_FUNC)
                if spa_content:
                    content = spa_content
                    logger.info(
                        f"DOM tree traversal returned empty, SPA container fallback succeeded (length={len(content)})"
                    )
            except Exception as spa_err:
                logger.debug(f"SPA container fallback failed: {str(spa_err)}")
        # 最终回退: body.innerText(SPA容器也为空时的兜底)
        if not content.strip():
            try:
                inner_text = await self.page.evaluate(
                    "() => (document.body && document.body.innerText) "
                    "? document.body.innerText.trim() : ''"
                )
                if inner_text:
                    content = inner_text
                    logger.info(
                        f"DOM tree traversal returned empty, body.innerText fallback succeeded (length={len(content)})"
                    )
            except Exception as fallback_err:
                logger.warning(f"body.innerText fallback also failed: {str(fallback_err)}")

        if _CONTENT_SUMMARY and self.llm and len(content) > 5000:
            llm_start = time.monotonic()
            try:
                response = await self.llm.invoke([
                    {"role": "system", "content": "提取页面核心信息为简洁Markdown，保留关键数据和交互元素。"},
                    {"role": "user", "content": content[:_MAX_CONTENT_LENGTH]},
                ])
                llm_duration = time.monotonic() - llm_start
                self._log_action("extract_content_llm", True, llm_duration)
                return response.get("content", content[:_MAX_CONTENT_LENGTH])
            except Exception as e:
                llm_duration = time.monotonic() - llm_start
                logger.warning(f"LLM content summarization failed, falling back to raw content (took {llm_duration:.3f}s): {str(e)}")
                self._log_action("extract_content_llm", False, llm_duration, error=str(e))

        return content[:_MAX_CONTENT_LENGTH]

    @staticmethod
    def _dom_tree_to_text(node: dict, indent: int = 0) -> str:
        """DOM树转文本,视口优先输出(会话437cbc75根因修复)

        视口内(non-offscreen)子节点先输出,视口外(offscreen)子节点后输出。
        截断时从头保留→视口内容优先保留,视口外内容(可滚动恢复)优先丢弃。
        契合"快照临时存在、滚动后内容交由LLM理解当前会话"原则:
        LLM滚动到表格区域后,表格数据(视口内)在content前部,不被截断;
        导航/页脚(视口外)在content后部,截断后LLM仍可通过interactive_elements定位。
        """
        if not node or not isinstance(node, dict):
            return ""
        parts = []
        tag = node.get("tag", "")
        text = node.get("text", "")
        attrs = node.get("attrs", {})
        interactive = node.get("interactive", False)
        offscreen = node.get("offscreen", False)

        prefix = "  " * indent
        attr_str = ""
        if attrs:
            attr_str = " " + " ".join(f'{k}="{v}"' for k, v in attrs.items())

        marker = ""
        if interactive:
            marker = " [interactive]"
        if offscreen:
            marker += " [offscreen]"

        if text:
            parts.append(f"{prefix}<{tag}{attr_str}>{marker} {text}</{tag}>")
        elif marker:
            parts.append(f"{prefix}<{tag}{attr_str}>{marker}</{tag}>")

        # 视口优先: 视口内子节点先输出,视口外子节点后输出
        # 确保截断(从头保留)时视口内容优先保留,视口外内容优先丢弃
        children = node.get("children", [])
        viewport_children = [c for c in children if not c.get("offscreen", False)]
        offscreen_children = [c for c in children if c.get("offscreen", False)]
        for child in viewport_children:
            parts.append(PlaywrightBrowserSnapshotMixin._dom_tree_to_text(child, indent + 1))
        for child in offscreen_children:
            parts.append(PlaywrightBrowserSnapshotMixin._dom_tree_to_text(child, indent + 1))

        return "\n".join(p for p in parts if p)

    async def _extract_interactive_elements(self) -> List[dict]:
        await self._ensure_page()
        self.page.interactive_elements_cache = []
        try:
            elements = await self.page.evaluate(GET_INTERACTIVE_ELEMENTS_FUNC)
        except Exception as e:
            logger.warning(f"Interactive element extraction failed, trying basic fallback: {str(e)}")
            elements = []
        # 空结果回退: 主选择器可能因Shadow DOM/CSP/复杂SPA结构返回空,
        # 回退到基础选择器确保至少获取a/button/input等原生交互元素
        if not elements:
            try:
                elements = await self.page.evaluate(_FALLBACK_INTERACTIVE_FUNC)
                if elements:
                    logger.info(f"Primary selector returned empty, basic fallback succeeded ({len(elements)} elements retrieved)")
            except Exception as fallback_err:
                logger.warning(f"Basic fallback also failed: {str(fallback_err)}")
        self.page.interactive_elements_cache = elements
        # 刷新成功后递增快照版本号，供操作结果对齐与过期检测
        self._snapshot_version += 1
        # 保存前次ref_map快照(供include_diff比对SPA两次快照差异),再重建当前ref_map
        self._prev_ref_map = dict(self._ref_map)
        # 同步重建 ref_map,保证 ref 与 index 共用同一份交互元素快照
        await self._build_ref_map(elements)
        return elements

    async def _build_ref_map(self, elements: List[dict]) -> None:
        """基于当前交互元素快照构建 ref 引用映射表
        accessibility tree 提取失败时退化到 semanticAttrs,不影响主流程。"""
        try:
            self._ref_map = await build_ref_map(self.page, elements)
        except Exception as e:
            logger.debug(f"Failed to build ref_map (non-blocking): {str(e)}")
            self._ref_map = {}

    def _compute_snapshot_diff(self) -> dict:
        """计算当前_ref_map与_prev_ref_map的差异,供LLM判断SPA重渲染范围

        返回 {has_diff, added, removed, changed}:
        - added: 新快照新增的ref元素
        - removed: 新快照消失的ref元素
        - changed: 同ref但text/role/name变化的元素
        _prev_ref_map为空(导航后首次快照)时返回has_diff=False。
        """
        if not self._prev_ref_map:
            return {"has_diff": False, "added": [], "removed": [], "changed": []}
        old_keys = set(self._prev_ref_map)
        new_keys = set(self._ref_map)
        added = [self._ref_map[k] for k in sorted(new_keys - old_keys)]
        removed = [self._prev_ref_map[k] for k in sorted(old_keys - new_keys)]
        changed = []
        for k in sorted(old_keys & new_keys):
            old, new = self._prev_ref_map[k], self._ref_map[k]
            if (old.get("text") != new.get("text")
                    or old.get("role") != new.get("role")
                    or old.get("name") != new.get("name")):
                changed.append({"ref": k, "old": old, "new": new})
        return {
            "has_diff": bool(added or removed or changed),
            "added": added,
            "removed": removed,
            "changed": changed,
        }

    def _format_ref_map_for_llm(self) -> List[str]:
        """格式化 ref_map 为 LLM 可读文本列表,供 view_page/navigate 返回"""
        return format_refs_for_llm(self._ref_map)

    async def _format_elements(self, elements: List[dict]) -> List[str]:
        """格式化交互元素列表为LLM可读文本行,可见性优先+状态优先+安全上限兜底

        架构原则(会话9b0bf463根因修复): 源头不再硬限流可见元素数量,由memory.py的
        truncate_tool_result_dynamic基于剩余token预算动态截断统一控制。旧版80硬限流
        截断295元素文档页导致"215 more visible elements omitted",LLM看不全关键内容。
        三级优先级排序确保动态截断(按尾部丢弃)时关键元素始终保留:
        - 状态标记元素(checked/selected) — 表单选中态是LLM决策的关键信息
        - 对话框内元素(inDialog) — 弹窗是当前交互焦点,优先于背景元素
        - 普通可见元素 — DOM顺序
        可见元素安全上限_VISIBLE_ELEMENTS_SAFETY_CEILING(2000)仅防极端页面JSON爆炸,
        正常页面完整展示。offscreen元素限流到_OFFSCREEN_MAX_DISPLAY(15)。
        仅改变展示顺序与数量,不影响index/ref编号。
        """
        # 可见性分区: 可见元素安全上限兜底,offscreen元素限流展示
        visible_elements = []
        offscreen_elements = []
        for el in elements:
            if el.get("inViewport", True):
                visible_elements.append(el)
            else:
                offscreen_elements.append(el)

        # 三级优先级排序: 状态标记(0) > 对话框(1) > 普通(2),同优先级按index升序
        # sort稳定排序,仅改变展示顺序不影响@eN ref编号
        def _visible_sort_key(el: dict) -> tuple:
            state = el.get("state") or {}
            has_state = state.get("checked") or state.get("selected")
            in_dialog = el.get("inDialog", False)
            priority = 0 if has_state else (1 if in_dialog else 2)
            return (priority, el.get("index", 0))

        visible_elements.sort(key=_visible_sort_key)

        formatted = []

        # 1.可见元素: 安全上限兜底,超出部分(仅极端页面)汇总计数引导text_locator定位
        visible_shown = visible_elements[:_VISIBLE_ELEMENTS_SAFETY_CEILING]
        for el in visible_shown:
            formatted.append(self._format_single_element(el))
        visible_hidden = len(visible_elements) - len(visible_shown)
        if visible_hidden > 0:
            formatted.append(
                f"... ({visible_hidden} more visible elements below viewport, "
                f"use text_locator or scroll to reveal)"
            )

        # 2.offscreen元素: 分区限流展示,超出部分汇总计数
        # 复用accessibility_snapshot的统一阈值,避免magic number重复定义
        offscreen_shown = offscreen_elements[:_OFFSCREEN_MAX_DISPLAY]
        if offscreen_shown:
            formatted.append(
                f"--- offscreen elements ({len(offscreen_elements)} total, showing {len(offscreen_shown)}) ---"
            )
            for el in offscreen_shown:
                formatted.append(self._format_single_element(el))
            hidden_count = len(offscreen_elements) - len(offscreen_shown)
            if hidden_count > 0:
                formatted.append(
                    f"... ({hidden_count} more offscreen elements below viewport, scroll to reveal)"
                )
        return formatted

    @staticmethod
    def _format_single_element(el: dict) -> str:
        """格式化单个交互元素为LLM可读文本行"""
        tag = el.get("tag", "")
        text = el.get("text", "")
        idx = el.get("index", 0)
        in_vp = el.get("inViewport", True)
        in_shadow = el.get("inShadowDOM", False)
        in_dialog = el.get("inDialog", False)
        vp_mark = "" if in_vp else " [offscreen]"
        shadow_mark = " [shadow]" if in_shadow else ""
        dialog_mark = " [dialog]" if in_dialog else ""
        # 表单元素状态标记(供LLM直接判断选中态,减少console_exec)
        state = el.get("state") or {}
        state_mark = ""
        if state.get("checked"):
            state_mark += " [checked]"
        if state.get("selected"):
            state_mark += " [selected]"
        if state.get("disabled"):
            state_mark += " [disabled]"
        return f"{idx}: <{tag}>{text}</{tag}>{state_mark}{vp_mark}{shadow_mark}{dialog_mark}"

    async def view_page(self, include_diff: bool = False) -> ToolResult:
        """查看页面

        Args:
            include_diff: 是否包含差异
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                await self.wait_for_page_load()
                # SPA内容渲染等待: readyState可能停留interactive(外部脚本未完成),
                # 补充内容就绪检测确保SPA已渲染,避免返回空内容
                await self._wait_for_content_ready()
                await self._auto_dismiss_blocking_elements()
                elements = await self._extract_interactive_elements()
                content = await self._extract_content()
                state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
                # 截图与accessibility树作为辅助通道，失败不影响主流程
                screenshot = await self._take_view_screenshot()
                accessibility_tree = await self._extract_accessibility_tree()
                formatted_elements = await self._format_elements(elements)
                formatted_ref_map = self._format_ref_map_for_llm()
                # 空内容告警: content和interactive_elements同时为空时记录WARNING,
                # 便于运维定位页面渲染异常(会话4b2ad987: 11次view_page返回空,LLM被迫盲操作)
                if not content and not formatted_elements:
                    logger.warning(
                        f"view_page returned empty content (url={state.get('url', '?')}, "
                        f"readyState={state.get('readyState', '?')}, "
                        f"scrollHeight={state.get('scrollHeight', 0)})"
                    )
                result_data = {
                    "content": content,
                    "interactive_elements": formatted_elements,
                    "ref_map": formatted_ref_map,
                    "page_state": state,
                    "screenshot": screenshot,
                    "accessibility_tree": accessibility_tree,
                    "snapshot_version": self._snapshot_version,
                    "pending_dialogs": self._get_pending_dialogs(),
                    "dialog_history": self._get_dialog_history(),
                }
                # 可见性摘要: 帮助LLM快速判断页面元素分布,决定是否需要滚动
                # 会话1146286e根因: LLM不知道有多少元素在视口外,对offscreen元素盲操作导致失败
                visible_count = sum(1 for el in elements if el.get("inViewport", True))
                offscreen_count = len(elements) - visible_count
                result_data["element_summary"] = {
                    "visible": visible_count,
                    "offscreen": offscreen_count,
                    "total": len(elements),
                }
                # SPA内容文本为空时的防误判提示(会话e4d0f778暴露:
                # VitePress等SPA的DOM文本提取可能返回空,但interactive_elements
                # 已正常提取。LLM误判"页面未加载"而频繁browser_restart。
                # 注入明确提示避免LLM误用browser_restart重置会话状态。)
                if not content and (formatted_elements or formatted_ref_map):
                    result_data["content_hint"] = (
                        "页面已加载(DOM文本提取为空但已检测到交互元素),"
                        "浏览器状态正常,请勿使用browser_restart。"
                        "请基于interactive_elements和ref_map操作元素,"
                        "或使用browser_console_exec检查具体DOM结构。"
                    )
                # include_diff: 操作后重新查看时识别SPA重渲染范围(新增/消失/变化元素)
                # _prev_ref_map为空(导航后首次快照)时返回has_diff=False,无前次可比
                if include_diff:
                    result_data["diff"] = self._compute_snapshot_diff()
                result = ToolResult(success=True, data=result_data)
            except Exception as e:
                result = ToolResult(success=False, message=f"查看页面失败: {str(e)}")
        self._log_action("view_page", result.success, time.monotonic() - start, include_diff=include_diff)
        return result

    async def screenshot(self, full_page: Optional[bool] = None) -> bytes:
        """截取页面截图

        Args:
            full_page: 是否整页
        """
        start = time.monotonic()
        async with self._operation_lock:
            await self._ensure_page()
            # 截图前等待页面加载完成: click等操作可能触发导航,此时readyState可能
            # 停留在loading/interactive。等待complete确保页面就绪,避免截图捕获到
            # 导航过渡态或因页面未就绪而失败(会话4b2ad987: click 50%截图缺失根因)。
            # 短超时(5s): 大多数页面已加载完成时会立即返回,仅导航场景额外等待。
            await self.wait_for_page_load(timeout=5)
            # 截图前等待DOM稳定: click/console_exec等操作可能触发异步DOM变化,
            # 立即截图可能捕获到过渡态或因页面未就绪而失败。
            # 短超时(3s)等待确保页面渲染完成,view_page等已稳定的方法几乎无额外开销。
            await self._wait_dom_stable(timeout=3)
            # 截图重试机制，防止偶发渲染异常导致任务中断
            for attempt in range(_SCREENSHOT_RETRIES + 1):
                try:
                    result = await self.page.screenshot(full_page=full_page, type="png")
                    self._log_action("screenshot", True, time.monotonic() - start, full_page=full_page)
                    return result
                except Exception as e:
                    if attempt < _SCREENSHOT_RETRIES:
                        logger.warning(f"Screenshot failed (retry {attempt + 1}): {str(e)}")
                        await asyncio.sleep(0.5 * (attempt + 1))
                    else:
                        self._log_action("screenshot", False, time.monotonic() - start, error=str(e))
                        raise

