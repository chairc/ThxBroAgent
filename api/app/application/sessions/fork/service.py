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

"""S2 轨迹回放与分叉: 会话分叉服务(fork_session)

设计目标(对齐方案 S2):
- 失败会话从跑偏步骤分叉重跑(锚点之前的事件前缀复制进新会话,
  锚点及之后丢弃),省去全量重跑;
- Watchdog 介入决策的事后审计与 A/B 提示词对比的同起点重放。

核心语义:
- 分叉会话是普通用户会话(进用户列表/占活跃配额),与 Worker 派生会话
  (parent_session_id,列表排除/配额豁免)语义隔离,溯源走独立字段
  forked_from_session_id + fork_anchor_event_id;
- 事件前缀双写复制(sessions.events jsonb + session_events 行表),
  保留原 event_id 与时间线,SSE 游标/FTS 召回能力与源会话一致;
- 沙箱状态不可复制——分叉点后的工具调用在新会话沙箱自然重放,
  文件/记忆登记链幂等(upsert_file 版本合并)防重复副作用;
- resume_message 非空时分叉后立即后台驱动执行(与定时任务后台消费
  chat 流同机制),空则新会话 PENDING 等待用户继续输入。
"""
import asyncio
import logging
from typing import Callable, Optional

from app.application.errors.exceptions import BadRequestError, NotFoundError, TooManyRequestsError
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.memory.models.memory import Memory
from app.domain.sessions.models.session import Session
from app.domain.ports.storage.uow import IUnitOfWork
from app.core.config import get_settings
from app.core.i18n import localized

logger = logging.getLogger(__name__)

# 前缀复制限流(方案S2风险缓解"数据量→前缀复制限流与配额"):
# 超长会话全量复制会拖垮DB事务,超限拒绝并引导用户选择更早锚点
_MAX_FORK_PREFIX_EVENTS = 2000

# 语义锚点(SSE事件投影不含事件id,前端/API消费方以语义引用分叉点):
# @last_user_message=回退到最后一轮用户消息之前(最高频的"重跑最后一轮"场景)
_ANCHOR_LAST_USER_MESSAGE = "@last_user_message"


