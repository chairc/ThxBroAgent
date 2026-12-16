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

"""7.0巨类拆分(AgentTaskRunner → 协作组件): 工具事件展示器。

承接Runner原_handle_tool_event职责(方法体逐字迁移,行为零变化):
按工具类型补全前端可消费的ToolContent——浏览器截图节流与降级摘要、
shell控制台增量/全量、file内容预览与后台同步、search结果瘦身、
mcp/a2a结果与多模态图片、skill使用回流、deep_research摘要。

宿主回指: 经runner属性/方法访问(self._r._xxx),保持既有测试
(runner._should_take_screenshot=Mock、runner._skill_tool=Mock)的注入语义。
"""
import asyncio
import logging
from typing import TYPE_CHECKING

from app.domain.ports.sandbox.contract import INTERMEDIATE_PATH_PREFIXES
from app.domain.sessions.models.event import (
    A2AToolContent,
    BrowserToolContent,
    DeepResearchToolContent,
    FileToolContent,
    MCPToolContent,
    SearchToolContent,
    ShellToolContent,
    SkillToolContent,
    ToolEvent,
    ToolEventStatus,
)
from app.domain.agents.models.research import ResearchSummary
from app.domain.agents.models.search import SearchResults
from app.domain.agents.models.tool_result import ToolResult
from app.domain.files.media.media_coordinator import extract_browser_op_summary

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)


