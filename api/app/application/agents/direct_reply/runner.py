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

"""简单问题直答任务运行器

寒暄/简单问答不需要沙箱、浏览器、MCP/A2A 等执行环境。本运行器只做:
1. 从任务输入流读取用户消息
2. 单次轻量 LLM 调用生成回复
3. 产出最终 MessageEvent + DoneEvent

与 AgentTaskRunner 的区别: 不创建/初始化任何执行环境,不进入规划-执行-汇总流程。
"""
import asyncio
import logging
import time
from typing import Any, Callable, Optional

from pydantic import TypeAdapter

from app.domain.ports.llm.llm import LLM
from app.domain.ports.llm.usage import llm_usage_scope
from app.domain.ports.task.task import Task, TaskRunner
from app.domain.sessions.models.event import BaseEvent, DoneEvent, ErrorEvent, Event, MessageEvent, TitleEvent
from app.domain.sessions.models.session import SessionStatus
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.agents.prompts.registry.packs import get_prompt_pack
from app.domain.ports.llm.dsml_parser import strip_dsml_artifacts
from app.core.features import is_reply_language_enabled
from app.core.system_settings import get_app_creator, get_app_name
from app.domain.agents.language import (
    pick_localized,
    resolve_session_working_language,
    resolve_working_language,
    status_text,
    with_language_block,
)
from app.domain.agents.personality import with_style_block

logger = logging.getLogger(__name__)

# 直答会话自动标题最大长度(超出截断,避免标题过长)
_TITLE_MAX_CHARS = 30
# 会话创建时的占位标题: 视为"未生成",允许直答链路覆盖
_PLACEHOLDER_TITLES = {"新对话", "未命名任务", "未命名会话"}


def _derive_title(user_text: str) -> str:
    """从用户问题派生会话标题(简单问题无Planner计划标题可用)

    取首行并压缩空白,超长截断;空文本回退"新会话"。
    例:"你好"→"你好","地月距离是多少"→"地月距离是多少"。
    """
    text = " ".join((user_text or "").strip().split())
    title = text[:_TITLE_MAX_CHARS].rstrip("，,。.?？!！;；:：、 ")
    return title or "新会话"

# LLM 失败/空内容时的兜底文案(直答场景不向用户暴露技术错误)
_FALLBACK_REPLY = "抱歉，刚才没能生成回复，请再试一次。"
_FALLBACK_REPLY_EN = "Sorry, I couldn't generate a reply just now. Please try again."


