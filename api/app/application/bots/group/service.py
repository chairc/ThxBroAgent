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

"""U4 群聊与协调者编排服务

职责：
- 多 Bot 会话创建（≥2 成员，首个/显式指定为协调者，版本创建时固定）；
- 成员增删（协调者不可移除，至少保留 1 个成员）；
- `@` 直呼解析（优先级/同名冲突/不存在/无权全部显式报错，禁止静默忽略）；
- 为协调者提供本地成员路由（delegate_workers 的 role → 本地 Bot）。

开关：所有入口由路由层用 `BOT_RUNTIME_MODE` 守卫（off→404），本服务不做开关判断。
审计：写操作走 `bot.audit` 结构化日志（与 U3 管理面同一口径，无需新增迁移）。
"""
import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from app.application.errors.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
)
from app.application.bots.registry.service import (
    can_use_bot,
    is_admin,
)
from app.application.sessions.lifecycle.service import SessionService
from app.domain.bots.models.bot import (
    BotDescriptor,
    BotStatus,
    BotTransport,
    BotVersionSnapshot,
    SessionBotMember,
)
from app.domain.sessions.models.session import Session
from app.domain.identity.models.user import User
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.bots.routing.mention import (
    MentionMember,
    format_candidates,
    resolve_message_mentions,
    resolve_mention,
    strip_mentions,
)
from app.core.i18n import localized

logger = logging.getLogger(__name__)
audit_logger = logging.getLogger("bot.audit")

# 单群成员上限（绝对护栏；`bot_versions.config.limits.max_members` 留给 U7 生效）
MAX_GROUP_MEMBERS = 16

_PINNABLE_VERSION_STATUS = "published"

_COORDINATOR_ROLE = "coordinator"
_MEMBER_ROLE = "member"


@dataclass(frozen=True)
class GroupMemberView:
    """群成员视图（接口层直接映射，不返回运行配置）"""

    bot_id: str
    slug: str
    name: str
    avatar_url: Optional[str]
    bot_version_id: Optional[str]
    role: str
    member_status: str
    bot_status: str


@dataclass(frozen=True)
class GroupTurn:
    """一次被 @ 直呼的轮次目标"""

    bot_id: str
    bot_version_id: str
    bot_name: str
    message: str


def _role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


def _audit(actor: User, action: str, session_id: str, **extra) -> None:
    audit_logger.info(
        "bot_audit actor=%s role=%s action=%s session=%s extra=%s",
        actor.id, _role_value(actor), action, session_id, extra or {},
    )


def build_group_bot_router(
        members: Sequence[GroupMemberView],
        coordinator_bot_id: str,
) -> Callable[[str, Optional[str]], Optional[str]]:
    """构建群聊 Bot 路由器

    Args:
        members: 群成员视图列表
        coordinator_bot_id: 协调者 Bot ID

    Returns:
        BotRoleRouter: 路由器实例
    """
    candidates = [m for m in members if m.bot_id != coordinator_bot_id]
    mention_members = [
        MentionMember(bot_id=m.bot_id, slug=m.slug, name=m.name) for m in candidates
    ]

    def _route(instruction: str, role: Optional[str] = None) -> Optional[str]:
        explicit = (role or "").strip()
        if explicit:
            try:
                return resolve_mention(explicit, mention_members).bot_id
            except Exception:
                return None
        text = (instruction or "").strip().lower()
        if not text:
            return None
        hits = [
            member for member in mention_members
            if member.slug.lower() in text
            or ((member.name or "").strip().lower() and member.name.strip().lower() in text)
        ]
        # 仅唯一命中才路由，多个成员同时出现时交给协调者显式指定 role
        return hits[0].bot_id if len(hits) == 1 else None

    return _route


