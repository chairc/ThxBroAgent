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

"""Bot 运行时服务（U2 本地 Bot 1v1）

职责边界：
- 会话创建时做权限/状态/版本校验，并把 `bot_version_id` 固定在会话上；
- 执行期只按会话固定的版本解析配置，绝不读取 Bot 的 active_version，
  保证发布新版本不会影响进行中的会话；
- U3 起执行期改为**显式拒绝**：Bot 已停用/无权限/版本已撤回/配置非法时
  抛出 `BotUnavailableError`（由 AgentService 转为用户可见错误事件），
  不再静默降级为普通会话。

开关 `BOT_RUNTIME_MODE` 关闭时本服务不会被路由/执行路径调用。
"""
import logging
from typing import Callable, Optional

from app.application.errors.exceptions import (
    BadRequestError,
    BotUnavailableError,
    ForbiddenError,
    NotFoundError,
)
from app.application.bots.registry.service import (
    can_use_bot,
    is_admin,
)
from app.application.sessions.lifecycle.service import SessionService
from app.core.features import is_bot_runtime_enabled
from app.domain.bots.models.bot import (
    BotDescriptor,
    BotStatus,
    BotTransport,
)
from app.domain.bots.models.bot_runtime import BotRuntimeProfile
from app.domain.sessions.models.event import BaseEvent, MessageEvent
from app.domain.sessions.models.session import Session
from app.domain.identity.models.user import User
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# `bot_versions.status` 中允许被会话固定的状态
_PINNABLE_VERSION_STATUS = "published"


def _role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


