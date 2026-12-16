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

"""溢出结果召回工具包(E4 Inline & Spill): 按句柄读回归档的超长工具结果

设计思路:
1.超长工具结果经ToolResultArchiver落盘+ContextStore登记句柄后,工具消息中
  只保留"句柄+规则摘要",LLM需要完整内容时调用本工具按句柄读回(链式召回);
2.读回走沙箱read_file既有分页通道(零新协议),默认首段+行窗口,大文件分段读;
3.句柄未命中时返回可用句柄清单(自描述引导,LLM可自行纠正而非失败重试);
4.沙箱文件过期(TTL)/读取失败时明确提示重新执行原工具,绝不影响主链路。
"""
import logging
from typing import Optional

from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.sessions.context.store import ContextStore
from app.domain.agents.tools.base import BaseTool, tool

logger = logging.getLogger(__name__)

# 单次读回默认行窗口(对齐沙箱read_file的max_length量级,
# 大文件引导LLM按start_line/end_line分段读,避免一次灌满上下文)
_DEFAULT_READ_LINES = 200


class ResultRecallTool(BaseTool):
    """溢出结果召回工具包: 按句柄读回上下文中被分层归档的工具结果全文"""

    name: str = "result_recall"

    def __init__(
            self,
            sandbox: Sandbox,
            context_store: ContextStore,
            session_id: str = "",
    ) -> None:
        """构造函数,完成召回工具初始化

        Args:
            sandbox: 沙箱实例(归档文件读取通道)
            context_store: 会话级句柄登记处(必填,无登记时工具返回引导)
            session_id: 会话id(日志观测用)
        """
        super().__init__()
        self._sandbox = sandbox
        self._context_store = context_store
        self._session_id = session_id

    @tool(
        name="recall_tool_result",
        description=(
            "读回此前被归档的超长工具结果全文(上下文分层管理: 大块结果仅保留句柄+摘要,"
            "需要完整内容时用本工具按句柄读回)。"
            "适用场景: 工具消息中出现'[完整结果已归档...handle=spill-xxxx]'引用,"
            "且当前步骤依赖其中的完整数据(逐条核对/精确摘录/继续解析)时。"
            "句柄未知时可先不带参数调用获取可用句柄清单;"
            "需要追溯同一步骤/事件前后的归档结果时传 include_chain=true 沿Thread链查看。"
        ),
        parameters={
            "handle": {
                "type": "string",
                "description": "(可选)归档句柄,形如 spill-0003-shell_execute;缺省时返回全部可用句柄清单",
            },
            "start_line": {
                "type": "integer",
                "description": "(可选)起始行号(1起),默认1;大文件分段读取用",
            },
            "end_line": {
                "type": "integer",
                "description": "(可选)结束行号(含),默认起始行+200行",
            },
            "include_chain": {
                "type": "boolean",
                "description": "(可选)是否沿Thread链返回同会话相邻归档的句柄/摘要元数据,默认false",
            },
        },
        required=[],
    )
    async def recall_tool_result(
            self,
            handle: Optional[str] = None,
            start_line: Optional[int] = None,
            end_line: Optional[int] = None,
            include_chain: Optional[bool] = None,
    ) -> ToolResult:
        """按句柄读回归档原文(沙箱read_file分页通道)

        Args:
            handle: 归档句柄(缺省时返回句柄清单自描述引导)
            start_line: 起始行(1起,默认1)
            end_line: 结束行(含,默认start+199)
            include_chain: 沿Thread链附带相邻归档元数据(句柄失效时用于定位前后结果)

        Returns:
            归档原文片段(含摘要头);未命中/过期/读失败均返回结构化结果不抛异常
        """
        records = await self._context_store.list_records_shared()

        # 1.句柄缺省: 返回可用句柄清单(自描述引导,LLM可自纠正)
        if not handle:
            if not records:
                return ToolResult(success=True, data={"archives": [], "note": "当前会话暂无归档结果"})
            listing = [
                {
                    "handle": r.handle, "tool": r.tool_name, "chars": r.chars,
                    "seq": r.seq, "step_id": r.source_step_id,
                    "event_id": r.source_event_id, "summary": r.summary,
                }
                for r in records
            ]
            return ToolResult(success=True, data={"archives": listing})

        record = await self._context_store.get_record(handle)
        if record is None:
            available = ", ".join(r.handle for r in records) or pick_localized(
                "无", "(none)", active_language(),
            )
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"句柄[{handle}]不存在或已过期(登记超上限/超TTL)。可用句柄: {available};"
                    "若工具消息中带有归档路径,可直接用read_file按路径读取原文",
                    f"Handle [{handle}] does not exist or has expired (registry limit/TTL exceeded). "
                    f"Available handles: {available}; if the tool message contains an archive path, "
                    f"read the original with read_file.",
                    active_language(),
                ),
            )

        # 2.按句柄读回归档原文
        # 本工具对外是1起(含)窗口,沙箱read_file是0起(不含)语义,必须换算,
        # 否则第1行永远读不到(单行归档文件会整段为空)。
        start = max(1, int(start_line or 1))
        end = int(end_line) if end_line is not None else start + _DEFAULT_READ_LINES - 1
        try:
            read_result = await self._sandbox.read_file(
                filepath=record.archive_path,
                start_line=start - 1,
                end_line=end,
            )
        except Exception as e:
            logger.warning(
                f"Archive recall raised an error: session={self._session_id}, handle={handle}, err={e}"
            )
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"归档文件读取失败({e});沙箱可能已过期,建议重新执行原工具[{record.tool_name}]获取数据",
                    f"Failed to read the archived file ({e}); the sandbox may have expired. "
                    f"Re-run the original tool [{record.tool_name}] to get the data again.",
                    active_language(),
                ),
            )
        if not read_result.success:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"归档文件不可读({read_result.message});沙箱可能已过期,建议重新执行原工具[{record.tool_name}]",
                    f"The archived file is unreadable ({read_result.message}); the sandbox may have "
                    f"expired. Re-run the original tool [{record.tool_name}].",
                    active_language(),
                ),
            )

        # 沙箱read_file返回{"filepath","content"}结构,需取content字段而非整个dict
        raw_data = read_result.data
        if isinstance(raw_data, str):
            content = raw_data
        elif isinstance(raw_data, dict):
            content = raw_data.get("content") or ""
        else:
            content = "" if raw_data is None else str(raw_data)
        # U7收口: read_file success 但窗口内容为空(常见于start_line超出文件末尾)
        # 不能返回 success=True 的空结果——对召回工具而言“成功却读不到内容”会让
        # LLM误判数据为空并继续推理；改为结构化失败并给出可纠正的引导。
        if not content.strip():
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"句柄[{handle}]在行区间 {start}-{end} 无内容(可能超出文件末尾);"
                    "请调整 start_line/end_line,或省略行参数从首段读回",
                    f"Handle [{handle}] has no content in line range {start}-{end} (possibly past "
                    f"the end of file); adjust start_line/end_line, or omit them to read from the "
                    f"beginning.",
                    active_language(),
                ),
            )
        data = {
            "handle": handle,
            "tool": record.tool_name,
            "summary": record.summary,
            "thread_id": record.thread_id,
            "step_id": record.source_step_id,
            "event_id": record.source_event_id,
            "parent_handle": record.parent_handle,
            "lines": f"{start}-{end}",
            "content": content,
            "note": "如需后续内容,继续传start_line/end_line分段读取",
        }
        if include_chain:
            chain, broken = await self._context_store.get_chain(handle)
            data["chain"] = [
                {
                    "handle": item.handle, "tool": item.tool_name,
                    "chars": item.chars, "step_id": item.source_step_id,
                    "event_id": item.source_event_id,
                }
                for item in chain
            ]
            data["chain_broken"] = broken
            if broken:
                data["chain_note"] = "Thread链不完整(更早记录已过期或存储不可用),已返回可回溯片段"
        return ToolResult(success=True, data=data)