def build_group_persona_block(
        members: Sequence[GroupMemberView],
        coordinator: GroupMemberView,
) -> str:
    """构建群聊人格提示块

    Args:
        members: 群成员视图列表
        coordinator: 协调者成员视图

    Returns:
        str: 提示块文本
    """
    lines = [
        "<group_chat>",
        f"当前是多 Bot 群聊，你是协调者「{coordinator.name}」({coordinator.slug})。",
        "群成员：",
    ]
    for member in members:
        marker = "（你）" if member.bot_id == coordinator.bot_id else ""
        lines.append(f"- {member.name}（slug={member.slug}）{marker}")
    others = [m for m in members if m.bot_id != coordinator.bot_id]
    if others:
        lines.extend([
            "分派规则：",
            "1. 需要不同专业分工的独立子任务时，调用 delegate_workers，并在每个子任务的"
            " role 字段填写成员 slug，由该成员在自己的隔离会话中执行；",
            "2. 单个简单任务不要分派，直接自行完成；",
            "3. 汇报时必须逐项说明成员结果：成功的列出结论，失败的明确写出成员名与"
            "失败原因，并给出“部分完成”的总体结论，不得声称全部完成；",
            "4. 不要伪造成员发言，只汇总工具返回的真实结果。",
        ])
    lines.append("</group_chat>")
    return "\n".join(lines)


async def load_group_member_views(
        uow_factory,
        session_id: str,
) -> List[GroupMemberView]:
    """加载群聊成员视图

    Args:
        uow_factory: UoW 工厂
        session_id: 群聊会话 ID

    Returns:
        list: 成员视图列表
    """
    async with uow_factory() as uow:
        members = await uow.bot.list_session_members(session_id)
        return await BotGroupService._build_member_views(uow, members)


# ---------------------------------------------------------------------------
# U6 跨 Agent 共享上下文：session_events 只读投影
# 共享事实只存在于会话事件流中，按轮次投影进提示词，不写入任何 Bot 的私有记忆。
# ---------------------------------------------------------------------------
_SHARED_CONTEXT_MAX_MESSAGES = 12
_SHARED_CONTEXT_MAX_CHARS = 4000
_SHARED_CONTEXT_MESSAGE_MAX_CHARS = 600


def _project_shared_event(event: Dict) -> Optional[str]:
    """把一条会话事件投影为共享事实行（只接受已确认的对话消息）"""
    if not isinstance(event, dict) or event.get("type") != "message":
        return None
    if event.get("is_thinking") or event.get("is_heartbeat") or event.get("is_streaming"):
        return None
    if event.get("is_ask"):
        return None
    role = event.get("role")
    if role not in ("user", "assistant"):
        return None
    if role == "assistant" and not event.get("is_final"):
        return None
    # 失败/中断的成员结果不是“已确认事实”，不进入共享投影
    if event.get("bot_status") in ("failed", "canceled", "timed_out"):
        return None
    text = (event.get("message") or "").strip()
    if not text:
        return None
    if len(text) > _SHARED_CONTEXT_MESSAGE_MAX_CHARS:
        text = text[:_SHARED_CONTEXT_MESSAGE_MAX_CHARS] + "…"
    if role == "user":
        speaker = "用户"
    else:
        speaker = (event.get("bot_name") or "").strip() or "协调者"
    return f"[{speaker}] {text}"


def build_shared_context_block(
        events: Sequence[Dict],
        exclude_bot_id: Optional[str] = None,
) -> str:
    """从事件流构建群共享上下文块

    Args:
        events: 会话事件列表
        exclude_bot_id: 需要排除的 Bot ID

    Returns:
        str: 共享上下文文本
    """
    rows: List[str] = []
    for event in events:
        if exclude_bot_id and event.get("bot_id") == exclude_bot_id:
            continue
        line = _project_shared_event(event)
        if line:
            rows.append(line)
    if not rows:
        return ""
    rows = rows[-_SHARED_CONTEXT_MAX_MESSAGES:]
    # 从最近往前取，保证总量有界，同时保留最近的共享事实
    selected: List[str] = []
    total = 0
    for line in reversed(rows):
        if total + len(line) > _SHARED_CONTEXT_MAX_CHARS and selected:
            break
        selected.append(line)
        total += len(line)
    selected.reverse()
    return "\n".join([
        "<group_shared_context>",
        "以下内容来自本群会话已确认的共享消息（只读投影，不是你的私有记忆，"
        "也不要据此推断其他成员的私有记忆）：",
        *selected,
        "</group_shared_context>",
    ])


