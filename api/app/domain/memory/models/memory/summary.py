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

"""记忆摘要与关键事实：摘要构建、关键事实提取与注入、任务上下文重置。"""
import json
from app.domain.agents.tools.mcp_runtime.search import extract_search_candidates
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
from app.domain.memory.models.memory.core import (
    KeyFact,
    _BROWSER_VIEW_TOOLS,
    _CURRENT_STEP_PATTERN,
    _FILE_TOOLS,
    _KEY_FACTS_MAX,
    _MCP_SEARCH_TOOLS,
    _MCP_TOOL_PREFIX,
    _SESSION_SUMMARY_INJECT_MAX,
    _SESSION_SUMMARY_MAX,
    _SHELL_TOOLS,
    _STEP_COMPLETED_PATTERN,
)

# 分类配额(不用权重,改为分类配额保证关键类别保留)
_KEY_FACT_CATEGORY_QUOTA = {
    "requirement": 2,     # 用户需求最多保留2条
    "error": 3,           # 错误信息最多保留3条(debugging需要)
    "file": 3,            # 文件路径最多保留3条
    "url": 2,             # URL最多保留2条
    "decision": 2,        # 关键决策最多保留2条
    "cmd": 2,             # 命令最多保留2条
    "page_title": 2,      # 页面标题最多保留2条
    "mcp_tool": 5,        # MCP工具最多保留5条(含已发现工具名,防止emergency_compact后重复搜索)
    "step_completed": 4,  # 已完成步骤最多保留4条(防emergency_compact后丢步重执)
}
_DEFAULT_FACT_QUOTA = 1


