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

"""Bot 编排 mixin：Bot 运行画像、群聊直呼、身份打标与模型派生。"""
import logging
from app.application.errors.exceptions import BotUnavailableError
from app.core.features import is_bot_runtime_enabled
from app.domain.sessions.models.event import MessageEvent
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class BotOrchestrationMixin:
    """Bot 编排 mixin：Bot 运行画像、群聊直呼、身份打标与模型派生。"""

    async def _resolve_memory_anchor(self, session) -> Optional[str]:
        """群成员 Worker 的私有记忆锚点：父群会话 id

        - 普通/群聊会话本身：返回 None（记忆落在自身会话行上）；
        - 群成员 Worker：返回父群会话 id，使 `bot:{bot_id}:*` 记忆跨委派连续；
        - 父会话不是群聊/读取失败：返回 None，保持 Worker 会话自有记忆（不阻断执行）。
        """
        parent_id = getattr(session, "parent_session_id", None)
        if not parent_id:
            return None
        try:
            async with self._uow_factory() as uow:
                parent = await uow.session.get_by_id(parent_id)
        except Exception as exc:
            logger.warning(f"session[{session.id}] memory anchor parsing failed (treated as session own): {exc}")
            return None
        if parent is None or getattr(parent, "bot_mode", None) != "group":
            return None
        return parent.id

    async def _resolve_bot_profile(self, session):
        """U2/U3/U4: 解析本轮 Bot 运行画像

        - 普通会话/开关关闭返回 None，执行路径与现状一致；
        - 群聊 @ 直呼轮次：用本轮覆盖的成员 Bot/版本替代会话协调者（只作用一轮）；
        - 停用/无权限/版本撤回/配置非法抛 BotUnavailableError 显式拒绝，
          由后台任务入口转为用户可见错误事件（不静默降级）。
        """
        overrides = getattr(self, "_session_bot_overrides", None)
        override = overrides.pop(session.id, None) if overrides else None
        target_session = session
        if override:
            target_session = session.model_copy(update={
                "bot_id": override.get("bot_id"),
                "bot_version_id": override.get("bot_version_id"),
            })
        if not getattr(target_session, "bot_id", None):
            return None
        try:
            from app.application.bots.runtime.service import load_session_profile

            async with self._uow_factory() as uow:
                profile = await load_session_profile(uow, target_session)
        except BotUnavailableError:
            raise
        except Exception as exc:
            logger.warning(f"session[{session.id}] Bot runtime profile parsing failed (falling back to normal session): {exc}")
            return None
        if profile is not None:
            # U4 群聊身份打标: 仅群聊会话登记,普通 Bot 1v1 不改变渲染语义
            if getattr(session, "bot_mode", None) == "group":
                self._session_bot_identity[session.id] = {
                    "bot_id": profile.bot_id,
                    "bot_name": profile.bot_name,
                    "bot_avatar_url": profile.bot_avatar_url or "",
                }
        return profile

    def _decorate_bot_identity(self, session_id: str, event):
        """U4: 给群聊助手消息打上产出 Bot 的身份标识

        仅群聊会话登记了身份；普通会话/非助手消息/已带身份的事件原样返回，
        因此对现有渲染与数据无影响。
        """
        identity = getattr(self, "_session_bot_identity", {}).get(session_id)
        if not identity or not isinstance(event, MessageEvent):
            return event
        if event.role != "assistant" or getattr(event, "is_heartbeat", False):
            return event
        if event.bot_id:
            return event
        return event.model_copy(update={
            "bot_id": identity.get("bot_id"),
            "bot_name": identity.get("bot_name"),
            "bot_avatar_url": identity.get("bot_avatar_url") or None,
            "bot_status": "completed",
        })

    async def _emit_group_member_event(
            self,
            session_id: str,
            bot_id: str,
            report: Dict[str, Any],
            task_holder: Dict[str, Any],
    ) -> None:
        """U4: 把群成员子任务结果回流到群消息流（成功/失败都可见）

        失败必须携带原因（bot_error），前端据此渲染明确失败态；
        回流失败仅告警，不影响成员执行结果与协调者主流程。
        """
        task = task_holder.get("task")
        if task is None:
            return
        success = bool(report.get("success"))
        summary = str(
            report.get("summary")
            or ("成员执行完成" if success else "成员执行失败（无更多信息）")
        )
        bot = None
        try:
            async with self._uow_factory() as uow:
                bot = await uow.bot.get_any(bot_id)
        except Exception as exc:
            logger.warning(f"group member[{bot_id}] identity read failed (only affects display name): {exc}")
        event = MessageEvent(
            role="assistant",
            message=summary,
            is_final=True,
            bot_id=bot_id,
            bot_name=bot.name if bot is not None else bot_id,
            bot_avatar_url=bot.avatar_url if bot is not None else None,
            bot_status="completed" if success else "failed",
            bot_error=None if success else summary,
        )
        try:
            event.id = await task.output_stream.put(event.model_dump_json())
            async with self._uow_factory() as uow:
                await uow.session.add_event(session_id, event)
        except Exception as exc:
            logger.warning(f"group member[{bot_id}] result return failed: {exc}")

    async def _resolve_group_turn_override(self, session, message: str) -> Optional[str]:
        """U4: 解析群聊 @ 直呼并登记本轮 Bot 覆盖

        Returns: None=无直呼(协调者处理);""=已登记覆盖(本轮由成员执行)。
        Raises: BadRequestError(不存在/无权/停用/多义),由调用方转为用户可见错误。
        """
        if not is_bot_runtime_enabled():
            return None
        if getattr(session, "bot_mode", None) != "group":
            return None
        from app.application.bots.group.service import BotGroupService

        service = BotGroupService(self._uow_factory, None)
        turn = await service.resolve_turn(
            await self._load_session_owner(session), session, message,
        )
        if turn is None:
            return None
        self._session_bot_overrides[session.id] = {
            "bot_id": turn.bot_id,
            "bot_version_id": turn.bot_version_id,
        }
        logger.info(
            "group direct mention: session=%s bot=%s (%s)",
            session.id, turn.bot_name, turn.bot_id,
        )
        return ""

    async def _load_session_owner(self, session):
        """U4: 读取会话归属用户（群聊 @ 权限校验用）"""
        async with self._uow_factory() as uow:
            user = await uow.user.get_by_id(session.user_id) if session.user_id else None
        if user is None:
            raise BotUnavailableError("The current user is no longer valid and cannot use group chats", reason="permission_revoked")
        return user

    def _build_bot_llm(self, bot_profile):
        """U2: 按 Bot 版本模型配置派生 LLM(缓存;失败降级为部署主LLM)"""
        model_name = bot_profile.model_name
        if not model_name or self._llm_config is None:
            return None
        model_cfg = bot_profile.config.model
        updates: Dict[str, Any] = {"model_name": model_name}
        if model_cfg.temperature is not None:
            updates["temperature"] = model_cfg.temperature
        if model_cfg.max_output_tokens is not None:
            updates["max_tokens"] = model_cfg.max_output_tokens
        cache_key = (
            f"{model_name}|{updates.get('temperature')}|{updates.get('max_tokens')}"
        )
        cached = self._bot_llm_cache.get(cache_key)
        if cached is not None:
            return cached
        try:
            from app.domain.ports.runtime.providers import create_llm

            llm = create_llm(self._llm_config.model_copy(update=updates))
        except Exception as exc:
            logger.warning(
                f"Bot[{bot_profile.bot_id}] model[{model_name}] build failed (falling back to deployment LLM): {exc}"
            )
            return None
        # 模型组合数量有限;超上限时整体清空,避免长期运行无界增长
        if len(self._bot_llm_cache) >= 32:
            self._bot_llm_cache.clear()
        self._bot_llm_cache[cache_key] = llm
        return llm