class ToolEventPresenter:
    """工具事件展示协调器(宿主Runner回指模式)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    async def present(self, event: ToolEvent) -> None:
        """额外处理工具消息，使其前端交互更友好

        Args:
            event: 事件对象
        """
        try:
            # 0.CALLING 状态: 浏览器工具设置"执行中"标记,避免前端显示"等待页面截图"
            #    截图在 CALLED 时补充(操作完成页面稳定),CALLING 期间不截图避免与正在执行的操作竞争锁
            if (event.status == ToolEventStatus.CALLING
                    and event.tool_name == "browser"
                    and event.tool_content is None):
                event.tool_content = BrowserToolContent(
                    screenshot=None, message="正在执行浏览器操作...",
                )
            # 1.如果事件状态为已调用则执行以下代码
            if event.status != ToolEventStatus.CALLED:
                return
            # 2.工具为浏览器则补全工具浏览器工具内容(截图节流)
            if event.tool_name == "browser":
                await self._present_browser(event)
            elif event.tool_name == "search":
                self._present_search(event)
            elif event.tool_name == "shell":
                await self._present_shell(event)
            elif event.tool_name == "file":
                await self._present_file(event)
            elif event.tool_name in ["mcp", "a2a"]:
                await self._present_mcp_or_a2a(event)
            elif event.tool_name == "skill":
                self._present_skill(event)
            elif event.tool_name == "deep_research":
                self._present_deep_research(event)
        except Exception as e:
            logger.exception(f"AgentTaskRunner failed to generate tool content: {str(e)}")

    async def _present_browser(self, event: ToolEvent) -> None:
        """浏览器: 分级节流截图,失败降级为操作摘要"""
        if self._r._should_take_screenshot(event.function_name):
            # 截图捕获独立容错: click/console_exec等操作可能触发页面过渡态,
            # 截图失败时降级展示操作摘要,避免前端"浏览器操作已完成"无画面
            # 会话a890692f: 最后一次browser_view截图失败显示"浏览器操作已完成"无画面,
            # 添加1次重试覆盖页面过渡态导致的瞬时失败
            screenshot_url = None
            for attempt in range(2):
                try:
                    screenshot_url = await self._r._get_browser_screenshot()
                    break
                except Exception as screenshot_err:
                    if attempt == 0:
                        logger.debug(f"Browser screenshot first attempt failed, retrying: {screenshot_err}")
                        await asyncio.sleep(0.5)
                    else:
                        logger.warning(f"Browser screenshot retry still failed, degraded to operation summary: {screenshot_err}")
            if screenshot_url:
                event.tool_content = BrowserToolContent(screenshot=screenshot_url)
            else:
                event.tool_content = BrowserToolContent(
                    screenshot=None,
                    message=extract_browser_op_summary(event),
                )
        else:
            # 不截图操作(console_view/wait等): 传递操作结果摘要,
            # 避免前端 screenshot=null 时显示"等待页面截图"误导用户
            event.tool_content = BrowserToolContent(
                screenshot=None,
                message=extract_browser_op_summary(event),
            )

    @staticmethod
    def _present_search(event: ToolEvent) -> None:
        """搜索: 剥离content字段避免前端SSE载荷膨胀"""
        search_results: ToolResult[SearchResults] = event.function_result
        if search_results and getattr(search_results, "data", None):
            display_results = [
                item.model_copy(update={"content": None})
                for item in search_results.data.results
            ]
            event.tool_content = SearchToolContent(results=display_results)
        else:
            event.tool_content = SearchToolContent(results=[])

    async def _present_shell(self, event: ToolEvent) -> None:
        """shell: 回读控制台输出,流式模式全量,非流式增量(兼容旧前端)"""
        # 批次42修复: 优先从 function_args 读取 session_id;
        # LLM 省略 session_id 时(批次41可选化)从 function_result.data 回读,
        # 避免走兜底分支设置字符串 console 导致前端永远显示"等待命令输出..."
        shell_session_id = event.function_args.get("session_id")
        if not shell_session_id and event.function_result is not None:
            result_data = getattr(event.function_result, "data", None)
            if isinstance(result_data, dict):
                shell_session_id = result_data.get("session_id")
        if not shell_session_id:
            # 兜底: 回读失败时展示命令执行结果(message),避免前端空白
            fallback_msg = ""
            if event.function_result is not None:
                fallback_msg = getattr(event.function_result, "message", "") or ""
            event.tool_content = ShellToolContent(console=fallback_msg)
            return

        shell_result = await self._r._sandbox.read_shell_output(
            shell_session_id,
            console=True,
        )
        all_records = (shell_result.data or {}).get("console_records", [])
        sent_counter = self._r._shell_console_sent_count
        if self._r._agent_config.stream_shell_output:
            # 改进B 流式模式: CALLED 携带完整 console,前端 replace 累积结果
            # 中间轮询事件(is_streaming)未持久化,replay 只见 CALLED,故 CALLED 必须含全量
            event.tool_content = ShellToolContent(console=all_records)
        else:
            # 非流式模式(向后兼容): 仅推送本轮新增记录
            sent_count = sent_counter.get(shell_session_id, 0)
            # 方案B配套: 会话重建(console清零)后旧计数越界,重置重发全量
            if len(all_records) < sent_count:
                sent_count = 0
            event.tool_content = ShellToolContent(console=all_records[sent_count:])
        sent_counter[shell_session_id] = len(all_records)

    async def _present_file(self, event: ToolEvent) -> None:
        """file: 内容预览 + OSS同步后台化(不阻塞事件热路径)"""
        if "filepath" not in event.function_args:
            event.tool_content = FileToolContent(content="(No Content)")
            return
        filepath = event.function_args["filepath"]
        file_content = await self._r._read_file_content_with_protection(filepath)
        event.tool_content = FileToolContent(content=file_content)
        # P0修复: OSS同步后台化,不再阻塞事件热路径。
        # 根因(生产a419e1c9实锤): 此处曾同步执行"下载沙箱+上传OSS+
        # 内外层重试",对象存储上传抖动(~78s超时,重试链最长数十分钟)
        # 期间事件管道完全冻结——flow生产者照常跑(LLM/工具继续执行),
        # 但事件积压在无界队列不落库不推SSE,300s无事件看门狗误杀任务
        # 并下发"任务执行被异常中断,请重试"。后台化后网关抖动仅延迟文件
        # 同步,任务事件流不受影响;保留每次file工具事件同步最新
        # 内容的原有语义(不引入登记幂等通道的改写不重传缺口)。
        # AO(47301163实证): 中间产物路径不入交付同步——与扫描通道
        # 同口径(单一定义点INTERMEDIATE_PATH_PREFIXES), 防workspace
        # 临时脚本经事件桥污染交付列表; tool_content预览不受影响
        if not any(str(filepath).startswith(p) for p in INTERMEDIATE_PATH_PREFIXES):
            self._r._spawn_file_sync_background(filepath)

    async def _present_mcp_or_a2a(self, event: ToolEvent) -> None:
        """mcp/a2a: 结果归一 + MCP多模态图片剥离上传OSS"""
        logger.info(f"Processing MCP/A2A tool event, function_result: {event.function_result}")
        result = event.function_result
        if not result:
            logger.warning("MCP/A2A tool call result not found")
            event.tool_content = (
                MCPToolContent(result="(MCP工具无可用结果)")
                if event.tool_name == "mcp"
                else A2AToolContent(a2a_result="(A2A智能体无可用结果)")
            )
            return

        if hasattr(result, "data") and result.data:
            logger.info(f"MCP/A2A tool call result: {result.data}")
            if event.tool_name == "mcp":
                # MCP工具: 检测并剥离images base64,上传OSS后填充images URL列表
                result_data, image_urls = await self._r._extract_mcp_images(result.data)
                event.tool_content = MCPToolContent(
                    result=result_data, images=image_urls or None,
                )
            else:
                event.tool_content = A2AToolContent(a2a_result=result.data)
        elif hasattr(result, "success") and result.success:
            # mcp/a2a工具调用正常，但无结果产生
            logger.info(f"MCP/A2A tool call returned successfully but with no result: {result}")
            result_data = (
                result.model_dump() if hasattr(result, "model_dump") else str(result)
            )
            event.tool_content = (
                MCPToolContent(result=result_data)
                if event.tool_name == "mcp"
                else A2AToolContent(a2a_result=result_data)
            )
        else:
            # 其他情况将结果转换成字符串进行传递
            logger.info(f"MCP/A2A tool call result: {result}")
            event.tool_content = (
                MCPToolContent(result=str(result))
                if event.tool_name == "mcp"
                else A2AToolContent(a2a_result=str(result))
            )

    def _present_skill(self, event: ToolEvent) -> None:
        """skill: 使用记录回流(内存统计 + 落库fire-and-forget)"""
        result = event.function_result
        if not (result and hasattr(result, "data")):
            event.tool_content = SkillToolContent(result="(技能工具无可用结果)")
            return
        skill_name = event.function_args.get("skill_name", "unknown")
        self._r._skill_tool.record_skill_usage(
            self._r._session_id,
            skill_name,
            task_context=event.function_args.get("query", ""),
            success=result.success,
        )
        # C4效果回流: 使用记录落库(管理端统计), fire-and-forget全降级
        self._r._schedule_skill_usage_persist(
            skill_name=skill_name,
            matched_query=str(event.function_args.get("query", ""))[:200],
            tool_success=bool(result.success),
        )
        event.tool_content = SkillToolContent(result=result.data)

    @staticmethod
    def _present_deep_research(event: ToolEvent) -> None:
        """deep_research: 研究摘要透传前端"""
        if event.function_result and getattr(event.function_result, "data", None):
            event.tool_content = DeepResearchToolContent(summary=event.function_result.data)
        else:
            event.tool_content = DeepResearchToolContent(
                summary=ResearchSummary(query=event.function_args.get("query", ""))
            )