class MemorySummaryMixin:
    """记忆摘要与关键事实：摘要构建、关键事实提取与注入、任务上下文重置。"""

    def _build_compression_summary(self) -> str:
        """从新增消息中提取进展摘要（在压缩前调用）

        只遍历 last_summary_index 之后的新消息，避免重复摘要已压缩的旧消息。
        覆盖所有工具类型与assistant决策性文本，每个操作摘要控制在
        _COMPRESSION_SUMMARY_PER_OP 字符内，整体用 ' | ' 连接。
        assistant文本先strip并压缩空白，避免换行/空格污染摘要。
        """
        start = self.metrics.last_summary_index
        if start >= len(self.messages):
            return ""
        parts: List[str] = []
        for msg in self.messages[start:]:
            role = self.get_message_role(msg)
            if role == "tool":
                fn = msg.get("function_name", "")
                content = msg.get("content", "")
                snippet = self._summarize_tool_operation(fn, content)
                if snippet:
                    parts.append(snippet)
            elif role == "assistant":
                text = self._extract_text_from_content(msg.get("content", ""))
                if text and len(text.strip()) > 20:
                    clean = " ".join(text.split())[:80]
                    if clean:
                        parts.append(f"AI: {clean}")
            elif role == "user":
                # 步骤转移记录: 执行步骤用户消息含"当前步骤：{desc}",记录到摘要
                # 防止emergency_compact后session_summary丢失步骤叙事(会话6d4f313b根因)
                text = self._extract_text_from_content(msg.get("content", ""))
                if text and text.strip().startswith("你正在执行任务"):
                    m = _CURRENT_STEP_PATTERN.search(text)
                    if m:
                        step_desc = " ".join(m.group(1).split())[:60]
                        parts.append(f"→步骤: {step_desc}")
        return " | ".join(parts) if parts else ""

    def _append_to_session_summary(self, snippet: str) -> None:
        """将压缩前提取的摘要片段追加到会话进展摘要（累积式，永不压缩）

        超长时保留尾部（最新进展更重要），并同步更新 metrics.session_summary_chars。
        若新片段与上一轮摘要完全相同则跳过，避免重复堆积。
        """
        if not snippet:
            return
        if self.session_summary:
            last_round = self.session_summary.rsplit(" -> ", 1)[-1]
            if snippet == last_round:
                return
            self.session_summary += f" -> {snippet}"
        else:
            self.session_summary = snippet
        if len(self.session_summary) > _SESSION_SUMMARY_MAX:
            self.session_summary = self.session_summary[-_SESSION_SUMMARY_MAX:]
        self.metrics.session_summary_chars = len(self.session_summary)

    def extract_key_facts(self) -> List[KeyFact]:
        """提取关键事实 - 按分类配额保留，时间倒序

        简化策略(按分类配额替代权重评分):
        - 每个分类保留最新N条(按timestamp倒序)
        - 总数不超过_KEY_FACTS_MAX
        - 不用代码层权重决定信息重要性(交给LLM通过提示词判断)

        从历史消息中提取：
        - 用户原始需求（requirement）
        - 已访问URL + 页面标题（url/page_title）
        - 已创建/读取文件（file）
        - 已执行关键命令（cmd）
        - 关键决策（decision）
        - 失败的工具调用（error）
        - MCP工具调用记录（mcp_tool）

        去重策略: 基于content_hash去重,相同归一化内容不重复添加
        """
        now_ts = datetime.now().isoformat()
        # 按分类收集，每分类按时间倒序保留最新N条
        by_category: Dict[str, List[KeyFact]] = {}
        existing_hashes: set = set()

        # 保留已有key_facts(更新timestamp)
        for f in self.key_facts:
            by_category.setdefault(f.category, []).append(f)
            existing_hashes.add(f.content_hash)

        def _add_by_category(category: str, content: str) -> None:
            """添加事实到分类集合(基于content_hash去重)"""
            self._add_key_fact(
                by_category, existing_hashes, now_ts, category, content,
            )

        for msg in self.messages:
            role = self.get_message_role(msg)

            if role == "user":
                content = self._extract_text_from_content(msg.get("content", ""))
                self._collect_user_key_facts(content, _add_by_category)

            elif role == "tool":
                fn = msg.get("function_name", "")
                # 统一提取文本（兼容str和list两种content格式）
                text = self._extract_text_from_content(msg.get("content", ""))
                self._collect_tool_key_facts(fn, text, _add_by_category)

            elif role == "assistant":
                text = self._extract_text_from_content(msg.get("content", ""))
                self._collect_assistant_key_facts(text, _add_by_category)

        # 合并各分类，每分类按timestamp倒序取前N条，总数不超过上限
        self.key_facts = self._select_key_facts(by_category)
        return self.key_facts

    @staticmethod
    def _add_key_fact(
            by_category: Dict[str, List[KeyFact]],
            existing_hashes: set,
            now_ts: str,
            category: str,
            content: str,
    ) -> None:
        """添加事实到分类集合(基于content_hash去重)

        Args:
            by_category: 分类 → 事实列表映射(原地修改)
            existing_hashes: 已存在事实的 content_hash 集合(原地更新)
            now_ts: 本轮提取统一时间戳
            category: 事实分类
            content: 事实内容
        """
        new_fact = KeyFact(category=category, content=content, timestamp=now_ts)
        if new_fact.content_hash in existing_hashes:
            # 已存在: 更新timestamp保持时效性
            for f in by_category.get(category, []):
                if f.content_hash == new_fact.content_hash:
                    f.timestamp = now_ts
                    break
            return
        by_category.setdefault(category, []).append(new_fact)
        existing_hashes.add(new_fact.content_hash)

    def _collect_user_key_facts(
            self,
            content: str,
            add: Callable[[str, str], None],
    ) -> None:
        """从 user 消息提取需求或已完成步骤事实

        Args:
            content: 用户消息文本
            add: 事实写入回调(分类, 内容)
        """
        if not content or len(content) <= 10:
            return
        stripped = content.strip()
        if stripped.startswith("你正在执行任务"):
            # 执行步骤用户消息: 解析注入的"前序步骤完成情况",提取已完成步骤
            # 根因: emergency_compact后这些用户消息被压缩,步骤完成状态丢失,
            # LLM重新执行已完成的describe/导出/验证步骤(会话6d4f313b根因)。
            # build_prior_steps_context 注入格式: "- 步骤{id}(已完成)：{result_brief}"
            for m in _STEP_COMPLETED_PATTERN.finditer(content):
                step_id = m.group(1)
                step_brief = m.group(2).strip()[:80]
                add("step_completed", f"步骤{step_id}已完成: {step_brief}")
            return
        if (stripped.startswith("任务已完成，你需要将最终结果")
                or stripped.startswith("【系统")):
            return
        # Planner的create_plan合成提示词不是用户话语: 整段含工具清单,
        # 当作requirement会污染系统提示并锚定上一轮任务(会话70e72b46根因)
        if stripped.startswith("你现在正在根据用户的消息创建一个计划"):
            return
        add("requirement", content[:200])

    def _collect_tool_key_facts(
            self,
            fn: str,
            text: str,
            add: Callable[[str, str], None],
    ) -> None:
        """从 tool 消息提取 URL/文件/命令/MCP 工具/错误事实

        Args:
            fn: 工具函数名
            text: 工具结果文本
            add: 事实写入回调(分类, 内容)
        """
        if fn in _BROWSER_VIEW_TOOLS:
            if text:
                data = self._unpack_content_data(text)
                if data:
                    page_state = data.get("page_state", {})
                    url = page_state.get("url", "")
                    title = page_state.get("title", "")
                    if url:
                        add("url", url)
                    if title:
                        add("page_title", title)

        elif fn in _FILE_TOOLS:
            if text:
                data = self._unpack_content_data(text)
                if data:
                    filepath = data.get("filepath", data.get("path", ""))
                    if filepath:
                        add("file", filepath)

        elif fn in _SHELL_TOOLS:
            if text:
                data = self._unpack_content_data(text)
                if data:
                    cmd = ""
                    console = data.get("console", [])
                    if isinstance(console, list) and console:
                        last_entry = console[-1]
                        if isinstance(last_entry, dict):
                            cmd = last_entry.get("command", "")
                    if not cmd:
                        cmd = data.get("command", "")
                    if cmd and len(cmd) < 100:
                        add("cmd", cmd)

        # MCP工具调用记录（动态注册，按 mcp_ 前缀识别）
        if fn.startswith(_MCP_TOOL_PREFIX):
            add("mcp_tool", fn)

        # MCP工具搜索历史保留: 解析mcp_tool_search返回的候选工具名列表
        # 防止emergency_compact后LLM忘记已发现的MCP工具,导致重复搜索+描述
        # 根因会话: 9697d98e (5次search/6次describe,其中2次为重复搜索)
        if fn in _MCP_SEARCH_TOOLS and text:
            for name in extract_search_candidates(text):
                add("mcp_tool", name)

        # 失败的工具调用提取为 error（适用于所有工具类型）
        if text:
            try:
                raw = json.loads(text)
                if isinstance(raw, dict) and raw.get("success") is False:
                    err_msg = raw.get("message", raw.get("error", ""))
                    if err_msg and isinstance(err_msg, str):
                        add("error", err_msg[:120])
            except (json.JSONDecodeError, TypeError):
                pass

    @staticmethod
    def _collect_assistant_key_facts(
            text: str,
            add: Callable[[str, str], None],
    ) -> None:
        """从 assistant 消息提取关键决策事实

        Args:
            text: 助手回复文本
            add: 事实写入回调(分类, 内容)
        """
        if text and any(kw in text for kw in ["决定", "方案", "策略", "选择使用", "选择采用"]):
            add("decision", text[:100])

    @staticmethod
    def _select_key_facts(by_category: Dict[str, List[KeyFact]]) -> List[KeyFact]:
        """按分类配额与总上限筛选关键事实

        Args:
            by_category: 分类 → 事实列表映射

        Returns:
            筛选后的关键事实列表(总数不超过 _KEY_FACTS_MAX)
        """
        all_facts: List[KeyFact] = []
        for cat, items in by_category.items():
            quota = _KEY_FACT_CATEGORY_QUOTA.get(cat, _DEFAULT_FACT_QUOTA)
            # 按 timestamp 倒序(最新的在前), None 排最后
            items.sort(key=lambda f: f.timestamp or "", reverse=True)
            all_facts.extend(items[:quota])
        return all_facts[:_KEY_FACTS_MAX]

    def get_key_facts_text(self) -> str:
        """生成关键事实文本，用于注入系统提示（含时间戳）"""
        if not self.key_facts:
            return ""
        lines = []
        for fact in self.key_facts:
            ts = f" ({fact.timestamp[:19]})" if fact.timestamp else ""
            lines.append(f"  [{fact.category}]{ts} {fact.content}")
        return "之前操作的关键记录:\n" + "\n".join(lines)

    def get_summary_for_injection(self, current_request: Optional[str] = None) -> str:
        """生成可注入系统提示的摘要（Hermes Agent策展式记忆核心方法）

        注入优先级: session_summary（累积叙事，防失忆）> key_facts（结构化事实）> 用户原始需求

        Args:
            current_request: 本轮用户消息(由Flow显式传入)。传入时"用户原始需求"
                使用本轮消息; 未传入时回退到最近一条用户消息。
                不再使用首条用户消息——续接会话中首条消息属于上一轮任务,
                会把Planner/ReAct锚定到旧任务导致重答旧问题(会话aad21c64根因)。
        """
        parts = []
        if self.session_summary:
            summary = self.session_summary
            if len(summary) > _SESSION_SUMMARY_INJECT_MAX:
                summary = summary[-_SESSION_SUMMARY_INJECT_MAX:]
            parts.append(f"[会话进展摘要]\n{summary}")

        facts_text = self.get_key_facts_text()
        if facts_text:
            parts.append(facts_text)

        request = (current_request or "").strip()
        if not request:
            user_msgs = [m for m in self.messages if self.get_message_role(m) == "user"]
            if user_msgs:
                request = self._extract_text_from_content(user_msgs[-1].get("content", "")).strip()
        if request and len(request) > 10:
            parts.append(f"用户原始需求: {request[:300]}")

        return "\n".join(parts) if parts else ""

    def reset_task_context(self, keep_recent_dialogs: int = 6, max_msg_chars: int = 1000) -> None:
        """话题切换(新任务)时重置任务上下文

        仅保留系统消息与最近N条真实user/assistant对话(纯文本,截断),
        丢弃上一轮任务的工具调用轨迹/会话进展摘要/关键事实,
        防止新任务被旧任务上下文锚定(会话aad21c64根因: 第二轮提问误重答第一轮问题)。

        Args:
            keep_recent_dialogs: 保留的最近对话消息条数(user+assistant合计),
                0表示不保留对话(适用于Planner这类纯规划器)
            max_msg_chars: 单条保留消息的文本截断长度
        """
        if not self.messages:
            return
        system_msgs = [m for m in self.messages[:1] if self.get_message_role(m) == "system"]
        dialog: List[Dict[str, Any]] = []
        for msg in self.messages:
            role = self.get_message_role(msg)
            if role == "user":
                text = self._extract_text_from_content(msg.get("content", "")).strip()
                # 跳过系统生成的步骤执行指令,只保留真实用户话语
                if not text or text.startswith("你正在执行任务"):
                    continue
                dialog.append({"role": "user", "content": text[:max_msg_chars]})
            elif role == "assistant" and not msg.get("tool_calls"):
                text = self._extract_text_from_content(msg.get("content", "")).strip()
                if text:
                    dialog.append({"role": "assistant", "content": text[:max_msg_chars]})
        kept = dialog[-keep_recent_dialogs:] if keep_recent_dialogs > 0 else []
        self.messages = system_msgs + kept
        self.session_summary = ""
        self.key_facts = []
        self.metrics.message_count = len(self.messages)
        self.metrics.session_summary_chars = 0
        self.metrics.last_summary_index = 0
        self._dirty = True
