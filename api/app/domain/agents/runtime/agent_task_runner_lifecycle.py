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

"""AgentTaskRunner 任务执行生命周期与资源清理。

从 AgentTaskRunner 拆出的 invoke 入口（usage 作用域与累加器刷盘）、
_invoke_inner 事件泵与异常映射（取消/Exception/BaseException）、
后台技能使用落库、沙箱浏览器与后台任务清理及任务结束回调。
"""
import asyncio
import logging
import sys
import time
from typing import Optional

from app.domain.ports.sandbox.contract import SANDBOX_UPLOAD_DIR
from app.domain.ports.task.task import Task
from app.domain.ports.llm.usage import llm_usage_scope
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.agents.language import active_language, pick_localized
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.session import SessionStatus

logger = logging.getLogger(__name__)


def _attachment_prompt_ref(attachment: "File") -> str:
    """构建LLM可见的附件引用: 沙箱路径 + OSS地址(如有)

    多模态等URL类MCP工具无法访问沙箱路径,附件的OSS地址必须随路径一并提供,
    避免LLM因找不到可用URL而将用户附件上传到第三方图床(数据泄露)。
    格式与历史交付物注入(planner_react._inject_deliverables_context)保持一致。
    """
    path = attachment.filepath or f"{SANDBOX_UPLOAD_DIR}/{attachment.filename}"
    oss_key = getattr(attachment, "key", "")
    return f"{path} (OSS: {oss_key})" if oss_key else path


