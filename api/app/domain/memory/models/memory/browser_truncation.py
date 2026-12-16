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

"""浏览器结果截断：视图/交互元素裁剪与图片、页面内容驱逐。"""
import json
from typing import Any
from app.domain.memory.models.memory.core import (
    _BROWSER_VIEW_TOOLS,
    logger,
)


class MemoryBrowserTruncationMixin:
    """浏览器结果截断：视图/交互元素裁剪与图片、页面内容驱逐。"""

    # ==================== 浏览器工具结果优先级截断 ====================

    @staticmethod
    def _truncate_browser_view_result(data: dict, max_len: int, supports_images: bool = True) -> str:
        """浏览器查看类工具(browser_view/navigate/restart)结果优先级截断

        预算分配策略(会话cd71121a/437cbc75根因修复):
        旧版按优先级顺序添加字段,interactive_elements(389个元素=116KB JSON)占满
        12KB预算后break,导致content字段被完全丢弃。LLM只收到54个交互元素但无
        任何页面文本,误判"browser_view返回空结果"而滥用console_exec探测(10次)。

        自适应预算(会话437cbc75根因修复):
        supports_images=False时(如deepseek-v4-flash),截图被替换为[attached]文本标记,
        零信息价值。content字段成为LLM理解页面内容的唯一通道,需更多预算。
        supports_images=True时(如GLM-5.2),截图通过image_url块传递,可补偿文本截断,
        content预算可较低。
        - supports_images=False: content 40% / interactive_elements 40% / ref_map 20%
        - supports_images=True:  content 25% / interactive_elements 55% / ref_map 20%
        - ref_map: 占用interactive_elements之后的剩余预算(约20%)
        - accessibility_tree: 辅助通道,有剩余空间时才添加

        注意: interactive_elements/ref_map/content即使为空也必须包含在结果中。
        会话3c4debd1暴露: 空值被跳过后LLM看不到字段存在,误判"页面未加载/字段缺失"
        而滥用browser_console_exec查找元素(27次调用)。

        兼容ToolResult包装格式(会话392252b6根因修复):
        _build_tool_message_content 传入的是 text_result.model_dump_json(),
        结构为 {"success":bool,"message":str,"data":{...}}。若不解包,data.get("page_state")
        取顶层返回{},所有字段变空,LLM看到空browser_view结果陷入"view空→console_exec→
        navigate"循环(44次操作 vs 历史会话17次)。此处与_unpack_content_data同源解包。
        """
        # 解包ToolResult外层包装: {"success":..,"data":{...}} → 内层data
        inner = data.get("data")
        if isinstance(inner, dict):
            data = inner
        # 基础结构: 轻量字段,总是完整保留
        result: dict = {
            "screenshot": "[attached]" if data.get("screenshot") else "",
            "page_state": data.get("page_state", {}),
            "pending_dialogs": data.get("pending_dialogs", []),
            "dialog_history": data.get("dialog_history", []),
            "snapshot_version": data.get("snapshot_version", 0),
            # 元素摘要保留(会话1a002224根因修复): element_summary含visible/offscreen/total
            # 计数,让LLM知道interactive_elements列表是否完整。旧版截断时丢弃此字段,
            # LLM看到content被截断后误判"整个页面被压缩",反复抱怨"看不到交互元素"。
            # 保留后LLM可确认"128 total,全部在interactive_elements中",消除压缩焦虑。
            "element_summary": data.get("element_summary", {}),
        }
        # content_hint: SPA空内容防误判提示(轻量,总是保留,引导LLM勿用browser_restart)
        content_hint = data.get("content_hint")
        if content_hint:
            result["content_hint"] = content_hint

        # 计算可用预算(总阈值减去轻量字段的开销)
        base_json = json.dumps(result, ensure_ascii=False)
        available = max_len - len(base_json)
        if available <= 0:
            return json.dumps(result, ensure_ascii=False)

        # 预算分配策略(会话b143f0be/437cbc75/81c801c5根因修复):
        # 旧版35% content保底+interactive_elements吃满剩余→ref_map因break被完全丢弃,
        # LLM看到interactive_elements但无ref_map→无法用@eN点击→退化为text/console_exec。
        # 新策略: 三字段独立预算,ref_map保底20%确保LLM始终能解析ref引用:
        # - supports_images=True:  content 25%(截图补偿文本截断)
        # - supports_images=False: 按content大小自适应(文本LLM无截图通道,但需平衡elements):
        #   · content>8KB(DOM树提取,企业App): content 40%(内容多,需更多预算理解页面)
        #   · content≤8KB(文档容器提取,文档页): content 25%(内容少,elements多,需更多元素预算)
        # - interactive_elements: 剩余预算,操作目标元素列表
        # - ref_map: 20%保底,ref引用映射(LLM通过@eN定位元素的关键)
        # - accessibility_tree: 有剩余空间时才添加(辅助通道)
        content_value = data.get("content", "")
        content_len = len(content_value) if isinstance(content_value, str) else 0
        if not supports_images and content_len > 8000:
            # 内容重型页面(企业App,DOM树提取30K+): content需更多预算
            CONTENT_RESERVE_RATIO = 0.40
        else:
            # 多模态LLM 或 元素重型页面(文档页,文档容器提取≤8KB): elements需更多预算
            CONTENT_RESERVE_RATIO = 0.25
        REF_MAP_RESERVE_RATIO = 0.20
        content_budget = min(content_len, int(available * CONTENT_RESERVE_RATIO))

        # 先添加content(保底预算),确保LLM获得页面文本
        # 方案A: content_truncated标记解锁console_exec护栏(会话437cbc75根因修复)
        # content被截断时,护栏前提"content已包含DOM树文本"失效,
        # 允许LLM用console_exec补偿提取被截断的表格/弹窗文本。
        # 标记始终存在(True/False),避免LLM因字段缺失误判页面未加载。
        #
        # 截断标记增强(会话1a002224根因修复): 旧标记"...(truncated)"仅告知内容被截断,
        # LLM误判"整个页面被压缩"而反复抱怨"看不到交互元素"。新标记明确区分:
        # content文本被截断 ≠ interactive_elements被截断。LLM看到标记后可直接转向
        # interactive_elements列表操作,或用console_exec提取被截断的文本,无需猜测。
        # 措辞中性化(会话dcdf8420根因修复): "truncated"一词引发LLM"信息丢失"焦虑,
        # LLM看到element_summary.total与列表数量不匹配后自行推断"被压缩"。改用"preview"
        # 表述,明确这是预览而非全文,interactive_elements/ref_map完整可用。
        if content_value and content_len > content_budget:
            # content超预算: 截断到保底预算内,标记增强引导LLM转向elements
            _TRUNC_MARK = 80  # 截断标记预留(增强版引导文本)
            _TRUNC_SUFFIX = (
                "...(content preview, interactive_elements and ref_map are complete, "
                "use console_exec for full text if needed)"
            )
            result["content"] = content_value[:max(0, content_budget - _TRUNC_MARK)] + _TRUNC_SUFFIX
            result["content_truncated"] = True
        else:
            result["content"] = content_value or ""
            result["content_truncated"] = False

        # interactive_elements: 截断时为ref_map预留保底空间,避免ref_map被完全丢弃
        elements_value = data.get("interactive_elements", [])
        result["interactive_elements"] = elements_value
        # ref_map为空时不预留预算,interactive_elements可获得全部剩余空间
        ref_map_value = data.get("ref_map", [])
        ref_map_budget = int(available * REF_MAP_RESERVE_RATIO) if ref_map_value else 0
        current_json = json.dumps(result, ensure_ascii=False)
        if len(current_json) > max_len and elements_value:
            # 为ref_map预留预算,interactive_elements最多用到 max_len - ref_map_budget
            # 视口优先截断(会话6a6a0d05根因修复): 识别_format_elements输出的offscreen分隔行,
            # 优先保留visible组(含Dialog表单元素),避免盲目头部截断在预算紧张时丢弃弹窗内表单
            # 元素。旧版_truncate_field_to_fit盲目保留value[:mid],Element Plus Dialog通过Vue
            # teleport渲染,表单元素虽在visible组(优先级)但可能因offscreen占用预算被截断。
            result["interactive_elements"] = MemoryBrowserTruncationMixin._truncate_interactive_elements(
                result, elements_value, max_len - ref_map_budget
            )

        # ref_map: 保底预算,确保LLM始终能解析@eN引用(不被interactive_elements挤占)
        result["ref_map"] = ref_map_value
        current_json = json.dumps(result, ensure_ascii=False)
        if len(current_json) > max_len and ref_map_value:
            result["ref_map"] = MemoryBrowserTruncationMixin._truncate_field_to_fit(
                result, "ref_map", ref_map_value, max_len
            )

        # accessibility_tree: 辅助通道,有剩余空间时才添加
        accessibility_value = data.get("accessibility_tree", "")
        if accessibility_value:
            result["accessibility_tree"] = accessibility_value
            current_json = json.dumps(result, ensure_ascii=False)
            if len(current_json) > max_len:
                result["accessibility_tree"] = MemoryBrowserTruncationMixin._truncate_field_to_fit(
                    result, "accessibility_tree", accessibility_value, max_len
                )

        return json.dumps(result, ensure_ascii=False)

    @staticmethod
    def _truncate_field_to_fit(
        result: dict, field_name: str, value: Any, max_len: int,
    ) -> Any:
        """截断列表或字符串字段,使整体JSON不超过max_len

        列表: 优先丢弃尾部元素(offscreen元素通常在尾部,且LLM更关注视口内可见元素)。
        字符串: 截断尾部并添加截断标记。
        使用二分查找确定最大可保留量,O(log n)复杂度。
        """
        _TRUNC_MARK = 50  # 截断标记+键名的字符预留

        if isinstance(value, list):
            if not value:
                return value
            # 二分查找最大可保留元素数
            lo, hi = 0, len(value)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                result[field_name] = value[:mid]
                size = len(json.dumps(result, ensure_ascii=False))
                if size <= max_len - _TRUNC_MARK:
                    lo = mid
                else:
                    hi = mid - 1
            truncated = list(value[:lo])
            if lo < len(value):
                truncated.append(f"...({len(value) - lo} more items truncated)")
            return truncated

        if isinstance(value, str):
            if not value:
                return value
            # 二分查找最大可保留字符数
            lo, hi = 0, len(value)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                result[field_name] = value[:mid]
                size = len(json.dumps(result, ensure_ascii=False))
                if size <= max_len - _TRUNC_MARK:
                    lo = mid
                else:
                    hi = mid - 1
            return value[:lo] + "...(truncated)" if lo < len(value) else value[:lo]

        return value

    # ==================== interactive_elements 视口优先截断 ====================

    @staticmethod
    def _truncate_interactive_elements(
        result: dict, elements: list, max_len: int,
    ) -> list:
        """视口优先截断 interactive_elements 文本行列表(会话6a6a0d05根因修复)

        _format_elements已将visible元素排在前面、offscreen排在后面(以
        "--- offscreen elements"分隔行分隔)。但旧版_truncate_field_to_fit盲目
        二分保留头部value[:mid],预算紧张时存在两个问题:
        ① visible组内部被截断,Dialog表单元素(优先级,排在状态元素之后)丢失;
        ② mid跨越分隔行时,offscreen元素占用了本该给visible的预算。

        视口优先策略(利用offscreen分隔行识别分区):
        1. 优先保留visible组全部(visible含Dialog表单元素,是当前决策关键)
        2. visible组自身超预算时,二分截断visible组(保留头部=状态/弹窗元素)
        3. 剩余预算填充offscreen组(保留分隔行+尽可能多的offscreen元素)
        4. 无offscreen分隔行时退化为_truncate_field_to_fit(向后兼容旧格式)

        Args:
            result: 截断结果dict(会原地修改interactive_elements字段用于尺寸测算)
            elements: interactive_elements文本行列表(_format_elements输出)
            max_len: interactive_elements字段的最大字符预算

        Returns:
            截断后的列表(含截断标记行)
        """
        if not elements:
            return elements

        _TRUNC_MARK = 80  # 截断标记预留

        # 定位offscreen分隔行(_format_elements输出 "--- offscreen elements (N total..." )
        offscreen_start = None
        for i, item in enumerate(elements):
            if isinstance(item, str) and item.startswith("--- offscreen elements"):
                offscreen_start = i
                break

        # 无offscreen分隔行: 退化为通用截断(向后兼容无分区格式的旧数据/测试用例)
        if offscreen_start is None:
            return MemoryBrowserTruncationMixin._truncate_field_to_fit(
                result, "interactive_elements", elements, max_len
            )

        visible_part = elements[:offscreen_start]      # visible元素行(含可能的visible omitted标记)
        offscreen_part = elements[offscreen_start:]    # 分隔行+offscreen元素行+原omitted标记

        def _fits(kept_visible: list, kept_offscreen: list) -> bool:
            """测算保留指定内容后整体JSON是否在预算内(原地修改result用于测算)"""
            result["interactive_elements"] = kept_visible + kept_offscreen
            return len(json.dumps(result, ensure_ascii=False)) <= max_len - _TRUNC_MARK

        # Step1: 优先保留visible组全部
        if _fits(visible_part, []):
            kept_visible = list(visible_part)
            # Step2: 剩余预算填充offscreen组
            if _fits(kept_visible, offscreen_part):
                # 全部保留(无需截断),返回完整列表
                return kept_visible + list(offscreen_part)
            # offscreen组需截断: 保留分隔行(让LLM知道存在offscreen元素)+尽可能多的offscreen元素
            separator = [offscreen_part[0]] if offscreen_part else []
            # 实际offscreen元素行(剔除分隔行和原omitted标记,末尾会重新追加新omitted标记)
            offscreen_elems = offscreen_part[1:]
            if offscreen_elems:
                lo, hi = 0, len(offscreen_elems)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if _fits(kept_visible, separator + offscreen_elems[:mid]):
                        lo = mid
                    else:
                        hi = mid - 1
                kept_offscreen = separator + list(offscreen_elems[:lo])
                omitted = len(offscreen_elems) - lo
                if omitted > 0:
                    kept_offscreen.append(
                        f"... ({omitted} more offscreen elements below viewport, scroll to reveal)"
                    )
                return kept_visible + kept_offscreen
            # 仅有分隔行无实际offscreen元素: 保留分隔行
            return kept_visible + separator

        # visible组自身超预算: 二分截断visible组(保留头部=状态/弹窗优先级元素)
        # _format_elements已按>>排序,保留头部即优先保留Dialog弹窗内表单元素
        lo, hi = 0, len(visible_part)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if _fits(visible_part[:mid], []):
                lo = mid
            else:
                hi = mid - 1
        kept_visible = list(visible_part[:lo])
        omitted_visible = len(visible_part) - lo
        if omitted_visible > 0:
            kept_visible.append(
                f"... ({omitted_visible} more visible elements below viewport, "
                f"viewport/dialog elements preserved first)"
            )
        return kept_visible

    def evict_image_data(self) -> int:
        """LLM调用后驱逐图片数据,防止截图在记忆中累积

        浏览器截图(browser_view/navigate/restart的screenshot)仅在当前LLM决策时
        需要,决策完成后应从记忆中移除。旧实现将截图作为image_url块持久化到记忆
        且永不清理(strip_image_data定义但从未调用),导致多次browser_view调用的
        截图累积(~1.5K tokens/张),挤占有效上下文,LLM决策退化。

        根因(会话392252b6 vs 6794ac3c): 10次browser_view截图累积~15K tokens,
        LLM可用上下文缩减,陷入"view空→console_exec扒DOM→navigate重试"循环(44次
        操作 vs 历史会话17次)。

        策略: 原地清理self.messages中所有image_url块,替换为轻量文本标记。
        文本部分(screenshot="[attached]"标记)保留,让LLM知道曾展示过截图。

        Returns:
            被驱逐的图片数量(用于日志观测)
        """
        evicted = 0
        for msg in self.messages:
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            new_content = []
            modified = False
            for item in content:
                if isinstance(item, dict) and item.get("type") == "image_url":
                    url = item.get("image_url", {}).get("url", "")
                    if url.startswith("data:image"):
                        evicted += 1
                        modified = True
                        new_content.append({
                            "type": "text",
                            "text": "[image已驱逐:仅用于上次决策,不持久化]",
                        })
                        continue
                new_content.append(item)
            if modified:
                msg["content"] = new_content
        if evicted > 0:
            self._dirty = True
            logger.debug(f"Memory eviction: evicted {evicted} images (screenshots/user images, preventing context bloat)")
        return evicted

    def evict_browser_view_content(self) -> int:
        """LLM调用后驱逐浏览器页面快照内容,防止旧快照累积挤占上下文

        浏览器页面快照(browser_view/navigate/restart的interactive_elements/ref_map/
        content)仅在当前LLM决策时需要,决策完成后应从记忆中移除。与evict_image_data
        同理:旧快照在页面操作(点击/滚动/导航)后已过期(ref漂移、元素变化),保留会导致
        LLM引用过期元素或误判页面状态。

        设计原则(参考9e1e5363提交节点): 页面快照只在当前会话上下文中临时存在,用于
        本次任务决策,不自动写入长期记忆。evict_image_data已处理截图(base64),本方法
        处理文本部分(interactive_elements/ref_map/content),两者协同实现快照全驱逐。

        策略: 将所有browser_view类tool消息的文本内容替换为压缩摘要(仅保留URL/标题/
        元素计数),复用_compress_tool_content的browser_view压缩逻辑。已是摘要的跳过。
        注: 本方法在evict_image_data之后调用,图片块已替换为文本标记,可安全将list
        content合并为string。

        Returns:
            被驱逐内容的消息数量(用于日志观测)
        """
        evicted = 0
        # 保留最近一条browser_view快照不驱逐: LLM在操作(点击/输入)后需查看最新页面
        # 状态(checked/selected等标记)进行结果验证,驱逐最新快照会迫使LLM重新browser_view
        # 或退化为console_exec查询(会话d1eb3b5c根因)。仅驱逐更早的过期快照。
        last_view_idx = -1
        for i in range(len(self.messages) - 1, -1, -1):
            msg = self.messages[i]
            if self.get_message_role(msg) != "tool":
                continue
            if msg.get("function_name", "") in _BROWSER_VIEW_TOOLS:
                last_view_idx = i
                break
        for i, msg in enumerate(self.messages):
            if self.get_message_role(msg) != "tool":
                continue
            fn = msg.get("function_name", "")
            if fn not in _BROWSER_VIEW_TOOLS:
                continue
            # 跳过最近一条快照: 保留完整内容供LLM验证操作结果
            if i == last_view_idx:
                continue
            content = msg.get("content", "")
            # 提取工具结果文本(兼容str和list两种content格式)
            # list格式: 第一个text项是工具结果JSON,后续是驱逐标记等(不参与压缩)
            if isinstance(content, list):
                text_item = next(
                    (i for i in content if isinstance(i, dict) and i.get("type") == "text"),
                    None,
                )
                text = text_item.get("text", "") if text_item else ""
            elif isinstance(content, str):
                text = content
            else:
                continue
            # 已是压缩摘要或空内容: 跳过(避免重复压缩)
            if not text or text.startswith("(compressed)"):
                continue
            # 压缩为轻量摘要(URL/标题/元素计数),替换原始内容
            msg["content"] = self._compress_tool_content(text, fn)
            evicted += 1
        if evicted > 0:
            self._dirty = True
            logger.debug(f"Memory eviction: evicted {evicted} browser snapshot contents (preventing context bloat)")
        return evicted
