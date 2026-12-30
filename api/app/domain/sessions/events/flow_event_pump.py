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

"""7.0巨类拆分(AgentTaskRunner → 协作组件): Flow事件泵。

承接Runner原_run_flow/_poll_shell_console职责(方法体逐字迁移,行为零变化):
- 生产者(flow.invoke)→ asyncio.Queue → 主循环消费的合并模式
- shell CALLING 启动后台轮询、CALLED 取消(改进B流式输出)
- 步骤完成附件兜底提取/交付登记、渐进扫描、消息附件同步、
  沙箱扫描内部事件吞掉不yield
- 跨副本停止感知与flow异常经队列原样传播

宿主回指: 轮询任务经runner._poll_shell_console启动、工具事件经
runner._handle_tool_event处理,保持既有测试的patch注入语义。
"""
import asyncio
import logging
from typing import TYPE_CHECKING, AsyncGenerator, Dict

from app.domain.sessions.models.event import (
    BaseEvent,
    ErrorEvent,
    MessageEvent,
    SandboxScanEvent,
    ShellToolContent,
    StepEvent,
    StepEventStatus,
    ToolEvent,
    ToolEventStatus,
)
from app.domain.files.delivery.delivery_coordinator import extract_deliverable_paths
from app.domain.agents.language import active_language, pick_localized

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)

# shell输出轮询间隔(秒): 与拆分前一致(调用方可覆盖,Runner按模块常量传入以保持可调)
SHELL_POLL_INTERVAL_SECONDS = 1.0