async def load_group_shared_context(
        uow_factory,
        session_id: str,
        exclude_bot_id: Optional[str] = None,
) -> str:
    """加载群聊共享上下文

    Args:
        uow_factory: UoW 工厂
        session_id: 群聊会话 ID
        exclude_bot_id: 需要排除的 Bot ID

    Returns:
        str: 共享上下文文本
    """
    try:
        async with uow_factory() as uow:
            events = await uow.session.get_recent_dialog_messages(
                session_id, limit=120,
            )
    except Exception as exc:
        logger.warning(f"group chat[{session_id}] shared context projection failed (treated as empty): {exc}")
        return ""
    return build_shared_context_block(events, exclude_bot_id=exclude_bot_id)


async def load_group_shared_context_for_session(
        uow_factory,
        session_id: str,
) -> str:
    """加载会话的群共享上下文

    Args:
        uow_factory: UoW 工厂
        session_id: 会话 ID

    Returns:
        str: 共享上下文文本
    """
    try:
        async with uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
    except Exception as exc:
        logger.warning(f"session[{session_id}] shared context check failed (treated as empty): {exc}")
        return ""
    if session is None or getattr(session, "bot_mode", None) != "group":
        return ""
    return await load_group_shared_context(uow_factory, session_id)


class BotGroupService:
    """群聊会话编排"""

    def __init__(
            self,
            uow_factory,
            session_service: Optional[SessionService] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._session_service = session_service

    # ==================== 群会话 ====================

    async def create_group(
            self,
            user: User,
            member_bot_ids: Sequence[str],
            coordinator_bot_id: Optional[str] = None,
            title: Optional[str] = None,
    ) -> Session:
        """创建 Bot 群聊

        Args:
            user: 当前用户
            member_bot_ids: 成员 Bot ID 列表
            coordinator_bot_id: 协调者 Bot ID
            title: 群聊标题
        """
        ordered = self._normalize_member_ids(member_bot_ids)
        if len(ordered) < 2:
            raise BadRequestError("A group chat requires at least 2 Bot members")
        if len(ordered) > MAX_GROUP_MEMBERS:
            raise BadRequestError(localized("A group chat supports at most {MAX_GROUP_MEMBERS} Bot members", MAX_GROUP_MEMBERS=MAX_GROUP_MEMBERS))

        coordinator_id = (coordinator_bot_id or ordered[0]).strip()
        if coordinator_id not in ordered:
            raise BadRequestError("The coordinator must be one of the group members")

        validated: Dict[str, Tuple[BotDescriptor, BotVersionSnapshot]] = {}
        async with self._uow_factory() as uow:
            for bot_id in ordered:
                validated[bot_id] = await self._load_usable_bot(uow, user, bot_id)

        coordinator, coordinator_version = validated[coordinator_id]
        session = await self._session_service.create_session(
            user_id=user.id,
            title=title or f"群聊：{coordinator.name} 等 {len(ordered)} 个 Bot",
            bot_id=coordinator.id,
            bot_version_id=coordinator_version.id,
            bot_mode="group",
            origin="user",
        )

        async with self._uow_factory() as uow:
            for bot_id in ordered:
                if bot_id == coordinator_id:
                    continue
                bot, version = validated[bot_id]
                await uow.bot.add_session_member(
                    session_id=session.id,
                    bot_id=bot.id,
                    bot_version_id=version.id,
                    role=_MEMBER_ROLE,
                    added_by=user.id,
                )
            await uow.commit()

        _audit(
            user, "group.create", session.id,
            coordinator=coordinator_id, members=ordered,
        )
        logger.info(
            "created group session: session=%s coordinator=%s members=%s",
            session.id, coordinator_id, ordered,
        )
        return session

    async def get_group(
            self,
            user: User,
            session_id: str,
    ) -> Tuple[Session, List[GroupMemberView]]:
        """读取 Bot 群聊

        Args:
            user: 当前用户
            session_id: 群聊会话 ID
        """
        async with self._uow_factory() as uow:
            session = await self._load_group_session(uow, user, session_id)
            members = await uow.bot.list_session_members(session_id)
            views = await self._build_member_views(uow, members)
        return session, views

    async def add_member(
            self,
            user: User,
            session_id: str,
            bot_id: str,
    ) -> List[GroupMemberView]:
        """向群聊添加成员

        Args:
            user: 当前用户
            session_id: 群聊会话 ID
            bot_id: Bot ID
        """
        target = (bot_id or "").strip()
        if not target:
            raise BadRequestError("bot_id cannot be empty")
        async with self._uow_factory() as uow:
            await self._load_group_session(uow, user, session_id)
            members = await uow.bot.list_session_members(session_id)
            if any(member.bot_id == target for member in members):
                return await self._build_member_views(uow, members)
            if len(members) >= MAX_GROUP_MEMBERS:
                raise BadRequestError(localized("A group chat supports at most {MAX_GROUP_MEMBERS} Bot members", MAX_GROUP_MEMBERS=MAX_GROUP_MEMBERS))
            bot, version = await self._load_usable_bot(uow, user, target)
            await uow.bot.add_session_member(
                session_id=session_id,
                bot_id=bot.id,
                bot_version_id=version.id,
                role=_MEMBER_ROLE,
                added_by=user.id,
            )
            await uow.commit()
            members = await uow.bot.list_session_members(session_id)
            views = await self._build_member_views(uow, members)
        _audit(user, "group.member_add", session_id, bot=target)
        return views

    async def remove_member(
            self,
            user: User,
            session_id: str,
            bot_id: str,
    ) -> List[GroupMemberView]:
        """从群聊移除成员

        Args:
            user: 当前用户
            session_id: 群聊会话 ID
            bot_id: Bot ID
        """
        target = (bot_id or "").strip()
        async with self._uow_factory() as uow:
            await self._load_group_session(uow, user, session_id)
            members = await uow.bot.list_session_members(session_id)
            member = next((m for m in members if m.bot_id == target), None)
            if member is None:
                raise NotFoundError("The Bot is not a member of this group")
            if member.role == _COORDINATOR_ROLE:
                raise BadRequestError("The coordinator cannot be removed from the group, please change the coordinator first")
            if len(members) <= 1:
                raise BadRequestError("A group chat must keep at least 1 Bot member")
            await uow.bot.remove_session_member(session_id, target)
            await uow.commit()
            members = await uow.bot.list_session_members(session_id)
            views = await self._build_member_views(uow, members)
        _audit(user, "group.member_remove", session_id, bot=target)
        return views

    # ==================== @ 直呼 ====================

    async def resolve_turn(
            self,
            user: User,
            session: Session,
            message: str,
    ) -> Optional[GroupTurn]:
        """解析本轮应由哪个群成员回复

        Args:
            user: 当前用户
            session: 群聊会话
            message: 本轮消息
        """
        if not message or not (message or "").strip():
            return None
        async with self._uow_factory() as uow:
            members = await uow.bot.list_session_members(session.id)
            if not members:
                return None
            bots: Dict[str, Optional[BotDescriptor]] = {}
            versions: Dict[str, Optional[BotVersionSnapshot]] = {}
            grants: Dict[str, List] = {}
            for member in members:
                bots[member.bot_id] = await uow.bot.get_any(member.bot_id)
                versions[member.bot_id] = (
                    await uow.bot.get_version(member.bot_version_id)
                    if member.bot_version_id else None
                )
                grants[member.bot_id] = await uow.bot.list_grants(member.bot_id)

        mention_members = [
            MentionMember(
                bot_id=member.bot_id,
                slug=(bots[member.bot_id].slug if bots[member.bot_id] else member.bot_id),
                name=(bots[member.bot_id].name if bots[member.bot_id] else ""),
            )
            for member in members
        ]

        try:
            hits = resolve_message_mentions(message, mention_members)
        except Exception as exc:
            self._raise_mention_error(exc, mention_members)

        if not hits:
            return None

        hit = hits[0]
        member = next(m for m in members if m.bot_id == hit.member.bot_id)
        bot = bots.get(member.bot_id)
        version = versions.get(member.bot_id)

        # 目标存在性与运行态显式校验（执行期与创建期同一口径）
        if bot is None:
            raise BadRequestError(
                localized("Bot \"{slug}\" has been deleted and cannot be mentioned in this group", slug=hit.member.slug)
            )
        if bot.transport is not BotTransport.LOCAL:
            raise BadRequestError(
                localized("Bot \"{name}\" is not a local Bot and cannot be mentioned in this group", name=bot.name)
            )
        if bot.status is not BotStatus.ACTIVE:
            raise BadRequestError(
                localized("Bot \"{name}\" is disabled and cannot be mentioned in this group", name=bot.name)
            )
        if version is None or version.status != _PINNABLE_VERSION_STATUS:
            raise BadRequestError(
                localized("The pinned version of Bot \"{name}\" has been revoked and it cannot be mentioned", name=bot.name)
            )
        if not can_use_bot(
                bot, user.id, _role_value(user), grants.get(bot.id) or [],
                is_admin=is_admin(user),
        ):
            raise BadRequestError(
                localized("You are not allowed to use Bot \"{name}\" and cannot mention it in this group", name=bot.name)
            )

        cleaned = strip_mentions(message, hit.member)
        return GroupTurn(
            bot_id=bot.id,
            bot_version_id=version.id,
            bot_name=bot.name,
            message=cleaned or "请介绍一下你自己以及你能提供的帮助。",
        )

    # ==================== 内部 ====================

    @staticmethod
    def _raise_mention_error(exc: Exception, members: Sequence[MentionMember]) -> None:
        """把解析异常转为用户可见的 400（含候选）"""
        reason = getattr(exc, "reason", "")
        token = getattr(exc, "token", "")
        if reason in ("not_found", "not_member"):
            raise BadRequestError(
                localized("The @-mentioned Bot \"{token}\" is not a member of this group; available members: {format_candidates}", token=token, format_candidates=format_candidates(members))
            ) from exc
        message = getattr(exc, "message", None) or str(exc)
        raise BadRequestError(message) from exc

    @staticmethod
    def _normalize_member_ids(raw: Sequence[str]) -> List[str]:
        """去空/去重并保持声明顺序"""
        result: List[str] = []
        for item in raw or []:
            bot_id = (item or "").strip()
            if bot_id and bot_id not in result:
                result.append(bot_id)
        return result

    @staticmethod
    async def _load_usable_bot(
            uow: IUnitOfWork,
            user: User,
            bot_id: str,
    ) -> Tuple[BotDescriptor, BotVersionSnapshot]:
        """加载并校验可加入群聊的本地 Bot（固定其 active 已发布版本）"""
        bot = await uow.bot.get_any(bot_id)
        if bot is None:
            raise NotFoundError(localized("Bot not found: {bot_id}", bot_id=bot_id))
        if bot.transport is not BotTransport.LOCAL:
            raise BadRequestError(localized("Bot \"{name}\" is not a local Bot and cannot join the group chat", name=bot.name))
        if bot.status is not BotStatus.ACTIVE:
            raise BadRequestError(localized("Bot \"{name}\" is not enabled and cannot join the group chat", name=bot.name))
        if not bot.active_version_id:
            raise BadRequestError(localized("Bot \"{name}\" has no published version and cannot join the group chat", name=bot.name))
        version = await uow.bot.get_version(bot.active_version_id)
        if version is None or version.status != _PINNABLE_VERSION_STATUS:
            raise BadRequestError(localized("The current version of Bot \"{name}\" is not published and it cannot join the group chat", name=bot.name))
        grants = await uow.bot.list_grants(bot.id)
        if not can_use_bot(
                bot, user.id, _role_value(user), grants, is_admin=is_admin(user),
        ):
            raise ForbiddenError(localized("You are not allowed to use Bot \"{name}\"", name=bot.name))
        return bot, version

    @staticmethod
    async def _load_group_session(
            uow: IUnitOfWork,
            user: User,
            session_id: str,
    ) -> Session:
        """加载群会话并校验归属（创建者或管理员）"""
        session = await uow.session.get_by_id(session_id)
        if session is None:
            raise NotFoundError("Session not found")
        if session.bot_mode != "group":
            raise BadRequestError("The session is not a group chat session")
        if not is_admin(user) and session.user_id != user.id:
            raise ForbiddenError("You cannot manage this group chat session")
        return session

    @staticmethod
    async def _build_member_views(
            uow: IUnitOfWork,
            members: Sequence[SessionBotMember],
    ) -> List[GroupMemberView]:
        """成员行 + Bot 投影 → 接口视图（Bot 被删除时显式标注）"""
        views: List[GroupMemberView] = []
        for member in members:
            bot = await uow.bot.get_any(member.bot_id)
            views.append(GroupMemberView(
                bot_id=member.bot_id,
                slug=bot.slug if bot else member.bot_id,
                name=bot.name if bot else "（Bot 已删除）",
                avatar_url=bot.avatar_url if bot else None,
                bot_version_id=member.bot_version_id,
                role=member.role,
                member_status=member.status,
                bot_status=bot.status.value if bot else "missing",
            ))
        return views