class BotRuntimeService:
    """本地 Bot 1v1 会话创建与执行期画像解析"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            session_service: SessionService,
    ) -> None:
        self._uow_factory = uow_factory
        self._session_service = session_service

    async def create_single_session(self, user: User, bot_id: str) -> Session:
        """创建单 Bot 会话

        Args:
            user: 当前用户
            bot_id: Bot ID
        """
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(bot_id)
            if bot is None:
                raise NotFoundError("Bot not found")
            grants = await uow.bot.list_grants(bot_id)

        if not self._can_use(bot, user, grants):
            raise ForbiddenError(
                "You cannot use this Bot: only the owner, the public scope and authorized members can use it; to get access, contact the owner for authorization or contact a super administrator",
            )
        if bot.transport is not BotTransport.LOCAL:
            raise BadRequestError("Only 1:1 sessions with local Bots are supported")
        if bot.status is not BotStatus.ACTIVE:
            raise BadRequestError("The Bot is not enabled, so a session cannot be created")
        if not bot.active_version_id:
            raise BadRequestError("The Bot has no published version, so a session cannot be created")

        # 版本在创建瞬间固定：之后 Bot 再发布新版本也不影响本会话
        async with self._uow_factory() as uow:
            version = await uow.bot.get_version(bot.active_version_id)
        if version is None or version.bot_id != bot.id:
            raise BadRequestError("The Bot's current published version does not exist, so a session cannot be created")
        if version.status != _PINNABLE_VERSION_STATUS:
            raise BadRequestError("The Bot's current version is not published, so a session cannot be created")

        # 提前校验配置，避免创建出永远无法执行的会话
        try:
            BotRuntimeProfile.from_records(bot, version)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        session = await self._session_service.create_session(
            user_id=user.id,
            title=f"与 {bot.name} 对话",
            bot_id=bot.id,
            bot_version_id=version.id,
            bot_mode="single",
            origin="user",
        )
        logger.info(
            "created Bot 1v1 session: session=%s bot=%s version=%s",
            session.id, bot.id, version.id,
        )
        return session

    @staticmethod
    def _can_use(bot: BotDescriptor, user: User, grants) -> bool:
        """会话创建权限：管理员 / owner / 公开 / ACL use 授权"""
        return can_use_bot(
            bot, user.id, _role_value(user), grants, is_admin=is_admin(user),
        )


async def load_session_profile(
        uow: IUnitOfWork,
        session: Session,
) -> Optional[BotRuntimeProfile]:
    """加载会话的 Bot 配置快照

    Args:
        uow: 工作单元
        session: 会话对象
    """
    if not is_bot_runtime_enabled():
        return None
    if not session.bot_id or not session.bot_version_id:
        return None

    bot = await uow.bot.get_any(session.bot_id)
    if bot is None:
        raise BotUnavailableError(
            "The Bot has been deleted, so this session cannot continue", reason="bot_missing",
        )
    if bot.status is not BotStatus.ACTIVE:
        raise BotUnavailableError(
            "The Bot is disabled, so this session cannot continue", reason="bot_disabled",
        )

    version = await uow.bot.get_version(session.bot_version_id)
    if version is None or version.bot_id != bot.id:
        raise BotUnavailableError(
            "The Bot version has been revoked, so this session cannot continue", reason="version_revoked",
        )
    if version.status != _PINNABLE_VERSION_STATUS:
        raise BotUnavailableError(
            "The Bot version has been revoked, so this session cannot continue", reason="version_revoked",
        )

    await _ensure_session_permission(uow, session, bot)

    try:
        return BotRuntimeProfile.from_records(bot, version)
    except ValueError as exc:
        logger.warning("session[%s] invalid pinned version config: %s", session.id, exc)
        raise BotUnavailableError(
            "The Bot version configuration is invalid, so this session cannot continue", reason="config_invalid",
        ) from exc


async def _ensure_session_permission(
        uow: IUnitOfWork,
        session: Session,
        bot: BotDescriptor,
) -> None:
    """执行期复核运行权限（授权被撤销后下一轮显式拒绝）

    会话缺少 user_id（历史/系统会话）时无法归属用户，只做状态与版本校验。
    """
    if not session.user_id:
        return
    user = await uow.user.get_by_id(session.user_id)
    if user is None:
        raise BotUnavailableError(
            "The current user is no longer valid and cannot keep using this Bot", reason="permission_revoked",
        )
    grants = await uow.bot.list_grants(bot.id)
    if not can_use_bot(
            bot, user.id, _role_value(user), grants, is_admin=is_admin(user),
    ):
        raise BotUnavailableError(
            "You cannot use this Bot (the authorization may have been revoked): contact the owner to re-authorize you or contact a super administrator", reason="permission_revoked",
        )


class _BotScopedSessionRepository:
    """Agent 记忆读写代理：把记忆键收敛到 `bot:{bot_id}:{agent}`

    U6 上下文连续性：
    - 共享事实只来自 `session_events` 投影（由调用方注入提示词），不写入记忆；
    - 私有工作记忆写入 `sessions.memories["bot:{bot_id}:{agent}"]`，不同 Bot
      即使跑在同一个群会话里也互不可见；
    - 群成员 Worker 可指定 `memory_session_id`（群会话）作为锚点，
      使同一成员跨多次委派复用同一份私有工作记忆，Worker 自身会话不复制。
    其他仓库方法全部透传，不改变任何非记忆行为。

    U7 记忆版本归属（结论：键不纳入 version）：
    - 记忆属于 Bot 身份而非某一版配置；`bot_versions` 是配置快照，发布新版本
      （哪怕只改提示词）不应让 Bot 失忆，否则每次发布都要迁移/重建历史；
    - 纳入 version 会让同一 Bot 的记忆随版本碎片化，跨版本对比、热回滚都会
      丢上下文，且需要为存量键做双读/迁移，收益仅是“版本间隔离”这一伪需求；
    - 若未来确需版本隔离（例如灰度对比实验），应新增独立的实验域前缀，
      而不是改动身份键——现有键保持不变，无需迁移，历史记忆零丢失。
    """

    def __init__(
            self,
            inner,
            bot_id: str,
            memory_session_id: Optional[str],
            identity: Optional[dict] = None,
    ) -> None:
        self._inner = inner
        self._key_prefix = f"bot:{bot_id}"
        self._memory_session_id = memory_session_id
        # U4 群聊归属: 落库前给助手消息打上本轮应答 Bot 身份，
        # 使刷新/历史回放与实时 SSE 展示一致（SSE 侧由 AgentService 装饰）
        self._identity = identity or None

    def _key(self, agent_name: str) -> str:
        name = agent_name or "agent"
        return f"{self._key_prefix}:{name}"

    def _target_session(self, session_id: str) -> str:
        return self._memory_session_id or session_id

    def _stamp_identity(self, event: BaseEvent) -> BaseEvent:
        """给缺少身份的助手消息补 Bot 身份（其余事件原样返回）"""
        if not self._identity or not isinstance(event, MessageEvent):
            return event
        if event.role != "assistant" or getattr(event, "is_heartbeat", False):
            return event
        if event.bot_id:
            return event
        return event.model_copy(update={
            "bot_id": self._identity.get("bot_id"),
            "bot_name": self._identity.get("bot_name"),
            "bot_avatar_url": self._identity.get("bot_avatar_url") or None,
            "bot_status": "completed",
        })

    async def add_event(self, session_id: str, event: BaseEvent) -> None:
        """向会话追加事件

        Args:
            session_id: 会话 ID
            event: 事件对象
        """
        await self._inner.add_event(session_id, self._stamp_identity(event))

    async def get_memory(self, session_id: str, agent_name: str):
        """读取会话的 Agent 记忆

        Args:
            session_id: 会话 ID
            agent_name: Agent 名称
        """
        return await self._inner.get_memory(
            self._target_session(session_id), self._key(agent_name),
        )

    async def save_memory(self, session_id: str, agent_name: str, memory) -> None:
        """保存会话的 Agent 记忆

        Args:
            session_id: 会话 ID
            agent_name: Agent 名称
            memory: 记忆内容
        """
        await self._inner.save_memory(
            self._target_session(session_id), self._key(agent_name), memory,
        )

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _BotScopedUnitOfWork:
    """UoW 代理：仅重写 `session` 仓库的记忆键，其余全部透传"""

    def __init__(
            self,
            inner,
            bot_id: str,
            memory_session_id: Optional[str],
            identity: Optional[dict] = None,
    ) -> None:
        self._inner = inner
        self._bot_id = bot_id
        self._memory_session_id = memory_session_id
        self._identity = identity
        # 与 DBUnitOfWork 一致：仓库在 __aenter__ 后才可用
        self.session = None

    async def __aenter__(self):
        await self._inner.__aenter__()
        self.session = _BotScopedSessionRepository(
            self._inner.session, self._bot_id, self._memory_session_id,
            identity=self._identity,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return await self._inner.__aexit__(exc_type, exc, tb)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def bot_scoped_uow_factory(
        uow_factory: Callable[[], IUnitOfWork],
        bot_id: str,
        memory_session_id: Optional[str] = None,
        identity: Optional[dict] = None,
) -> Callable[[], IUnitOfWork]:
    """构建 Bot 作用域的 UoW 工厂

    Args:
        uow_factory: 原始 UoW 工厂
        bot_id: Bot ID
        memory_session_id: 记忆归属会话 ID
        identity: Bot 身份信息

    Returns:
        Callable: UoW 工厂
    """
    return lambda: _BotScopedUnitOfWork(
        uow_factory(), bot_id, memory_session_id, identity=identity,
    )