class FlowEventPump:
    """Flow事件泵(宿主Runner回指模式)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    async def run(self, message) -> AsyncGenerator[BaseEvent, None]:
        """根据消息对象运行PlannerReActFlow

        改进B: 采用「生产者任务 → asyncio.Queue → 主循环消费」合并模式,
        以便在 shell 工具执行期间并发插入轮询增量事件(ToolEvent.is_streaming=True)。
        工具执行时 flow 生成器挂起在 _invoke_tool,事件循环空闲可并发跑轮询任务,
        轮询事件经同一队列按到达顺序 yield 给外层,确保 SSE 顺序连贯。

        Args:
            message: 消息内容
        """
        # 1.判断传递的消息是否为空
        if not message.message:
            logger.warning("AgentTaskRunner received an empty message")
            yield ErrorEvent(error=pick_localized(
                "空消息错误", "Empty message", active_language(),
            ))
            return

        # 2.队列合并: 生产者消费 flow 事件,主循环从队列消费并并发处理 shell 轮询
        queue: asyncio.Queue = asyncio.Queue()
        # tool_call_id -> 后台轮询任务(CALLING 启动, CALLED 取消)
        active_shell_polls: Dict[str, asyncio.Task] = {}

        async def _consume_flow():
            """生产者: 消费 flow 事件并入队,异常/结束以哨兵标记

            修复: 捕获BaseException(含GeneratorExit),防止GeneratorExit被except Exception
            遗漏后仅finally放入None哨兵,导致run误判flow正常完成、会话状态不更新。
            GeneratorExit无法经队列原样传播(在生成器中raise会关闭生成器),转换为
            RuntimeError由主循环的isinstance(event, Exception)正常捕获并降级处理。
            """
            try:
                async for flow_event in self._r._flow.invoke(message):
                    await queue.put(flow_event)
            except Exception as flow_err:  # noqa: BLE001 - 异常经队列传播由主循环重新抛出
                await queue.put(flow_err)
            except BaseException as flow_err:  # noqa: BLE001 - GeneratorExit等非Exception的BaseException
                if isinstance(flow_err, GeneratorExit):
                    logger.error(
                        f"Session[{self._r._session_id}] Flow interrupted by GeneratorExit"
                        f"(possibly triggered by GC or aclose), converting to RuntimeError for propagation",
                        exc_info=True,
                    )
                    await queue.put(
                        RuntimeError("Flow被GeneratorExit中断,LLM流式响应未正常结束")
                    )
                else:
                    await queue.put(flow_err)
            finally:
                await queue.put(None)  # 结束哨兵

        consumer = asyncio.create_task(_consume_flow())
        try:
            while True:
                event = await queue.get()

                # 跨副本停止感知: 命中停止请求则主动终止(finally清理生产者与轮询任务,
                # CancelledError由调用方收尾: 推送DoneEvent+状态兜底COMPLETED)
                if await self._r._check_stop_requested():
                    logger.info(f"Session[{self._r._session_id}] stop request detected, actively terminating task execution")
                    raise asyncio.CancelledError()

                # 3.哨兵: flow 消费完毕
                if event is None:
                    break
                # 4.flow 异常: 重新抛出(由上层 invoke 的 except 捕获并降级总结)
                if isinstance(event, Exception):
                    raise event

                # 改进B: shell CALLING 时启动后台轮询(配置开启)
                if (isinstance(event, ToolEvent)
                        and event.status == ToolEventStatus.CALLING
                        and event.tool_name == "shell"
                        and self._r._agent_config.stream_shell_output):
                    # 方案B: LLM省略session_id时兜底取Flow的消息级默认会话,
                    # 省略型命令同样获得前端实时流式输出
                    shell_session_id = (
                            event.function_args.get("session_id")
                            or self._r._flow.shell_default_session_id
                    )
                    if shell_session_id:
                        poll_task = asyncio.create_task(
                            self._r._poll_shell_console(
                                event.tool_call_id, shell_session_id, queue,
                            )
                        )
                        active_shell_polls[event.tool_call_id] = poll_task
                    # CALLING 补充空 console,前端立即渲染命令行骨架(避免空白)
                    event.tool_content = ShellToolContent(console=[])

                # 改进B: shell CALLED 时取消对应轮询任务(命令已结束,无需继续轮询)
                if (isinstance(event, ToolEvent)
                        and event.status == ToolEventStatus.CALLED
                        and event.tool_call_id in active_shell_polls):
                    active_shell_polls.pop(event.tool_call_id).cancel()

                # 5.事件额外处理(保留既有语义)
                if isinstance(event, ToolEvent):
                    await self._r._handle_tool_event(event)
                elif isinstance(event, StepEvent):
                    # 步骤完成时自动同步 attachments 到存储（支持 shell_execute 生成的二进制文件）
                    if event.status == StepEventStatus.COMPLETED:
                        await self._sync_step_attachments(event)
                elif isinstance(event, MessageEvent):
                    # 流式delta事件跳过附件同步（无附件且高频，最终答案事件才同步）
                    if not getattr(event, "is_streaming", False):
                        await self._r._sync_message_attachments_to_storage(event)
                elif isinstance(event, SandboxScanEvent):
                    # 批次45 沙箱扫描发现的文件并发同步到OSS+DB(内部事件,不yield给外层)
                    # Flow在SUMMARIZING阶段扫描沙箱发现未同步交付物时回传此事件
                    await self._r._handle_sandbox_scan_event(event)
                    # 内部事件不yield给外层(不持久化/不推送前端)
                    continue

                # 6.将事件直接返回
                yield event
        finally:
            # 7.清理: 取消生产者与所有未完成的轮询任务,防止孤儿任务
            consumer.cancel()
            for poll_task in active_shell_polls.values():
                poll_task.cancel()

    async def _sync_step_attachments(self, event: StepEvent) -> None:
        """步骤完成: 附件兜底提取 → 交付登记 → 渐进扫描"""
        # 批次 38: attachments 兜底提取 — LLM 未声明 attachments 时从 result 自动提取
        # 根因: LLM 不在 JSON 响应 attachments 字段声明文件路径 → step.attachments 为空
        # → _sync_file_to_storage 未触发 → session.files 始终为 0
        # 修复: 从 step.result 中提取文件路径,过滤中间产物后补填到 step.attachments
        attachments_to_sync = extract_deliverable_paths(event.step)
        if attachments_to_sync:
            # 补填到 step.attachments,供后续 summarize 和交付物校验使用
            if not event.step.attachments:
                event.step.attachments = attachments_to_sync
                logger.info(
                    f"Batch 38 fallback extraction: extracted {len(attachments_to_sync)} deliverable paths from step results: "
                    f"{attachments_to_sync}"
                )
            for filepath in attachments_to_sync:
                if not filepath:
                    continue
                # P5: 步骤附件声明即最终交付物语义
                self._r._mark_attachment_path(filepath)
                synced = await self._r._deliver_file(
                    filepath, source="attachment", is_final=True,
                )
                if synced is None:
                    logger.warning(f"Step attachment sync failed: filepath={filepath}")
        # P4渐进上传: 步骤边界增量扫描,新交付物立即登记后台同步
        await self._r._scan_incremental_deliverables()


async def poll_shell_console(
        runner: "AgentTaskRunner",
        tool_call_id: str,
        shell_session_id: str,
        queue: asyncio.Queue,
        interval_seconds: float = SHELL_POLL_INTERVAL_SECONDS,
) -> None:
    """后台轮询 Shell 输出,增量推送 is_streaming=True 的 ToolEvent(改进B)

    工具执行期间周期性读取已产生的 console_records,仅推送新增记录。
    中间事件不持久化(ToolEvent.is_streaming=True, _put_and_add_event 跳过 DB),
    CALLED 到达时由run取消本任务,_handle_tool_event 读取完整 console。
    复用 _shell_console_sent_count 增量跟踪,与 CALLED 读取共享同一计数器。

    Args:
        runner: 运行器
        tool_call_id: 工具调用 ID
        shell_session_id: Shell 会话 ID
        queue: 队列
        interval_seconds: 间隔秒数
    """
    try:
        while True:
            await asyncio.sleep(interval_seconds)
            shell_result = await runner._sandbox.read_shell_output(
                shell_session_id, console=True,
            )
            # 方案B边界修复: 回读失败(典型为会话被沙箱TTL回收返回404)时
            # console已不可再得,终止轮询避免僵尸循环空转沙箱;
            # 流式增强本为尽力而为,终止后仍由CALLED事件兜底展示
            if not shell_result.success:
                logger.info(
                    f"shell console read-back failed, terminating polling (degraded to one-shot return on CALLED): "
                    f"session={shell_session_id}, msg={shell_result.message}"
                )
                return
            all_records = (shell_result.data or {}).get("console_records", [])
            sent_counter = runner._shell_console_sent_count
            sent_count = sent_counter.get(shell_session_id, 0)
            # 方案B配套: 复用会话在沙箱重启后以同id重建(console清零),
            # 旧计数大于新记录数会导致切片恒空,检测越界即重置重发全量
            if len(all_records) < sent_count:
                sent_count = 0
            new_records = all_records[sent_count:]
            sent_counter[shell_session_id] = len(all_records)
            if new_records:
                await queue.put(ToolEvent(
                    tool_call_id=tool_call_id,
                    tool_name="shell",
                    function_name="shell_execute",
                    function_args={"session_id": shell_session_id},
                    tool_content=ShellToolContent(console=new_records),
                    status=ToolEventStatus.CALLING,
                    is_streaming=True,
                ))
    except asyncio.CancelledError:
        # CALLED 到达时正常取消,静默退出
        raise
    except Exception as e:
        # 轮询异常不阻断主流程(降级为只在 CALLED 时一次性返回)
        logger.debug(f"shell output polling error (degraded, ignored): {e}")