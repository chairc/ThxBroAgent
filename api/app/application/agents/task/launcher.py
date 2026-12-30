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

"""任务启动 mixin：后台创建任务、投递消息、启动执行与启动埋点。"""
import anyio
import asyncio
import logging
import time
from typing import Optional

from app.application.agents.runtime.shared import (
    _ROUND_INTERRUPTED_ERROR_TEXT,
    _ROUND_START_ERROR_TEXT,
)
from app.application.errors.exceptions import (
    BotUnavailableError,
    CreditsExhaustedError,
    CreditsUnavailableError,
    ModelNotAccessibleError,
    ModelNotConfiguredError,
    ModelQuotaExceededError,
)
from app.domain.app_config.models.llm_model import ModelCallAudit, ModelCallStatus
from app.domain.sessions.models.event import MessageEvent
from app.domain.agents.language import pick_localized, resolve_session_working_language
from app.domain.sessions.models.session import Session, SessionStatus
from app.core.i18n import localize_message

logger = logging.getLogger(__name__)


class TaskLaunchMixin:
    """任务启动 mixin：后台创建任务、投递消息、启动执行与启动埋点。"""

    async def _create_and_invoke_task_background(
        self, session_id: str, session: Session, message_event: MessageEvent,
        trace_t0: Optional[float] = None,
    ) -> None:
        """在后台创建并启动任务(独立于SSE连接生命周期)

        核心重构: _create_task涉及沙箱创建(秒级耗时),在SSE流中直接await会
        阻塞事件输出20s+,导致SSE断连和用户体验问题。改为后台asyncio.create_task
        执行,SSE流通过_wait_for_task轮询等待task就绪。

        流程:
        1. shield保护_create_task不被SSE断连取消
        2. _create_task完成后检查停止请求(用户可能在等待期间点击停止)
        3. 检查并恢复被重连请求过早标记的COMPLETED状态
        4. 投递消息到任务输入流并启动任务

        异常处理: 任何异常都触发_safe_complete_session,防止会话永久PENDING。
        """
        # 首响应埋点基准: 优先沿用chat入口T0(含会话准备), 缺省以本函数入口为基准
        t0 = trace_t0 if trace_t0 is not None else time.monotonic()
        try:
            with anyio.CancelScope(shield=True):
                # 写入"任务创建中"标记(跨副本SSE重连请求据此等待而非误标COMPLETED)
                await self._mark_task_creating(session_id)
                task = await self._create_task(session, message_event)
                logger.info(
                    f"startup_trace session={session_id} phase=create_task_done "
                    f"elapsed_ms={int((time.monotonic() - t0) * 1000)}"
                )
                self._bind_startup_trace(task, t0)
                if not task:
                    logger.error(f"session[{session_id}] background task creation failed")
                    language = await resolve_session_working_language(
                        self._uow_factory, session_id,
                    )
                    await self._persist_round_error(
                        session_id,
                        pick_localized(
                            _ROUND_START_ERROR_TEXT,
                            "The task failed to start; please retry",
                            language,
                        ),
                        language=language,
                    )
                    asyncio.create_task(self._safe_complete_session(session_id))
                    return

                # 检查用户是否在_create_task执行期间请求了停止
                # 跨实例检查,即便stop请求落在其它API实例也能感知
                if await self._is_stop_requested(session_id):
                    await self._remove_stop_request(session_id)
                    logger.info(f"session[{session_id}] _create_task completed but user requested stop, not starting task")
                    asyncio.create_task(self._safe_complete_session(session_id))
                    return

                # 检查并恢复被重连请求过早标记的COMPLETED状态
                async with self._uow_factory() as uow:
                    latest_session = await uow.session.get_by_id(session_id)
                    if latest_session and latest_session.status == SessionStatus.COMPLETED:
                        await uow.session.update_status(
                            session_id, SessionStatus.RUNNING
                        )
                        logger.info(
                            f"session[{session_id}] _create_task completed, state was changed to COMPLETED by reconnect request,"
                            f" restored to RUNNING to ensure task output displays properly"
                        )

                # 投递消息并启动任务
                event_id = await task.input_stream.put(message_event.model_dump_json())
                message_event.id = event_id
                from app.core.metrics import task_started, task_finished
                task_started()
                try:
                    await task.invoke()
                finally:
                    task_finished()
                logger.info(f"session[{session_id}] background task started, message delivered: {message_event.message[:50]}...")
        except (ModelNotConfiguredError, ModelNotAccessibleError) as e:
            # 无可用模型(46001)/指定模型不可用(46003): 明确提示, 不做隐式换模型
            logger.warning(f"session[{session_id}] turn model rejected({e.code}): {e.msg}")
            await self._remove_stop_request(session_id)
            language = await resolve_session_working_language(self._uow_factory, session_id)
            message = localize_message(e.msg, language)
            await self._persist_round_error(
                session_id, message, error_code=str(e.code), retryable=False,
                user_message=message, language=language,
            )
            asyncio.create_task(self._safe_complete_session(session_id))
        except ModelQuotaExceededError as e:
            # 官方模型每日配额耗尽: 显式拒绝(429/46002), 不做隐式换模型
            logger.warning(f"session[{session_id}] model quota exceeded: {e.msg}")
            await self._remove_stop_request(session_id)
            language = await resolve_session_working_language(self._uow_factory, session_id)
            message = localize_message(e.msg, language)
            await self._persist_round_error(
                session_id, message, error_code=str(e.code), retryable=False,
                user_message=message, language=language,
            )
            await self._record_quota_rejected(session_id, session.user_id, e)
            asyncio.create_task(self._safe_complete_session(session_id))
        except (CreditsExhaustedError, CreditsUnavailableError) as e:
            # 积分额度阻断: 显式拒绝(49002/49003), 不静默放行
            logger.warning(f"session[{session_id}] credit quota rejected({e.code}): {e.msg}")
            await self._remove_stop_request(session_id)
            language = await resolve_session_working_language(self._uow_factory, session_id)
            message = localize_message(e.msg, language)
            await self._persist_round_error(
                session_id, message, error_code=str(e.code), retryable=False,
                user_message=message, language=language,
            )
            asyncio.create_task(self._safe_complete_session(session_id))
        except BotUnavailableError as e:
            # U3 显式拒绝: Bot 停用/无权限/版本撤回/配置非法 → 用户可见错误,不静默降级
            logger.warning(f"session[{session_id}] Bot unavailable: {e.reason} {e.msg}")
            await self._remove_stop_request(session_id)
            reason = getattr(e, "reason", "")
            # U1: 授权被撤回单独成码（可区分"用户无权用该 Bot"与"Bot 本身失效"）
            language = await resolve_session_working_language(self._uow_factory, session_id)
            message = localize_message(e.msg, language)
            await self._persist_round_error(
                session_id, message,
                error_code=("BOT_PERMISSION_REVOKED" if reason == "permission_revoked"
                            else "BOT_UNAVAILABLE"),
                retryable=False,
                user_message=message, bot_reason=reason, language=language,
            )
            asyncio.create_task(self._safe_complete_session(session_id))
        except Exception as e:
            logger.error(f"session[{session_id}] background task creation error: {e}", exc_info=True)
            # 清理停止标记(进程内+Redis),避免僵尸标记影响后续_create_task
            await self._remove_stop_request(session_id)
            # 持久化失败事件(先于状态收敛,保证chat等待循环退出时补发可见)
            language = await resolve_session_working_language(self._uow_factory, session_id)
            await self._persist_round_error(
                session_id,
                pick_localized(
                    _ROUND_START_ERROR_TEXT, "The task failed to start; please retry", language,
                ),
                language=language,
            )
            asyncio.create_task(self._safe_complete_session(session_id))
        except BaseException as e:
            # 修复: 捕获GeneratorExit等非Exception的BaseException,防止后台任务静默死亡。
            # GeneratorExit不被except Exception捕获,会跳过_safe_complete_session,
            # 导致会话永久停留在PENDING/RUNNING/WAITING状态(僵尸会话)。
            # 此处作为invoke() except BaseException的上层安全网,确保会话状态一定被更新。
            logger.error(
                f"session[{session_id}] background task interrupted by {type(e).__name__}: {e}",
                exc_info=True,
            )
            language = await resolve_session_working_language(self._uow_factory, session_id)
            await self._persist_round_error(
                session_id,
                pick_localized(
                    _ROUND_INTERRUPTED_ERROR_TEXT,
                    "The task was interrupted; please retry",
                    language,
                ),
                language=language,
            )
            asyncio.create_task(self._safe_complete_session(session_id))
            raise
        finally:
            # 清除"任务创建中"标记(成功/失败/异常均清理;副本崩溃残留由TTL兜底)
            await self._clear_task_creating(session_id)

    async def _record_quota_rejected(
            self, session_id: str, user_id: Optional[str], error: ModelQuotaExceededError,
    ) -> None:
        """记录配额拒绝审计（失败仅告警，不阻断会话收尾）

        Args:
            session_id: 会话 ID
            user_id: 用户 ID
            error: 配额拒绝异常（携带模型信息）
        """
        service = getattr(self, "_model_usage_service", None)
        if service is None or not error.model_id:
            return
        try:
            await service.record_audit(ModelCallAudit(
                user_id=user_id,
                model_id=error.model_id,
                model_name=error.model_name,
                scope=error.scope,
                session_id=session_id,
                request_count=0,
                status=ModelCallStatus.QUOTA_REJECTED,
                error_code=str(error.code),
            ))
        except Exception as e:
            logger.warning(f"session[{session_id}] quota audit write failed (ignored): {e}")

    def _bind_startup_trace(self, task: object, t0: float) -> None:
        """把首响应埋点基准T0绑定到Runner/Flow(供后续沙箱/工具/Flow/计划分段上报)

        仅写实例属性, 不改变任何执行语义; task为None或测试替身时静默跳过。
        """
        runner = getattr(task, "_task_runner", None)
        if runner is None:
            return
        try:
            setattr(runner, "_startup_t0", t0)
            flow = getattr(runner, "_flow", None)
            if flow is not None:
                setattr(flow, "_startup_t0", t0)
        except Exception as e:
            logger.debug(f"first response metric baseline binding failed (ignored): {e}")
