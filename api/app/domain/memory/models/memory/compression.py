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

"""记忆压缩：工具内容压缩、连续消息合并与分层压缩入口。"""
import json
from app.domain.agents.tools.mcp_runtime.search import extract_search_candidates
from typing import Any, Dict, List, Optional
from app.domain.memory.models.memory.core import (
    CompressionLevel,
    _BROWSER_ACTION_TOOLS,
    _BROWSER_CONTENT_THRESHOLD,
    _BROWSER_DATA_TOOLS,
    _BROWSER_VIEW_TOOLS,
    _COMPRESSION_SUMMARY_PER_OP,
    _FILE_CONTENT_KEEP,
    _FILE_TOOLS,
    _MAX_MESSAGES_HARD,
    _MAX_MESSAGES_SOFT,
    _MCP_SEARCH_TOOLS,
    _MCP_TOOL_PREFIX,
    _PROTECT_HEAD_COUNT,
    _PROTECT_TAIL_COUNT,
    _SEARCH_RESULT_KEEP,
    _SEARCH_RESULT_THRESHOLD,
    _SEARCH_TOOLS,
    _SESSION_SUMMARY_INJECT_MAX,
    _SHELL_OUTPUT_KEEP,
    _SHELL_TOOLS,
    _TOOL_RESULT_MAX_LENGTH,
    logger,
)
from app.domain.memory.models.memory.content import MemoryContentMixin


