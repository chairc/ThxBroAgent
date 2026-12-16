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

"""PostgreSQL implementation of account cleanup claiming and purging."""
import logging
import uuid
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.a2a.models.a2a_inbound import (
    A2AInboundClientModel,
    A2AInboundTaskModel,
)
from app.infrastructure.persistence.agents.models.tool_audit import ToolAuditLogModel
from app.infrastructure.persistence.automation.models.automation import (
    RoutineModel,
    ScheduledTaskModel,
    TaskExecutionModel,
    TemplateTaskModel,
)
from app.infrastructure.persistence.drive.models.drive import (
    DriveEntryModel,
    DriveFavoriteModel,
    DriveQuotaModel,
    DriveShareLinkModel,
    DriveShareModel,
    DriveUsageModel,
)
from app.infrastructure.persistence.files.models.file import FileModel
from app.infrastructure.persistence.identity.models.user import UserModel
from app.infrastructure.persistence.knowledge.models.knowledge import KnowledgeBaseModel
from app.infrastructure.persistence.memory.models.user_memory import UserMemoryModel
from app.infrastructure.persistence.projects.models.project import ProjectModel
from app.infrastructure.persistence.sessions.models.session import SessionModel
from app.infrastructure.persistence.sessions.models.session_event import SessionEventModel
from app.infrastructure.persistence.sessions.models.session_message_queue import (
    SessionMessageQueueModel,
)
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillModel,
    SkillUserStateModel,
    SkillVersionModel,
)
from app.infrastructure.persistence.skills.models.skill_usage import SkillUsageModel

logger = logging.getLogger(__name__)