class SessionForkService:
    """会话分叉服务(S2)"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            agent_service=None,
    ) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂(每操作独立实例)
            agent_service: AgentService(resume驱动用;测试注入mock,
                运行时由依赖注入传入真实实例)
        """
        self._uow_factory = uow_factory
        self._agent_service = agent_service

    async def fork_session(
            self,
            user_id: str,
            source_session_id: str,
            before_event_id: str,
            title: Optional[str] = None,
            resume_message: Optional[str] = None,
    ) -> Session:
        """从源会话的指定锚点分叉出新会话

        Args:
            user_id: 操作者(JWT属主,须与源会话属主一致)
            source_session_id: 源会话id
            before_event_id: 分叉锚点事件id——该事件之前(不含)的前缀被复制,
                锚点及其后的事件被丢弃;支持语义锚点"@last_user_message"
                (解析为最后一条用户消息事件,即"重跑最后一轮")
            title: 新会话标题(缺省"分叉自 {源标题摘要}")
            resume_message: 分叉后立即驱动执行的消息(缺省PENDING等用户输入)

        Returns:
            新建的分叉会话(含溯源字段)
        """
        # 1.属主与源会话校验
        async with self._uow_factory() as uow:
            source = await uow.session.get_by_id(source_session_id)
        if not source:
            raise NotFoundError(localized("Source session [{source_session_id}] not found", source_session_id=source_session_id))
        if source.user_id != user_id:
            # 统一404防枚举(对齐会话属主校验惯例)
            raise NotFoundError(localized("Source session [{source_session_id}] not found", source_session_id=source_session_id))

        # 2.锚点定位与前缀切割(语义锚点先解析为具体事件id)
        anchor_event_id = self._resolve_anchor(source, before_event_id)
        prefix_events: list = []
        anchor = None
        for event in source.events:
            if event.id == anchor_event_id:
                anchor = event
                break
            prefix_events.append(event)
        if anchor is None:
            raise BadRequestError(
                localized("The fork anchor event [{before_event_id}] does not exist in the source session event stream", before_event_id=before_event_id)
            )
        if not prefix_events:
            raise BadRequestError(
                "The fork prefix is empty (the anchor is the first event) and there is no history to inherit, please create a new session instead"
            )
        if len(prefix_events) > _MAX_FORK_PREFIX_EVENTS:
            raise BadRequestError(
                localized("The fork prefix event count [{len}] exceeds the limit [{_MAX_FORK_PREFIX_EVENTS}], choose a later anchor", len=len(prefix_events), _MAX_FORK_PREFIX_EVENTS=_MAX_FORK_PREFIX_EVENTS)
            )

        # 3.活跃配额检查(分叉会话是普通用户会话,与手动创建同额)
        await self._ensure_quota(user_id)

        # 4.构造分叉会话(继承项目归属;files不复制——由重放自然重建;
        #    memories从前缀对话重建,LLM上下文与事件回放保持一致)
        latest_text, latest_at = self._latest_dialog(prefix_events)
        forked = Session(
            user_id=user_id,
            project_id=source.project_id,
            title=title or f"分叉自 {source.title[:20]}",
            forked_from_session_id=source_session_id,
            fork_anchor_event_id=anchor_event_id,
            events=prefix_events,
            memories=self._build_fork_memories(source, prefix_events),
            latest_message=latest_text,
            latest_message_at=latest_at,
        )
        async with self._uow_factory() as uow:
            await uow.session.fork_session(forked)
        logger.info(
            f"session fork completed: {source_session_id} -[{before_event_id})-> {forked.id}, "
            f"prefix event count={len(prefix_events)}, resume={'yes' if resume_message else 'no'}"
        )

        # 5.可选立即驱动(后台执行,失败不阻塞分叉响应;错误经事件流用户可见)
        if resume_message and resume_message.strip():
            # 首轮失败可能早于记忆写入。仅错误锚点缺记忆时补上该轮指令。
            if isinstance(anchor, ErrorEvent) and not forked.memories:
                for previous in reversed(prefix_events):
                    if isinstance(previous, MessageEvent) and previous.role == "user":
                        if previous.message and previous.message != resume_message:
                            resume_message = f"{previous.message}\n\n{resume_message}"
                        break
            asyncio.get_running_loop().create_task(
                self._run_fork_chat(forked.id, resume_message)
            )
        return forked

    @staticmethod
    def _build_fork_memories(source: Session, prefix_events: list) -> dict:
        """从前缀事件重建各Agent对话记忆(LLM上下文与事件回放一致性)

        LLM上下文经sessions.memories加载而非events重建——分叉若不重建记忆,
        新会话LLM看不到任何历史(E2E实证)。重建规则(对齐Memory对话语义):
        - user消息全量纳入(用户指令是对话主线)
        - assistant仅最终回复(is_final)与提问(is_ask)纳入
        - 思考中间轮(is_thinking)/心跳(is_heartbeat)跳过
        - 源会话memories为空则返回空dict(源本无记忆,保持一致)
        注: 工具调用细节不重建——由事件回放与L3召回覆盖,且紧急压缩
        本就将工具历史压缩为摘要,对话级重建满足分叉续跑的上下文需求。
        """
        if not source.memories:
            return {}
        dialog_messages = []
        for event in prefix_events:
            if not isinstance(event, MessageEvent) or not event.message:
                continue
            if getattr(event, "is_heartbeat", False) or getattr(event, "is_thinking", False):
                continue
            if event.role == "assistant" and not (
                    getattr(event, "is_final", False) or getattr(event, "is_ask", False)
            ):
                continue
            dialog_messages.append({"role": event.role, "content": event.message})
        rebuilt = Memory(messages=dialog_messages)
        rebuilt.mark_clean()
        return {agent_name: rebuilt.model_copy(deep=True) for agent_name in source.memories}

    @staticmethod
    def _resolve_anchor(source: Session, before_event_id: str) -> Optional[str]:
        """解析分叉锚点为具体事件id

        支持语义锚点"@last_user_message"(最后一条用户消息事件,即重跑最后一轮);
        无用户消息时返回None走统一"锚点不存在"错误。空锚点显式报错引导。
        """
        if not before_event_id:
            raise BadRequestError("The fork anchor event id (before_event_id) cannot be empty")
        if before_event_id == _ANCHOR_LAST_USER_MESSAGE:
            for event in reversed(source.events):
                if isinstance(event, MessageEvent) and event.role == "user":
                    return event.id
            return None
        return before_event_id

    async def _ensure_quota(self, user_id: str) -> None:
        """per-user活跃会话配额检查(对齐SessionService.create_session语义)"""
        if not user_id:
            return
        max_active = get_settings().max_active_sessions_per_user
        async with self._uow_factory() as uow:
            active_count = await uow.session.count_active_by_user(user_id)
        if active_count >= max_active:
            raise TooManyRequestsError(
                localized("The active session limit ({max_active}) has been reached, stop or delete some sessions before forking", max_active=max_active)
            )

    @staticmethod
    def _latest_dialog(prefix_events: list) -> tuple:
        """提取前缀中最后一条对话消息(文本摘要,时间),供列表展示

        未命中对话消息时回退(空文本,最后事件时间),保证列表排序字段非空。
        """
        for event in reversed(prefix_events):
            if isinstance(event, MessageEvent) and event.message:
                return event.message[:200], event.created_at
        return "", (prefix_events[-1].created_at if prefix_events else None)

    async def _run_fork_chat(self, session_id: str, message: str) -> None:
        """后台消费分叉会话chat流至终态(与定时任务/Worker消费同机制)

        事件持久化/未读数/SSE推送由chat管道既有逻辑完成;此处仅跟踪
        终态日志,异常自消化不外抛(后台任务无调用方接收)。
        """
        final_message = ""
        try:
            async for event in self._agent_service.chat(
                session_id=session_id, message=message,
            ):
                if isinstance(event, MessageEvent) and getattr(event, "is_final", False):
                    final_message = event.message or ""
                elif isinstance(event, ErrorEvent):
                    logger.warning(
                        f"forked session[{session_id}] continuation error: {event.error}"
                    )
                    return
            logger.info(
                f"forked session[{session_id}] continuation completed: {final_message[:60]}"
            )
        except Exception as e:
            logger.exception(f"forked session[{session_id}] continuation exception: {e}")