class DirectReplyRunner(TaskRunner):
    """简单问题直答运行器(无执行环境)"""

    # 用户回复风格块默认空串: 未注入时请求体与改动前逐字一致
    _style_block: str = ""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            llm: LLM,
            session_id: str,
            turn_usage_accumulator: Optional[Any] = None,
            credit_accumulator: Optional[Any] = None,
            turn_model_meta: Optional[Any] = None,
            style_block: Optional[str] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._llm = llm
        self._session_id = session_id
        # 本轮模型用量累加器(None=未选用官方/个人模型或模型目录关闭)
        self._turn_usage_accumulator = turn_usage_accumulator
        # 本轮积分用量累加器(None=积分开关关闭)
        self._credit_accumulator = credit_accumulator
        # 本轮模型解析结果(None=部署主模型; 仅用于消息标识)
        self._turn_model_meta = turn_model_meta
        # 用户回复风格块(空=None=无风格, 请求体与改造前逐字一致)
        self._style_block = style_block or ""

    async def invoke(self, task: Task) -> None:
        """读取并回复任务输入流中的消息,结束后将会话置为 COMPLETED

        Args:
            task: 任务对象
        """
        started = time.monotonic()
        success = True
        try:
            while not await task.input_stream.is_empty():
                event_id, event_str = await task.input_stream.pop()
                if not event_str:
                    continue
                event = TypeAdapter(Event).validate_json(event_str)
                event.id = event_id
                user_text = getattr(event, "message", "") or ""
                if not user_text.strip():
                    logger.warning(f"session[{self._session_id}] direct reply received empty message, skipped")
                    continue

                # 直答开始前推送"正在思考"心跳,替换创建任务阶段的通用等待文案;
                # is_streaming=True 仅推SSE不落库,前端ThinkingIndicator按is_heartbeat展示。
                # 文案按当前消息的工作语言渲染(无语言信号时回退中文)。
                await self._put_and_add_event(
                    task,
                    MessageEvent(
                        role="assistant",
                        message=status_text(
                            "direct_reply_waiting",
                            resolve_working_language(user_text) if is_reply_language_enabled() else None,
                        ),
                        is_streaming=True,
                        is_heartbeat=True,
                    ),
                )

                # 简单问题无Planner计划标题: 用首个用户问题派生标题并推送TitleEvent,
                # 保证"你好/我是谁/地月距离"等直答会话也能自动生成题目
                await self._ensure_title(task, user_text)

                content = await self._generate_metered_reply(user_text)
                final_event = MessageEvent(
                    role="assistant",
                    message=content,
                    is_final=True,
                )
                self._tag_turn_model(final_event)
                await self._put_and_add_event(task, final_event)
                try:
                    async with self._uow_factory() as uow:
                        await uow.session.update_latest_message(
                            self._session_id, content, final_event.created_at,
                        )
                        await uow.session.increment_unread_message_count(self._session_id)
                except Exception as e:
                    # 展示侧更新失败不阻断回复交付(事件已入输出流)
                    logger.warning(f"session[{self._session_id}] direct reply failed to update latest message: {e}")

            await self._put_and_add_event(task, DoneEvent())
        except asyncio.CancelledError:
            success = False
            logger.info(f"session[{self._session_id}] simple-question direct reply cancelled")
            raise
        except Exception as e:
            success = False
            logger.exception(f"session[{self._session_id}] simple-question direct reply run failed: {e}")
            try:
                await self._put_and_add_event(
                    task, ErrorEvent(error=pick_localized(
                        f"AI回复失败: {str(e)[:100]}",
                        f"AI reply failed: {str(e)[:100]}",
                        await resolve_session_working_language(
                            self._uow_factory, self._session_id,
                        ),
                    ))
                )
            except Exception as put_err:
                logger.warning(f"session[{self._session_id}] direct reply error event write failed: {put_err}")
        finally:
            if self._turn_usage_accumulator is not None:
                await self._turn_usage_accumulator.flush(
                    success=success,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            if self._credit_accumulator is not None:
                await self._credit_accumulator.flush(
                    success=success,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            try:
                async with self._uow_factory() as uow:
                    await uow.session.update_status(self._session_id, SessionStatus.COMPLETED)
            except Exception as e:
                logger.warning(f"session[{self._session_id}] direct reply session state update failed: {e}")

    async def _generate_metered_reply(self, user_text: str) -> str:
        """在用量作用域内生成直答内容

        Args:
            user_text: 用户消息
        """
        accumulator = self._turn_usage_accumulator
        credit_accumulator = self._credit_accumulator
        if accumulator is None and credit_accumulator is None:
            return await self._generate_reply(user_text)
        sinks = []
        if accumulator is not None:
            sinks.append(accumulator.record)
        if credit_accumulator is not None:
            sinks.append(credit_accumulator.record)

        def _sink(stats) -> None:
            for sink in sinks:
                sink(stats)

        with llm_usage_scope(None, extra_sink=_sink):
            return await self._generate_reply(user_text)

    def _tag_turn_model(self, event: MessageEvent) -> None:
        """给直答消息打本轮模型标识（只增不改）

        Args:
            event: 助手消息事件
        """
        meta = getattr(self, "_turn_model_meta", None)
        if meta is None:
            return
        event.model_id = meta.model_id
        event.model_name = meta.display_name
        event.model_scope = meta.scope.value

    async def _ensure_title(self, task: Task, user_text: str) -> None:
        """首次直答时生成会话标题(已有标题不覆盖,避免覆盖用户重命名)

        标题持久化到会话并推送TitleEvent,前端会话列表可实时更新。
        失败仅告警,不影响直答主流程。
        """
        try:
            title = _derive_title(user_text)
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(self._session_id)
                existing_title = (session.title or "").strip() if session is not None else ""
                # 仅空标题或创建时的占位标题("新对话")可覆盖;用户主动重命名后不覆盖
                if existing_title and existing_title not in _PLACEHOLDER_TITLES:
                    return
                await uow.session.update_title(self._session_id, title)
            await self._put_and_add_event(task, TitleEvent(title=title))
        except Exception as e:
            logger.warning(f"session[{self._session_id}] direct reply title generation failed (non-blocking): {e}")

    async def _generate_reply(self, user_text: str) -> str:
        """单次轻量 LLM 调用生成直答内容(失败返回兜底文案)

        用户风格块（设置-个性化）按「风格块 → 语言块 → 原文」顺序前置，未配置风格时
        请求体与改动前逐字一致。
        """
        enabled = is_reply_language_enabled()
        language = resolve_working_language(user_text) if enabled else None
        pack = get_prompt_pack(language) if enabled else get_prompt_pack("zh")
        fallback = _FALLBACK_REPLY if not enabled or language == "zh" else _FALLBACK_REPLY_EN
        try:
            response = await self._llm.invoke(
                messages=[{
                    "role": "user",
                    "content": pack.direct_reply.format(
                        message=with_style_block(
                            with_language_block(user_text, language), self._style_block,
                        ),
                        app_name=get_app_name(),
                        creator_name=get_app_creator(),
                    ),
                }],
                tools=None,
                response_format=None,
            )
            content = strip_dsml_artifacts((response.get("content") or "").strip())
            if content:
                return content
            logger.warning(f"session[{self._session_id}] direct reply LLM returned empty content, using fallback text")
        except Exception as e:
            logger.warning(f"session[{self._session_id}] direct reply LLM call failed, using fallback text: {e}")
        return fallback

    async def _put_and_add_event(self, task: Task, event: BaseEvent) -> None:
        """写入任务输出流并持久化到会话事件(与 AgentTaskRunner 语义一致)

        is_streaming=True 的心跳/增量事件仅推SSE,不落库。
        """
        event_id = await task.output_stream.put(event.model_dump_json())
        event.id = event_id
        if getattr(event, "is_streaming", False):
            return
        try:
            async with self._uow_factory() as uow:
                await uow.session.add_event(self._session_id, event)
        except Exception as e:
            logger.warning(f"session[{self._session_id}] direct reply event persistence failed: {e}")

    async def destroy(self) -> None:
        """无执行环境需要释放"""
        return None

    async def on_done(self, task: Task) -> None:
        """任务结束回调(直答无额外资源需清理)

        Args:
            task: 任务对象
        """
        return None