class MemoryCompressionMixin:
    """记忆压缩：工具内容压缩、连续消息合并与分层压缩入口。"""

    def _summarize_tool_operation(self, fn: str, content: Any) -> str:
        """从单个工具消息中提取操作摘要（用于压缩前累积到 session_summary）

        兼容多模态list格式：通过_extract_text_from_content统一提取文本后解析。
        """
        if fn in _BROWSER_VIEW_TOOLS:
            text = self._extract_text_from_content(content)
            if text:
                data = self._unpack_content_data(text)
                if data:
                    page_state = data.get("page_state", {})
                    url = page_state.get("url", "")
                    title = page_state.get("title", "")
                    desc = f"访问页面: {url}" + (f", {title}" if title else "")
                    return desc[:_COMPRESSION_SUMMARY_PER_OP]
            return f"浏览器查看: {fn}"
        if fn in _BROWSER_ACTION_TOOLS:
            return f"浏览器操作: {fn}"
        if fn in _BROWSER_DATA_TOOLS:
            # console_exec: 提取JS返回值摘要,便于会话进展回溯
            text = self._extract_text_from_content(content)
            if text:
                data = self._unpack_content_data(text)
                if data:
                    result = data.get("result", "")
                    if result is not None and str(result).strip():
                        return f"JS执行结果: {str(result)[:_COMPRESSION_SUMMARY_PER_OP]}"
            return f"浏览器JS执行: {fn}"
        if fn in _FILE_TOOLS:
            text = self._extract_text_from_content(content)
            if text:
                data = self._unpack_content_data(text)
                if data:
                    filepath = data.get("filepath", data.get("path", ""))
                    if filepath:
                        return f"文件操作: {filepath}"[:_COMPRESSION_SUMMARY_PER_OP]
            return f"文件操作: {fn}"
        if fn in _SHELL_TOOLS:
            text = self._extract_text_from_content(content)
            if text:
                data = self._unpack_content_data(text)
                if data:
                    console = data.get("console", [])
                    if isinstance(console, list) and console:
                        last = console[-1]
                        if isinstance(last, dict):
                            cmd = last.get("command", "")
                            if cmd:
                                return f"执行命令: {cmd}"[:_COMPRESSION_SUMMARY_PER_OP]
                    cmd = data.get("command", "")
                    if cmd:
                        return f"执行命令: {cmd}"[:_COMPRESSION_SUMMARY_PER_OP]
            return f"执行命令: {fn}"
        if fn in _SEARCH_TOOLS:
            return f"网络搜索: {fn}"
        # MCP工具搜索: 提取候选工具名到摘要,防止emergency_compact后重复搜索
        if fn in _MCP_SEARCH_TOOLS:
            text = self._extract_text_from_content(content)
            if text:
                candidates = extract_search_candidates(text)
                if candidates:
                    return f"MCP工具发现: {','.join(candidates[:3])}"[:_COMPRESSION_SUMMARY_PER_OP]
            return f"MCP工具搜索: {fn}"
        if fn.startswith(_MCP_TOOL_PREFIX):
            return f"MCP工具: {fn}"[:_COMPRESSION_SUMMARY_PER_OP]
        return f"工具调用: {fn}"

    @staticmethod
    def _compress_tool_content(content: Any, fn: str) -> str:
        """统一工具内容压缩 — 按 tool 类型选择策略，JSON 感知

        Phase E简化: 合并原 _compress_browser_view_content/_compress_search_content/
        _compress_shell_content/_compress_file_content 四个分工具方法为一个统一入口。
        保留 JSON 感知能力(browser/shell/file提取结构化字段), 其他工具统一截断。

        兼容多模态list格式：通过_extract_text_from_content统一提取文本后压缩。
        兼容ToolResult包装格式：通过_unpack_content_data解包data子对象（与_summarize_tool_operation一致）。
        """
        # 统一提取文本（兼容str和list两种content格式）
        text = MemoryContentMixin._extract_text_from_content(content)
        if not text:
            return f"({fn} output removed)"
        content = text  # 后续基于提取的文本压缩

        # 兼容ToolResult包装格式：解包data子对象后重新序列化
        # 使browser_view/shell/file分支能直接访问page_state/console/filepath等字段
        unpacked = MemoryContentMixin._unpack_content_data(content)
        if unpacked is not None:
            content = json.dumps(unpacked, ensure_ascii=False)

        # browser_view: 提取页面状态摘要(url/title/元素数/截图标记)
        if fn in _BROWSER_VIEW_TOOLS:
            return MemoryCompressionMixin._compress_browser_view_content(content)
        # browser_console_exec: 保留JS返回值(result字段),仅截断过长结果
        # 与click等动作工具不同,console_exec返回LLM需要读取的数据,
        # 压缩为"executed"会丢失返回值(会话e3f0762b根因)
        if fn in _BROWSER_DATA_TOOLS:
            if len(content) <= _TOOL_RESULT_MAX_LENGTH:
                return content
            return content[:_TOOL_RESULT_MAX_LENGTH] + "\n...(console_exec result truncated)"
        # browser_action: 仅保留操作标记
        if fn in _BROWSER_ACTION_TOOLS:
            return f"({fn} executed)"
        # shell: JSON感知去重(仅保留最后一条console) + 截断
        # 截断标记注明原始长度并引导LLM改用文件方式,避免反复读取(会话ac5503b3根因)
        if fn in _SHELL_TOOLS:
            return MemoryCompressionMixin._compress_shell_content(content)
        # file: 提取文件路径 + 截断
        # 截断标记注明原始长度并引导LLM改用脚本方式,避免反复读取(会话5acf5aa2根因:
        # file_content_keep=400截断后标记不明确,LLM误判为工具错误反复拆分文件读取)
        if fn in _FILE_TOOLS:
            return MemoryCompressionMixin._compress_file_content(content)
        # search: 截断
        if fn in _SEARCH_TOOLS:
            if len(content) <= _SEARCH_RESULT_THRESHOLD:
                return content
            return content[:_SEARCH_RESULT_KEEP] + "\n...(search results truncated)"
        # 其他工具: 通用截断
        if len(content) <= _TOOL_RESULT_MAX_LENGTH:
            return content
        return content[:_TOOL_RESULT_MAX_LENGTH] + "\n...(truncated)"

    @staticmethod
    def _compress_browser_view_content(content: str) -> str:
        """压缩 browser_view 类页面内容：阈值内原样保留，否则提取页面摘要或移除"""
        if len(content) <= _BROWSER_CONTENT_THRESHOLD:
            return content
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                parts = []
                if "page_state" in data:
                    state = data["page_state"]
                    parts.append(f"[page: {state.get('url', '?')}, title: {state.get('title', '?')}]")
                    if state.get("hasBlockingElement"):
                        parts.append("[has blocking element]")
                if "interactive_elements" in data:
                    elements = data["interactive_elements"]
                    if isinstance(elements, list):
                        parts.append(f"[{len(elements)} interactive elements]")
                if data.get("screenshot"):
                    # 截图base64不入压缩文本：已通过多模态image_url块传递，此处仅留标记
                    parts.append("[screenshot: attached]")
                if parts:
                    return "(compressed) " + " ".join(parts)
        except (json.JSONDecodeError, TypeError):
            pass
        return "(browser content removed for context compression)"

    @staticmethod
    def _compress_shell_content(content: str) -> str:
        """压缩 shell 类内容：保留最后一条 console 的命令/输出并在超长时截断"""
        try:
            data = json.loads(content)
            if isinstance(data, dict) and "console" in data:
                console = data["console"]
                if isinstance(console, list) and console:
                    summarized = MemoryCompressionMixin._summarize_last_console(console[-1])
                    if summarized is not None:
                        return json.dumps(
                            {"console": [summarized]},
                            ensure_ascii=False,
                        )
        except (json.JSONDecodeError, TypeError):
            pass
        if len(content) <= _SHELL_OUTPUT_KEEP:
            return content
        return (
            content[:_SHELL_OUTPUT_KEEP]
            + f"\n...(shell output truncated, original {len(content)} chars, "
            "this is context compression not tool error, "
            "write result to file then read_file short summary for full content)"
        )

    @staticmethod
    def _summarize_last_console(entry: Any) -> Optional[dict]:
        """提取最后一条 console 的命令与截断后输出（非法条目返回 None）"""
        if not isinstance(entry, dict):
            return None
        output = entry.get("output", "")
        command = entry.get("command", "")
        if len(output) > _SHELL_OUTPUT_KEEP:
            output = (
                output[:_SHELL_OUTPUT_KEEP]
                + f"\n...(shell output truncated, original {len(output)} chars, "
                "this is context compression not tool error, "
                "write result to file then read_file short summary for full content)"
            )
        return {"command": command, "output": output}

    @staticmethod
    def _compress_file_content(content: str) -> str:
        """压缩文件类内容：保留文件路径摘要或在超长时截断并提示改用脚本读取"""
        if len(content) <= _FILE_CONTENT_KEEP:
            return content
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                filepath = data.get("filepath", data.get("path", ""))
                if filepath:
                    return (
                        f"(file: {filepath}, content truncated, original {len(content)} chars, "
                        "this is context compression not tool error, "
                        "use shell_execute+python to read full file and generate deliverable)"
                    )
        except (json.JSONDecodeError, TypeError):
            pass
        return (
            content[:_FILE_CONTENT_KEEP]
            + f"\n...(file content truncated, original {len(content)} chars, "
            "this is context compression not tool error, "
            "use shell_execute+python to read full file and generate deliverable)"
        )

    def _merge_consecutive_tool_messages(self) -> None:
        """合并连续的tool消息,减少消息数量(仅合并非并行的连续tool消息)

        修复: 原实现仅按function_name合并,会丢失同一assistant(tool_calls)并行调用的
        tool消息结果(如LLM并行调用2个search_web时,第二条结果会被第一条覆盖)。
        丢失后sanitize_tool_message_pairing补全为"(missing)"错误消息,导致LLM反复重试。

        新策略: 跟踪每个tool消息所属的assistant(tool_calls),仅合并不同assistant轮次
        的连续同function_name tool消息,同一assistant的并行tool消息全部保留。

        合并场景示例(合法合并):
            assistant(tool_calls=[shell_exec_1]) → tool(shell_exec_1)
            assistant(tool_calls=[shell_exec_2]) → tool(shell_exec_2)  ← 紧邻上一条tool
            注: 实际上中间隔着assistant,不会触发合并,此场景几乎不发生

        不合并场景示例(并行调用保护):
            assistant(tool_calls=[search_web_A, search_web_B])
              → tool(search_web_A)  ← 与下一条同fn但属同一assistant,不合并
              → tool(search_web_B)
        """
        if len(self.messages) <= _PROTECT_HEAD_COUNT + _PROTECT_TAIL_COUNT:
            return

        # 构建 tool_call_id → assistant_index 映射,用于判断tool消息所属的assistant轮次
        tool_call_to_assistant: Dict[str, int] = {}
        for i, msg in enumerate(self.messages):
            if self.get_message_role(msg) == "assistant" and msg.get("tool_calls"):
                for tc in msg["tool_calls"]:
                    tc_id = tc.get("id")
                    if tc_id:
                        tool_call_to_assistant[tc_id] = i

        merged: List[Dict[str, Any]] = []
        for msg in self.messages:
            if self.get_message_role(msg) != "tool":
                merged.append(msg)
                continue

            fn = msg.get("function_name", "")
            tc_id = msg.get("tool_call_id", "")
            current_assistant_idx = tool_call_to_assistant.get(tc_id, -1)

            if (
                merged
                and self.get_message_role(merged[-1]) == "tool"
                and merged[-1].get("function_name") == fn
            ):
                # 检查是否属于同一assistant(并行调用),若是则不合并
                prev_tc_id = merged[-1].get("tool_call_id", "")
                prev_assistant_idx = tool_call_to_assistant.get(prev_tc_id, -1)
                if prev_assistant_idx == -1 or current_assistant_idx == -1:
                    # 无法确定归属(历史数据异常): 保守不合并,保留两条
                    merged.append(msg)
                elif prev_assistant_idx != current_assistant_idx:
                    # 不同assistant轮次: 合并(保留最后一条完整内容)
                    merged[-1] = msg
                else:
                    # 同一assistant的并行调用: 不合并,保留两条
                    merged.append(msg)
            else:
                merged.append(msg)

        if len(merged) < len(self.messages):
            reduced = len(self.messages) - len(merged)
            self.messages = merged
            self.metrics.message_count = len(self.messages)
            logger.debug(f"Merged consecutive tool messages: reduced {reduced}, remaining {len(self.messages)}")

    def _prepare_compression(self) -> None:
        """压缩前置准备 — 提取关键事实 + 追加会话摘要(公共逻辑提取)

        compact与emergency_compact的公共前置逻辑:
        1. 追加压缩摘要到session_summary(防失忆,压缩前保留进展)
        2. 提取关键事实到key_facts(压缩后注入系统提示)

        提取为独立方法避免逻辑重复,确保两层压缩的关键事实/摘要一致性和维护性。
        """
        self._append_to_session_summary(self._build_compression_summary())
        self.extract_key_facts()

    def compact(self) -> None:
        """常规压缩 — 统一工具内容截断 + 连续tool消息合并

        Phase E简化: 使用 _compress_tool_content 统一方法替代4个分工具压缩方法。
        前置逻辑(摘要追加+关键事实提取)提取到_prepare_compression()复用。

        注: 浏览器页面快照(browser_view)的驱逐由 evict_browser_view_content 在
        每次LLM决策后立即执行,不依赖compact()。compact()仅处理其他工具结果的
        常规压缩与连续tool消息合并。
        """
        self._prepare_compression()
        for message in self.messages:
            if self.get_message_role(message) == "tool":
                fn = message.get("function_name", "")
                content = message.get("content", "")
                message["content"] = self._compress_tool_content(content, fn)

            if "reasoning_content" in message and not self._should_preserve_reasoning(message):
                del message["reasoning_content"]  # 非工具调用的reasoning_content可安全删除以节省上下文

        self._merge_consecutive_tool_messages()
        self.metrics.last_summary_index = len(self.messages)
        self.metrics.compact_count += 1
        self.metrics.last_compression_level = CompressionLevel.NORMAL
        self._dirty = True
        logger.debug(f"Regular compression completed, message count: {len(self.messages)}")

    def emergency_compact(self) -> None:
        """紧急压缩 — 保留系统提示 + 会话进展摘要 + 关键事实 + 最近N条消息

        Phase E简化: 合并原 aggressive_compact/minimal_compact 为单一紧急压缩层。
        当常规压缩(compact)无法有效降低上下文压力时触发，通过保留 head+summary+
        key_facts+tail 的精简结构大幅减少消息数，同时保留关键上下文防止失忆。

        边界对齐: tail起始位置向前扩展直到tail[0]非tool消息,确保tool消息配对完整。
        根因: head+tail拼接时,若tail[0]是tool消息,其配对的assistant(tool_calls)
        被截断到head之外,中间隔着summary_msg(system),导致tool消息孤立,
        触发OpenAI API 400错误 "Messages with role 'tool' must be a response..."。
        """
        if len(self.messages) <= _PROTECT_HEAD_COUNT + _PROTECT_TAIL_COUNT:
            return

        self._prepare_compression()

        head = self.messages[:_PROTECT_HEAD_COUNT]
        # 边界对齐(head侧): head末尾若为assistant(tool_calls)且配对tool恰被截断,
        # 将该tool消息拉入head(与tail侧向前扩展对称),保证:
        # 1. head配对完整,sanitize兜底不会修补/修改head内消息(head须原样保留)
        # 2. 边界处的工具调用上下文不因压缩丢失
        if (
                head
                and self.get_message_role(head[-1]) == "assistant"
                and head[-1].get("tool_calls")
                and _PROTECT_HEAD_COUNT < len(self.messages)
                and self.get_message_role(self.messages[_PROTECT_HEAD_COUNT]) == "tool"
        ):
            head = self.messages[:_PROTECT_HEAD_COUNT + 1]
        # 边界对齐: 向前扩展tail_start直到tail[0]不是tool消息
        # 避免孤立的tool消息触发OpenAI API 400错误
        tail_start = max(len(head), len(self.messages) - _PROTECT_TAIL_COUNT)
        while tail_start > _PROTECT_HEAD_COUNT and self.get_message_role(self.messages[tail_start]) == "tool":
            tail_start -= 1
        tail = self.messages[tail_start:]

        # 构造压缩摘要: 会话进展 + 关键事实 + 用户原始需求
        summary_parts = ["[上下文紧急压缩]"]

        # 提取用户原始需求(从所有消息中找第一条有效user消息)
        for msg in self.messages:
            if self.get_message_role(msg) == "user":
                content = self._extract_text_from_content(msg.get("content", ""))
                if content and len(content) > 10:
                    summary_parts.append(f"用户需求: {content[:500]}")
                    break

        if self.session_summary:
            summary_parts.append(f"会话进展摘要:\n{self.session_summary[-_SESSION_SUMMARY_INJECT_MAX:]}")
        facts_text = self.get_key_facts_text()
        if facts_text:
            summary_parts.append(facts_text)
        # 交付契约锚点(借鉴Hermes压缩后确定性重注入): 压缩移除了携带输出
        # 契约的上下文,且tail以命令/工具输出为主(多次紧急压缩后summarize
        # 漂移复述命令的生产根因,会话21503702/69f627ac),此处确定性
        # 重注入契约防后续轮次(含最终汇总)漂移。
        summary_parts.append(
            "[交付契约] 最终汇总阶段仅输出{\"message\":面向用户的结论,"
            "\"attachments\":文件路径列表}JSON,严禁复述shell命令/代码/工具输出原文。"
        )
        summary_msg = {
            "role": "system",
            "content": "\n".join(summary_parts),
        }

        self.messages = head + [summary_msg] + tail
        # 兜底防线: 清理任何残余的配对破坏(防御性编程,应对未来未知破坏)
        self.sanitize_tool_message_pairing()
        self.metrics.last_summary_index = len(self.messages)
        self.metrics.emergency_count += 1
        self.metrics.last_compression_level = CompressionLevel.EMERGENCY
        self._dirty = True
        logger.debug(f"Emergency compression completed, message count: {len(self.messages)}")

    def auto_compact(self) -> CompressionLevel:
        """自动选择压缩级别并执行压缩(两层)"""
        level = self.get_compression_level()
        if level == CompressionLevel.NONE:
            if self.should_compress(threshold=0.5):
                self.compact()
                return CompressionLevel.NORMAL
            return CompressionLevel.NONE
        elif level == CompressionLevel.NORMAL:
            self.compact()
            return CompressionLevel.NORMAL
        else:
            self.emergency_compact()
            return CompressionLevel.EMERGENCY

    def get_compression_level(self) -> CompressionLevel:
        """根据当前消息数量判断应使用的压缩级别(两层)"""
        count = len(self.messages)
        if count < _MAX_MESSAGES_SOFT:
            return CompressionLevel.NONE
        elif count < _MAX_MESSAGES_HARD:
            return CompressionLevel.NORMAL
        else:
            return CompressionLevel.EMERGENCY