class AgentTaskRunnerLifecycleMixin:
    """AgentTaskRunner 任务执行生命周期职责"""

    async def invoke(self, task: Task) -> None:
        """根据传递的任务处理agent消息队列并运行agent流

        Args:
            task: 任务对象
        """
        # Phase 0可观测性: 任务级usage上报作用域。
        # ContextVar随本asyncio Task传播,内部所有LLM调用(planner/react/summarize/classify)
        # 的供应商侧真实usage(含前缀缓存命中token与TTFT)自动汇入会话指标,LLM协议零改动。
        # getattr防御: 部分单测绕过__init__构造实例(无_metrics),此时上报静默降级。
        # U7: bot_budget 作为额外sink接收同一批供应商side真实用量(tokens/成本)。
        bot_budget = getattr(getattr(self, "_flow", None), "_bot_budget", None)
        accumulator = getattr(self, "_turn_usage_accumulator", None)
        credit_accumulator = getattr(self, "_credit_accumulator", None)
        sinks = []
        if bot_budget is not None:
            sinks.append(bot_budget.record_usage)
        if accumulator is not None:
            sinks.append(accumulator.record)
        if credit_accumulator is not None:
            sinks.append(credit_accumulator.record)

        def _usage_sink(stats) -> None:
            for sink in sinks:
                sink(stats)

        started = time.monotonic()
        success = True
        error_code = None
        try:
            with llm_usage_scope(
                    getattr(self, "_metrics", None),
                    extra_sink=_usage_sink if sinks else None,
            ):
                error_code = await self._invoke_inner(task)
                success = error_code is None
        except BaseException as e:
            success = False
            error_code = type(e).__name__[:64]
            raise
        finally:
            if accumulator is not None:
                await accumulator.flush(
                    success=success,
                    error_code=error_code,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            if credit_accumulator is not None:
                await credit_accumulator.flush(
                    success=success,
                    error_code=error_code,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )

    async def _invoke_inner(self, task: Task) -> Optional[str]:
        """执行任务，向用量审计返回已转成错误事件的异常类型"""
        try:
            # 0.记录当前任务实例: file事件推送与Worker任务携带输出流使用
            self._task = task

            # 1.重置Shell输出计数器，防止续接会话时旧状态导致输出截断
            self._shell_console_sent_count.clear()

            # 2.启动心跳: 重置无事件超时计时器+前端"准备运行环境"反馈
            # (SessionLifecycleGuard; 心跳失败不阻断任务执行)
            await self._lifecycle.send_startup_heartbeat(task)

            # 2.5 绑定长任务进度发布器(方案C): 30s进度心跳防300s硬超时误杀
            self._lifecycle.bind_shell_progress_publisher(task)

            # 3.运行时准备: ensure_sandbox+技能脚本增量同步+A2A/MCP初始化
            # (SandboxBootstrap; 含启动各阶段耗时埋点)
            await self._bootstrap.prepare_runtime()

            # 4.循环读取任务中的输入消息队列
            while not await task.input_stream.is_empty():
                event = await self._pop_event(task)
                message = ""

                # 4.判断事件类型是否为消息事件，如果是则处理消息并将附件同步到沙箱中
                if isinstance(event, MessageEvent):
                    message = event.message or ""
                    # P5交付语义: 记录本轮用户消息,供交付过滤做编程/可视化意图判定
                    self._user_message_text = message
                    await self._sync_message_attachments_to_sandbox(event)
                    logger.info(f"AgentTaskRunner received a new message: {message[:50]}...")

                # 5.将消息事件转换为消息对象
                #    附件路径附带OSS地址,供多模态等URL类MCP工具直接使用(见_attachment_prompt_ref)
                #    图片附件压缩为data URL直发多模态LLM(非多模态LLM时images为空,纯文本路径不变)
                images = await self._build_message_image_parts(event)
                await self._maybe_emit_vision_degrade_hint(task, event, images)
                message_obj = Message(
                    message=message,
                    attachments=[
                        _attachment_prompt_ref(attachment)
                        for attachment in event.attachments
                    ],
                    images=images,
                )

                # 6.传递消息对象并运行PlannerReActFlow
                async for event in self._run_flow(message_obj):
                    # 6.5 本轮模型标识(只增不改): 仅消息级模型选择生效时填充
                    self._tag_turn_model(event)
                    # 7.将得到的事件添加到消息队列中
                    await self._put_and_add_event(task, event)

                    # 8-10.事件落库侧效应: 标题更新/is_final写库+未读计数/
                    # WaitEvent状态置位(SessionLifecycleGuard;True=等待用户,终止本轮)
                    if await self._lifecycle.persist_event_side_effects(task, event):
                        return

                    # 11.若输入队列有新消息等待处理，中断当前flow事件流以回到外层循环处理下一条消息
                    if not await task.input_stream.is_empty():
                        break

            # 12.更新会话状态为已完成
            async with self._uow_factory() as uow:
                await uow.session.update_status(self._session_id, SessionStatus.COMPLETED)
            return None
        except asyncio.CancelledError:
            # 13.任务被取消: 处理逻辑移交独立Task并以shield保护(生产cb362859实锤加固)。
            # 取消泄漏场景下处理器自身的await可能被二次取消,裸奔的处理器在首个await
            # 即被击穿,连兜底ErrorEvent都无法写出→全链路静默无响应。
            # shield保护后: 外层立即重抛保持取消语义,内层任务在事件循环中继续完成
            # 分类/清理/终止事件写入/状态收敛(毫秒级),捕获的取消堆栈随之落日志。
            cancel_exc_info = sys.exc_info()
            handler_task = asyncio.create_task(
                self._handle_task_cancellation(task, cancel_exc_info)
            )
            try:
                await asyncio.shield(handler_task)
            except asyncio.CancelledError:
                logger.warning(
                    f"Session [{self._session_id}] cancellation handling interrupted twice, "
                    f"termination event write handed off to background task for fallback completion"
                )
            raise
        except Exception as e:
            logger.exception(f"AgentTaskRunner run failed: {str(e)}")
            await self._emit_degraded_summary(task, str(e))
            await self._put_and_add_event(task, ErrorEvent(error=pick_localized(
                f"AgentTaskRunner出错: {str(e)}",
                f"AgentTaskRunner error: {str(e)}",
                active_language(),
            )))
            async with self._uow_factory() as uow:
                await uow.session.update_status(self._session_id, SessionStatus.COMPLETED)
            return type(e).__name__[:64]
        except BaseException as e:
            # 修复: 捕获GeneratorExit等非Exception的BaseException,防止后台任务静默死亡。
            # GeneratorExit通常由async generator被GC/aclose触发(如LLM流式响应中断),
            # 不被except Exception捕获,导致会话状态停留在中间状态(RUNNING/WAITING)形成僵尸会话。
            # 处理策略: 与CancelledError一致 — 降级交付 + 状态兜底 + 重新抛出(允许上层感知)。
            logger.error(
                f"AgentTaskRunner interrupted by {type(e).__name__}: {e}",
                exc_info=True,
            )
            await self._emit_degraded_summary(task, f"任务被{type(e).__name__}中断")
            await self._put_and_add_event(
                task, ErrorEvent(error=pick_localized(
                    f"任务执行被中断({type(e).__name__}),请重试",
                    f"Task execution was interrupted ({type(e).__name__}); please retry",
                    active_language(),
                )),
            )
            # WAITING状态(已被WaitEvent设置)保持不变,等待用户回复;其余状态更新为COMPLETED
            try:
                async with self._uow_factory() as uow:
                    session = await uow.session.get_by_id(self._session_id)
                    if session and session.status != SessionStatus.WAITING:
                        await uow.session.update_status(
                            self._session_id, SessionStatus.COMPLETED
                        )
            except Exception as status_err:
                logger.warning(
                    f"Session [{self._session_id}] status fallback failed after {type(e).__name__}: {status_err}"
                )
            raise
        finally:
            # 14.在同一个asyncio Task上下文中清理MCP/A2A工具资源
            # 这是关键：streamablehttp_client内部使用anyio.create_task_group()，
            # 要求在同一个Task中进入和退出cancel scope，
            # 所以必须在invoke()的finally块（即初始化MCP的同一个Task）中清理
            await self._cleanup_tools()
            # M3可选档: 会话终局记忆/技能自动提取(默认关+频控+全降级,
            # fire-and-forget后台任务不阻塞会话收尾)
            self._maybe_extract_memories()
            # 可观测性: 会话结束指标快照输出+Redis持久化(已迁至SessionLifecycleGuard)
            await self._lifecycle.emit_metrics_snapshot()

    def _schedule_skill_usage_persist(self, skill_name: str, matched_query: str, tool_success: bool) -> None:
        """C4效果回流: 技能使用记录落库(fire-and-forget, 失败仅告警不阻断会话)"""
        async def _persist() -> None:
            try:
                from app.domain.skills.models.skill_usage import SkillUsage

                async with self._uow_factory() as uow:
                    # 统一技能ID关联: 优先用户个人技能, 回退系统技能; 失败不阻断
                    skill_id = ""
                    version_id = ""
                    try:
                        record = await uow.skill_catalog.get_by_name(
                            skill_name, owner_user_id=self._user_id or "", include_content=False,
                        )
                        if record is None:
                            record = await uow.skill_catalog.get_by_name(
                                skill_name, owner_user_id="", include_content=False,
                            )
                        if record is not None:
                            skill_id = record.id
                            version_id = record.current_version_id or ""
                    except Exception as e:
                        # ID补全失败不影响使用记录落库(仅缺失关联字段)
                        logger.debug(f"Failed to complete ID for skill [{skill_name}], saving usage record with fallback: {e}")
                    await uow.skill_usage.save(SkillUsage(
                        skill_name=skill_name,
                        skill_id=skill_id,
                        version_id=version_id,
                        session_id=self._session_id,
                        user_id=self._user_id or "",
                        matched_query=matched_query,
                        tool_success=tool_success,
                    ))
            except Exception as e:
                logger.warning(f"Failed to persist skill usage record (non-blocking): skill={skill_name}, error={e}")

        try:
            asyncio.get_running_loop().create_task(_persist())
        except RuntimeError:
            pass  # 无运行循环(测试场景)静默跳过

    async def destroy(self) -> None:
        """销毁任务运行器并释放资源"""
        # 1.清除沙箱
        logger.info("Starting cleanup of AgentTaskRunner resources")
        if self._sandbox:
            logger.info("Destroying sandbox environment in AgentTaskRunner")
            await self._sandbox.destroy()

        # 2.取消所有后台异步任务,防止服务关闭后仍有孤儿任务在运行
        # 放在 _cleanup_tools 之前,避免MCP/A2A连接提前关闭导致回调通知失败
        await self.cancel_background_tasks()

        # 3.清除mcp和a2a工具（幂等操作，如果invoke()中已清理则不会重复执行）
        await self._cleanup_tools()

    async def cleanup_browser(self) -> None:
        """清理浏览器状态(导航到空白页,释放当前页面资源)

        停止会话时调用，防止续接会话时残留上个会话的页面状态。
        异常不抛出(仅记录警告)，确保不影响主流程的会话停止。
        """
        # getattr防御: 部分单测绕过__init__构造实例(无_browser),与绑定发布器同模式
        browser = getattr(self, "_browser", None)
        if not browser:
            return
        try:
            await browser.navigate("about:blank")
            logger.info(f"Session [{self._session_id}] browser state cleaned up successfully (navigated to about:blank)")
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] browser state cleanup failed (non-blocking): {e}")

    async def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用)

        委托给 PlannerReActFlow.cancel_background_tasks 取消 shell_execute(async_mode=true)
        启动的后台命令,防止任务运行器实例销毁后仍有孤儿任务在运行。
        异常不抛出(仅记录警告),确保不影响主流程的会话停止。
        """
        # getattr防御: 部分单测绕过__init__构造实例(无_flow),与绑定发布器同模式
        flow = getattr(self, "_flow", None)
        if not flow:
            return
        try:
            await flow.cancel_background_tasks()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to cancel background async tasks (non-blocking): {e}")

    async def on_done(self, task: Task) -> None:
        """任务结束时执行的回调函数

        Args:
            task: 任务对象
        """
        logger.info("AgentTaskRunner task execution finished")