class DBAccountCleanupRepository:
    """Claim due accounts and permanently remove personal rows."""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def claim_due_user(
        self, now: datetime, lease_seconds: int, max_attempts: int,
    ) -> Optional[str]:
        """Lease one due account with SKIP LOCKED so replicas never collide."""
        lease_cutoff = now - timedelta(seconds=lease_seconds)
        due_ids = (
            select(UserModel.id)
            .where(
                UserModel.deletion_due_at.is_not(None),
                UserModel.deletion_due_at <= now,
                UserModel.is_active.is_(False),
                UserModel.deletion_cleanup_attempts < max_attempts,
                or_(
                    UserModel.deletion_cleanup_claimed_at.is_(None),
                    UserModel.deletion_cleanup_claimed_at < lease_cutoff,
                ),
            )
            .order_by(UserModel.deletion_due_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        stmt = (
            update(UserModel)
            .where(UserModel.id.in_(due_ids))
            .values(
                deletion_cleanup_claimed_at=now,
                deletion_cleanup_attempts=UserModel.deletion_cleanup_attempts + 1,
            )
            .returning(UserModel.id)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def collect_file_assets(
        self, user_id: str, archived_ids: Optional[set[str]] = None,
    ) -> List[Tuple[str, str]]:
        """从当前及已删会话收集候选，只清理未被其他账号引用的文件"""
        result = await self._session.execute(
            select(SessionModel.files).where(SessionModel.user_id == user_id)
        )
        ids = set(archived_ids or ())
        for files in result.scalars().all():
            ids.update(str(f["id"]) for f in files or [] if isinstance(f, dict) and f.get("id"))
        # 文件库中的二进制对象不在会话快照里，按属主并入候选
        drive_ids = select(DriveEntryModel.file_id).where(
            DriveEntryModel.owner_id == user_id,
            DriveEntryModel.file_id.is_not(None),
        )

        # 必须由文件表解析真实对象键，不能用会话快照中的过期路径。
        file_ref = func.jsonb_build_object("id", FileModel.id)
        attachments = func.jsonb_build_array(file_ref)
        event_ref = func.jsonb_build_object("attachments", attachments)
        file_event = func.jsonb_build_object("file", file_ref)
        other_session = select(SessionModel.id).where(
            SessionModel.user_id.is_distinct_from(user_id),
            or_(
                SessionModel.files.contains(attachments),
                SessionModel.events.contains(func.jsonb_build_array(event_ref)),
                SessionModel.events.contains(func.jsonb_build_array(file_event)),
            ),
        )
        # 观察期存在两条读取路径。独立事件行仍可回放时，即使快照缺失也要保留附件。
        other_event = (
            select(SessionEventModel.id)
            .outerjoin(SessionModel, SessionModel.id == SessionEventModel.session_id)
            .where(
                SessionModel.user_id.is_distinct_from(user_id),
                or_(SessionEventModel.event.contains(event_ref), SessionEventModel.event.contains(file_event)),
            )
        )
        another_file = aliased(FileModel)
        same_key = select(another_file.id).where(
            another_file.id != FileModel.id,
            FileModel.key != "",
            another_file.key == FileModel.key,
        )
        stmt = select(FileModel.id, FileModel.key).where(
            or_(FileModel.id.in_(ids), FileModel.id.in_(drive_ids)),
            ~other_session.exists(), ~other_event.exists(), ~same_key.exists(),
        )
        for model, column in (
            (ScheduledTaskModel, ScheduledTaskModel.attachments),
            (TemplateTaskModel, TemplateTaskModel.attachments),
            (TaskExecutionModel, TaskExecutionModel.attachments_snapshot),
            (SessionMessageQueueModel, SessionMessageQueueModel.payload["attachment_ids"]),
        ):
            shared = select(model.id).where(
                model.user_id != user_id, column.contains(func.jsonb_build_array(FileModel.id)),
            )
            stmt = stmt.where(~shared.exists())
        return list((await self._session.execute(stmt)).all())

    async def purge_user(self, user_id: str, file_ids: List[str]) -> None:
        """Delete personal rows in dependency order, then the user row."""
        session_ids = select(SessionModel.id).where(SessionModel.user_id == user_id)
        inbound_client_ids = select(A2AInboundClientModel.id).where(
            A2AInboundClientModel.created_by == user_id,
        )

        # A2A 入站任务先于凭证删除（client_id 为 RESTRICT）
        await self._session.execute(
            delete(A2AInboundTaskModel).where(
                A2AInboundTaskModel.client_id.in_(inbound_client_ids),
            ),
        )
        await self._session.execute(
            delete(A2AInboundClientModel).where(A2AInboundClientModel.created_by == user_id),
        )

        # 会话事件/排队/会话本体
        await self._session.execute(
            delete(SessionEventModel).where(SessionEventModel.session_id.in_(session_ids)),
        )
        await self._session.execute(
            delete(SessionMessageQueueModel).where(SessionMessageQueueModel.user_id == user_id),
        )
        await self._session.execute(
            delete(SessionModel).where(SessionModel.user_id == user_id),
        )

        # 自动化与执行记录
        await self._session.execute(
            delete(TaskExecutionModel).where(TaskExecutionModel.user_id == user_id),
        )
        await self._session.execute(
            delete(ScheduledTaskModel).where(ScheduledTaskModel.user_id == user_id),
        )
        await self._session.execute(
            delete(RoutineModel).where(RoutineModel.user_id == user_id),
        )
        await self._session.execute(
            delete(TemplateTaskModel).where(TemplateTaskModel.user_id == user_id),
        )

        # 知识库（文档/分块级联删除）、项目、长期记忆
        await self._session.execute(
            delete(KnowledgeBaseModel).where(KnowledgeBaseModel.user_id == user_id),
        )

        # 文件库：本人节点级联清理正文/共享/外链/收藏，再清理本人对他人节点的共享、收藏与配额
        own_entries = select(DriveEntryModel.id).where(DriveEntryModel.owner_id == user_id)
        await self._session.execute(
            delete(DriveFavoriteModel).where(
                or_(
                    DriveFavoriteModel.user_id == user_id,
                    DriveFavoriteModel.entry_id.in_(own_entries),
                ),
            ),
        )
        await self._session.execute(
            delete(DriveShareModel).where(
                or_(
                    DriveShareModel.grantee_user_id == user_id,
                    DriveShareModel.created_by == user_id,
                    DriveShareModel.entry_id.in_(own_entries),
                ),
            ),
        )
        await self._session.execute(
            delete(DriveShareLinkModel).where(
                or_(
                    DriveShareLinkModel.created_by == user_id,
                    DriveShareLinkModel.entry_id.in_(own_entries),
                ),
            ),
        )
        await self._session.execute(
            delete(DriveEntryModel).where(DriveEntryModel.owner_id == user_id),
        )
        await self._session.execute(
            delete(DriveUsageModel).where(DriveUsageModel.user_id == user_id),
        )
        await self._session.execute(
            delete(DriveQuotaModel).where(DriveQuotaModel.user_id == user_id),
        )

        await self._session.execute(
            delete(ProjectModel).where(ProjectModel.user_id == user_id),
        )
        await self._session.execute(
            delete(UserMemoryModel).where(UserMemoryModel.user_id == user_id),
        )

        # 技能使用状态与个人技能去属主（技能本体保留为归档资产，属主改为不可逆占位符）
        await self._session.execute(
            delete(SkillUsageModel).where(SkillUsageModel.user_id == user_id),
        )
        await self._session.execute(
            delete(SkillUserStateModel).where(SkillUserStateModel.user_id == user_id),
        )
        await self._session.execute(
            update(SkillModel)
            .where(SkillModel.owner_user_id == user_id)
            .values(owner_user_id=f"deleted_{uuid.uuid4().hex}"),
        )
        await self._session.execute(
            update(SkillVersionModel)
            .where(SkillVersionModel.author_user_id == user_id)
            .values(author_user_id=""),
        )

        # 审计日志属于个人数据，随账户删除
        await self._session.execute(
            delete(ToolAuditLogModel).where(ToolAuditLogModel.user_id == user_id),
        )

        if file_ids:
            await self._session.execute(
                delete(FileModel).where(FileModel.id.in_(file_ids)),
            )

        # 用户行最后删除，级联清理联系人/第三方绑定/权限/API Key
        await self._session.execute(
            delete(UserModel).where(UserModel.id == user_id),
        )

    async def release_claim(self, user_id: str) -> None:
        """失败后保留一个租期的冷却时间，避免同批次立即重复领取"""
        await self._session.execute(
            update(UserModel)
            .where(UserModel.id == user_id)
            .values(deletion_cleanup_claimed_at=datetime.now()),
        )

    async def cancel_pending_messages(self, user_id: str) -> int:
        """Cancel queued/claimed messages for the frozen account."""
        result = await self._session.execute(
            update(SessionMessageQueueModel)
            .where(
                SessionMessageQueueModel.user_id == user_id,
                SessionMessageQueueModel.status.in_(("queued", "claimed")),
            )
            .values(status="canceled", finished_at=datetime.now(), updated_at=datetime.now()),
        )
        return result.rowcount or 0
