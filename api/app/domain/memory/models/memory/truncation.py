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

"""工具结果截断：按工具类型的统一截断、动态截断与图片剥离。"""
import json
from typing import Any, Dict, List
from app.domain.memory.models.memory.core import (
    _BROWSER_ACTION_TOOLS,
    _BROWSER_RESULT_MAX_LENGTH,
    _BROWSER_VIEW_TOOLS,
    _DEEP_RESEARCH_RESULT_MAX_LENGTH,
    _DEEP_RESEARCH_TOOLS,
    _FILE_RESULT_MAX_LENGTH,
    _FILE_TOOLS,
    _SEARCH_RESULT_MAX_LENGTH,
    _SEARCH_TOOLS,
    _SHELL_RESULT_MAX_LENGTH,
    _SHELL_TOOLS,
    _TOOL_RESULT_MAX_LENGTH,
    logger,
)
from app.domain.memory.models.memory.browser_truncation import MemoryBrowserTruncationMixin
from app.domain.memory.models.memory.content import MemoryContentMixin


class MemoryTruncationMixin:
    """工具结果截断：按工具类型的统一截断、动态截断与图片剥离。"""

    @staticmethod
    def truncate_tool_result(content: Any, function_name: str = "") -> Any:
        """工具结果入库前截断 - 防止超长内容撑爆上下文

        不同工具类型有不同截断阈值：
        - 浏览器结果: 保留截图URL，截断DOM内容
        - 文件结果: 保留文件路径，截断文件内容
        - Shell结果: 保留前N字符
        - 搜索结果: 保留前N字符
        - 其他: 通用截断

        兼容多模态list格式：通过_extract_text_from_content统一提取文本后截断。
        合并: 与truncate_tool_result_dynamic共享_truncate_content_internal截断逻辑,
        统一使用_get_standard_max_len(覆盖deep_research),消除阈值表不一致。

        Args:
            content: 内容
            function_name: 函数名称
        """
        # 统一提取文本（兼容str和list两种content格式）
        text = MemoryContentMixin._extract_text_from_content(content)
        if not text:
            return content  # 空内容或非str非list，原样返回

        max_len = MemoryTruncationMixin._get_standard_max_len(function_name)
        return MemoryTruncationMixin._truncate_content_internal(text, function_name, max_len)

    @staticmethod
    def _get_standard_max_len(function_name: str) -> int:
        """获取工具结果的标准截断阈值"""
        if function_name in _BROWSER_VIEW_TOOLS or function_name in _BROWSER_ACTION_TOOLS:
            return _BROWSER_RESULT_MAX_LENGTH
        if function_name in _FILE_TOOLS:
            return _FILE_RESULT_MAX_LENGTH
        if function_name in _SHELL_TOOLS:
            return _SHELL_RESULT_MAX_LENGTH
        if function_name in _SEARCH_TOOLS:
            return _SEARCH_RESULT_MAX_LENGTH
        if function_name in _DEEP_RESEARCH_TOOLS:
            return _DEEP_RESEARCH_RESULT_MAX_LENGTH
        return _TOOL_RESULT_MAX_LENGTH

    @staticmethod
    def _truncate_content_internal(
        content: str, function_name: str, max_len: int, supports_images: bool = True,
    ) -> str:
        """合并: 工具结果截断共享内部实现

        统一处理JSON感知截断(浏览器/文件类保留结构化字段)与通用字符截断,
        被 truncate_tool_result(静态,固定阈值) 与 truncate_tool_result_dynamic(动态,token感知阈值)
        共同复用,消除两份重复的截断分支代码。

        Args:
            content: 已提取的纯文本内容(由_extract_text_from_content处理过)
            function_name: 工具名,用于JSON感知分支判定
            max_len: 截断阈值(由调用方决定: 固定/动态)
            supports_images: LLM是否支持图像输入,决定浏览器结果content预算分配
                (False时content 40%,True时25%。会话437cbc75根因修复)

        Returns:
            截断后的字符串(长度<=max_len + 截断标记, 或保留的JSON结构化字段)
        """
        # 浏览器查看类工具: 始终经过优先级截断处理,即使内容未超阈值。
        # 原因1: screenshot base64必须替换为[attached](base64通过多模态image_url块单独传递,不入库文本)
        # 原因2: 确保interactive_elements/ref_map等操作必需字段按优先级保留
        if function_name in _BROWSER_VIEW_TOOLS:
            try:
                data = json.loads(content)
                if isinstance(data, dict):
                    return MemoryBrowserTruncationMixin._truncate_browser_view_result(data, max_len, supports_images)
            except (json.JSONDecodeError, TypeError):
                pass

        if len(content) <= max_len:
            return content

        # JSON感知截断: 文件类保留结构化字段
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                if function_name in _FILE_TOOLS:
                    filepath = data.get("filepath", data.get("path", ""))
                    if filepath:
                        return json.dumps({
                            "filepath": filepath,
                            "content": f"(truncated, original {len(content)} chars, use shell_execute+python to read full file)"
                        }, ensure_ascii=False)
        except (json.JSONDecodeError, TypeError):
            pass

        return content[:max_len] + f"\n...(truncated, original {len(content)} chars)"

    def truncate_tool_result_dynamic(
            self, content: Any, function_name: str = "",
            token_counter: Any = None, context_window: int = 0,
    ) -> Any:
        """基于剩余token预算动态截断工具结果

        双向动态策略(会话7720e91d根因修复):
        旧版仅向下缩减(紧张时1/4、中等时1/2、充足时标准),但页面快照遵循
        "只在当前会话上下文临时存在"原则——旧快照由evict_browser_view_content驱逐,
        当前快照是LLM决策的唯一依据。固定12000字符阈值在上下文充足时过度截断,
        LLM看不到完整interactive_elements→误判"被压缩"→反复browser_view循环(24次工具调用)。

        新策略: 上下文充足时向上扩展,让当前快照获得更大预算:
        - 剩余空间充足(>70%): 阈值×2.0(浏览器24000),完整展示页面元素
        - 剩余空间较充足(50%-70%): 阈值×1.5(浏览器18000),兼顾元素覆盖与上下文
        - 剩余空间正常(20%-50%): 标准阈值(浏览器12000)
        - 剩余空间紧张(<20%): 阈值÷4(浏览器3000),仅保留关键信息

        合并: 与truncate_tool_result共享_truncate_content_internal截断逻辑,
        仅在max_len计算上动态化(基于剩余token预算)。

        兼容多模态list格式：通过_extract_text_from_content统一提取文本后截断。

        Args:
            content: 内容
            function_name: 函数名称
            token_counter: 令牌计数器
            context_window: 上下文窗口
        """
        # 统一提取文本（兼容str和list两种content格式）
        text = self._extract_text_from_content(content)
        if not text:
            return content  # 空内容或非str非list，原样返回

        max_len = self._get_standard_max_len(function_name)

        # 动态调整: 基于剩余token预算双向伸缩
        if token_counter and context_window > 0:
            try:
                current_tokens = token_counter.count_messages(self.messages)
                remaining_ratio = 1.0 - (current_tokens / context_window)

                if remaining_ratio < 0.2:
                    max_len = max_len // 4  # 紧张: 1/4阈值
                elif remaining_ratio < 0.5:
                    max_len = max_len // 2  # 正常: 1/2阈值
                elif remaining_ratio > 0.7:
                    max_len = int(max_len * 2.0)  # 充足: 2倍阈值(页面快照临时性原则)
                elif remaining_ratio > 0.5:
                    max_len = int(max_len * 1.5)  # 较充足: 1.5倍阈值
            except Exception as e:
                # token计数失败降级使用默认max_len(不阻断截断)
                logger.debug(f"Dynamic truncation threshold calculation failed, using default: {e}")

        return MemoryTruncationMixin._truncate_content_internal(text, function_name, max_len)

    @staticmethod
    def strip_image_data(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """清理图片base64数据 - 压缩阶段将图片替换为文本标记，避免上下文溢出

        注意: 此方法为压缩专用,不会原地修改messages也不会标记dirty。
        如需在LLM调用后驱逐截图(防止累积),请使用 evict_image_data 实例方法。

        Args:
            messages: 消息列表
        """
        cleaned = []
        for msg in messages:
            m = dict(msg)
            content = m.get("content")
            if isinstance(content, list):
                new_content = []
                for item in content:
                    if isinstance(item, dict):
                        if item.get("type") == "image_url":
                            url = item.get("image_url", {}).get("url", "")
                            if url.startswith("data:image"):
                                new_content.append({
                                    "type": "text",
                                    "text": "[image data removed for context compression]",
                                })
                            else:
                                new_content.append(item)
                        else:
                            new_content.append(item)
                    else:
                        new_content.append(item)
                m["content"] = new_content
            cleaned.append(m)
        return cleaned
