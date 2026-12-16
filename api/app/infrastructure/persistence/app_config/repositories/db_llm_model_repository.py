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

"""模型目录与用量 PostgreSQL 仓库实现。

模型清单的密钥在仓储边界加解密（密文落库，业务层只处理明文）；
用量以 `INSERT ... ON CONFLICT DO UPDATE` 原子累加，审计按天保留。
"""
import logging
from datetime import date, datetime
from typing import Dict, List, Literal, Optional, Sequence, Tuple

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelCallAudit,
    ModelCallStatus,
    ModelHealthStatus,
    ModelScope,
    ModelUsageRow,
    ModelUsageSnapshot,
    build_api_key_hint,
    to_vision_state_value,
)
from app.infrastructure.persistence.app_config.models.llm_model import (
    LLMCallAuditModel,
    LLMModelModel,
    LLMUsageDailyModel,
)
from app.infrastructure.persistence.identity.models.user import UserModel
from app.infrastructure.security.credential_cipher import (
    CredentialDecryptionError,
    decrypt_secret_value,
    encrypt_secret_value,
)

logger = logging.getLogger(__name__)


class DBLLMModelRepository:
    """基于 PostgreSQL 的模型清单仓库"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    @staticmethod
    def _to_domain(row: LLMModelModel) -> LLMModel:
        """ORM 转领域模型，解密失败的密钥置空并告警

        Args:
            row: ORM 行
        """
        api_key = ""
        if row.api_key_cipher:
            try:
                api_key = str(decrypt_secret_value(row.api_key_cipher))
            except CredentialDecryptionError as e:
                logger.error("llm model api key decrypt failed: id=%s err=%s", row.id, e)
        return row.to_domain(api_key)

    async def _get_row(self, model_id: str) -> Optional[LLMModelModel]:
        """按主键读取 ORM 行

        Args:
            model_id: 模型 ID
        """
        stmt = select(LLMModelModel).where(LLMModelModel.id == model_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    def _order_clause():
        """统一排序：默认优先、再按创建时间"""
        return (
            LLMModelModel.is_default.desc(),
            LLMModelModel.created_at.asc(),
        )

    async def list_all(self) -> List[LLMModel]:
        """查询全部模型（官方在前，个人在后）"""
        stmt = select(LLMModelModel).order_by(
            LLMModelModel.scope.asc(), *self._order_clause(),
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_domain(row) for row in rows]

    async def list_by_scope(
            self, scope: ModelScope, owner_user_id: Optional[str] = None,
    ) -> List[LLMModel]:
        """按归属范围查询模型

        Args:
            scope: 归属范围
            owner_user_id: 个人模型所有者（None=全部个人模型）
        """
        stmt = select(LLMModelModel).where(LLMModelModel.scope == scope.value)
        if scope is ModelScope.PERSONAL and owner_user_id is not None:
            stmt = stmt.where(LLMModelModel.owner_user_id == owner_user_id)
        stmt = stmt.order_by(*self._order_clause())
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_domain(row) for row in rows]

    async def list_enabled_official(self) -> List[LLMModel]:
        """查询全部启用的官方模型"""
        stmt = (
            select(LLMModelModel)
            .where(LLMModelModel.scope == ModelScope.OFFICIAL.value)
            .where(LLMModelModel.enabled.is_(True))
            .order_by(*self._order_clause())
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_domain(row) for row in rows]

    async def list_available_for_user(self, user_id: str) -> List[LLMModel]:
        """查询用户可用模型（启用的官方模型 + 本人启用的个人模型）

        Args:
            user_id: 用户 ID
        """
        official = await self.list_enabled_official()
        stmt = (
            select(LLMModelModel)
            .where(LLMModelModel.scope == ModelScope.PERSONAL.value)
            .where(LLMModelModel.owner_user_id == user_id)
            .where(LLMModelModel.enabled.is_(True))
            .order_by(*self._order_clause())
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return official + [self._to_domain(row) for row in rows]

    async def get(self, model_id: str) -> Optional[LLMModel]:
        """按主键查询模型

        Args:
            model_id: 模型 ID
        """
        row = await self._get_row(model_id)
        return self._to_domain(row) if row else None

    async def get_by_display_name(
            self, display_name: str, scope: ModelScope,
            owner_user_id: Optional[str] = None,
    ) -> Optional[LLMModel]:
        """按展示名称查询模型

        Args:
            display_name: 展示名称
            scope: 归属范围
            owner_user_id: 个人模型所有者
        """
        stmt = (
            select(LLMModelModel)
            .where(LLMModelModel.display_name == display_name)
            .where(LLMModelModel.scope == scope.value)
        )
        if scope is ModelScope.PERSONAL:
            stmt = stmt.where(LLMModelModel.owner_user_id == owner_user_id)
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def count_by_owner(self, owner_user_id: str) -> int:
        """统计用户个人模型数量

        Args:
            owner_user_id: 用户 ID
        """
        stmt = (
            select(func.count())
            .select_from(LLMModelModel)
            .where(LLMModelModel.scope == ModelScope.PERSONAL.value)
            .where(LLMModelModel.owner_user_id == owner_user_id)
        )
        return int((await self._session.execute(stmt)).scalar_one())

    async def create(self, model: LLMModel) -> None:
        """新建模型（密钥加密落库）

        Args:
            model: 领域模型
        """
        cipher = str(encrypt_secret_value(model.api_key)) if model.api_key.strip() else None
        row = LLMModelModel.from_domain(model, cipher)
        row.api_key_hint = model.api_key_hint or build_api_key_hint(model.api_key)
        self._session.add(row)
        await self._session.flush()

    async def update(self, model: LLMModel) -> None:
        """更新模型（密钥为空表示保持原值）

        Args:
            model: 领域模型
        """
        row = await self._get_row(model.id)
        if row is None:
            raise ValueError(f"模型不存在: {model.id}")
        row.display_name = model.display_name
        row.provider = model.provider.value
        row.base_url = model.base_url
        row.model_name = model.model_name
        row.context_window = model.context_window
        row.max_output_tokens = model.max_output_tokens
        row.supports_vision = to_vision_state_value(model.supports_vision)
        row.supports_tools = model.supports_tools
        row.supports_thinking = model.supports_thinking
        row.enabled = model.enabled
        row.daily_request_limit = model.daily_request_limit
        row.daily_token_limit = model.daily_token_limit
        row.params = dict(model.params or {})
        if model.api_key.strip():
            row.api_key_cipher = str(encrypt_secret_value(model.api_key))
            row.api_key_hint = build_api_key_hint(model.api_key)
        row.updated_at = datetime.now()
        await self._session.flush()

    async def delete(self, model_id: str) -> None:
        """删除模型

        Args:
            model_id: 模型 ID
        """
        row = await self._get_row(model_id)
        if row is not None:
            await self._session.delete(row)
            await self._session.flush()

    async def set_default(self, model_id: str) -> None:
        """设为同 scope/owner 内默认（自动清除其他默认）

        先清空同范围默认再置位，避免部分唯一索引在语句中间态冲突。

        Args:
            model_id: 模型 ID
        """
        row = await self._get_row(model_id)
        if row is None:
            raise ValueError(f"模型不存在: {model_id}")
        owner_filter = (
            LLMModelModel.owner_user_id.is_(None)
            if row.owner_user_id is None
            else LLMModelModel.owner_user_id == row.owner_user_id
        )
        await self._session.execute(
            update(LLMModelModel)
            .where(LLMModelModel.scope == row.scope)
            .where(owner_filter)
            .values(is_default=False)
            .execution_options(synchronize_session=False)
        )
        await self._session.execute(
            update(LLMModelModel)
            .where(LLMModelModel.id == model_id)
            .values(is_default=True, updated_at=datetime.now())
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()

    async def set_enabled(self, model_id: str, enabled: bool) -> None:
        """启停模型

        Args:
            model_id: 模型 ID
            enabled: 是否启用
        """
        await self._session.execute(
            update(LLMModelModel)
            .where(LLMModelModel.id == model_id)
            .values(enabled=enabled, updated_at=datetime.now())
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()

    async def update_health(
            self, model_id: str, status: ModelHealthStatus,
            checked_at: datetime, error: Optional[str],
    ) -> None:
        """回写健康巡检状态

        Args:
            model_id: 模型 ID
            status: 健康状态
            checked_at: 巡检时间
            error: 失败原因
        """
        await self._session.execute(
            update(LLMModelModel)
            .where(LLMModelModel.id == model_id)
            .values(
                health_status=status.value,
                health_checked_at=checked_at,
                health_error=(error or "")[:512] or None,
            )
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()


class DBLLMUsageRepository:
    """基于 PostgreSQL 的用量与审计仓库"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._session = db_session

    async def get_snapshot(
            self, user_id: str, model_id: str, usage_date: date,
    ) -> ModelUsageSnapshot:
        """读取单用户单模型当日用量

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            usage_date: 用量日期
        """
        stmt = (
            select(LLMUsageDailyModel)
            .where(LLMUsageDailyModel.user_id == user_id)
            .where(LLMUsageDailyModel.model_id == model_id)
            .where(LLMUsageDailyModel.usage_date == usage_date)
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            return ModelUsageSnapshot()
        return ModelUsageSnapshot(
            request_count=row.request_count,
            prompt_tokens=row.prompt_tokens,
            completion_tokens=row.completion_tokens,
        )

    async def list_snapshots(
            self, user_id: str, usage_date: date, model_ids: Sequence[str],
    ) -> Dict[str, ModelUsageSnapshot]:
        """批量读取当日用量（键为模型 ID）

        Args:
            user_id: 用户 ID
            usage_date: 用量日期
            model_ids: 模型 ID 列表
        """
        ids = list(model_ids)
        if not ids:
            return {}
        stmt = (
            select(LLMUsageDailyModel)
            .where(LLMUsageDailyModel.user_id == user_id)
            .where(LLMUsageDailyModel.usage_date == usage_date)
            .where(LLMUsageDailyModel.model_id.in_(ids))
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return {
            row.model_id: ModelUsageSnapshot(
                request_count=row.request_count,
                prompt_tokens=row.prompt_tokens,
                completion_tokens=row.completion_tokens,
            )
            for row in rows
        }

    async def add_usage(
            self, user_id: str, model_id: str, usage_date: date,
            request_count: int, prompt_tokens: int, completion_tokens: int,
    ) -> None:
        """原子累加当日用量

        Args:
            user_id: 用户 ID
            model_id: 模型 ID
            usage_date: 用量日期
            request_count: 请求次数增量
            prompt_tokens: 输入 token 增量
            completion_tokens: 输出 token 增量
        """
        stmt = pg_insert(LLMUsageDailyModel).values(
            user_id=user_id,
            model_id=model_id,
            usage_date=usage_date,
            request_count=request_count,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[
                LLMUsageDailyModel.user_id,
                LLMUsageDailyModel.model_id,
                LLMUsageDailyModel.usage_date,
            ],
            set_={
                "request_count": LLMUsageDailyModel.request_count + stmt.excluded.request_count,
                "prompt_tokens": LLMUsageDailyModel.prompt_tokens + stmt.excluded.prompt_tokens,
                "completion_tokens": (
                    LLMUsageDailyModel.completion_tokens + stmt.excluded.completion_tokens
                ),
                "updated_at": func.now(),
            },
        )
        await self._session.execute(stmt)
        await self._session.flush()

    async def aggregate(
            self, from_date: date, to_date: date,
            group_by: Literal["model", "user", "day"],
    ) -> List[ModelUsageRow]:
        """按模型/用户/天聚合用量

        Args:
            from_date: 起始日期（含）
            to_date: 结束日期（含）
            group_by: 分组维度
        """
        total_tokens = (
            func.coalesce(func.sum(LLMUsageDailyModel.prompt_tokens), 0)
            + func.coalesce(func.sum(LLMUsageDailyModel.completion_tokens), 0)
        )
        base_filters = (
            LLMUsageDailyModel.usage_date >= from_date,
            LLMUsageDailyModel.usage_date <= to_date,
        )
        if group_by == "day":
            stmt = (
                select(
                    LLMUsageDailyModel.usage_date,
                    func.coalesce(func.sum(LLMUsageDailyModel.request_count), 0),
                    func.coalesce(func.sum(LLMUsageDailyModel.prompt_tokens), 0),
                    func.coalesce(func.sum(LLMUsageDailyModel.completion_tokens), 0),
                )
                .where(*base_filters)
                .group_by(LLMUsageDailyModel.usage_date)
                .order_by(LLMUsageDailyModel.usage_date.asc())
            )
            rows = (await self._session.execute(stmt)).all()
            return [
                ModelUsageRow(
                    key=row[0].isoformat(),
                    label=row[0].isoformat(),
                    request_count=int(row[1]),
                    prompt_tokens=int(row[2]),
                    completion_tokens=int(row[3]),
                )
                for row in rows
            ]
        if group_by == "user":
            user_label = func.coalesce(UserModel.display_name, UserModel.username, UserModel.id)
            stmt = (
                select(
                    LLMUsageDailyModel.user_id,
                    user_label,
                    func.coalesce(func.sum(LLMUsageDailyModel.request_count), 0),
                    func.coalesce(func.sum(LLMUsageDailyModel.prompt_tokens), 0),
                    func.coalesce(func.sum(LLMUsageDailyModel.completion_tokens), 0),
                )
                .join(UserModel, UserModel.id == LLMUsageDailyModel.user_id, isouter=True)
                .where(*base_filters)
                .group_by(LLMUsageDailyModel.user_id, user_label)
                .order_by(total_tokens.desc())
            )
            rows = (await self._session.execute(stmt)).all()
            return [
                ModelUsageRow(
                    key=row[0],
                    label=row[1] or row[0],
                    request_count=int(row[2]),
                    prompt_tokens=int(row[3]),
                    completion_tokens=int(row[4]),
                )
                for row in rows
            ]
        stmt = (
            select(
                LLMUsageDailyModel.model_id,
                func.coalesce(LLMModelModel.display_name, LLMUsageDailyModel.model_id),
                func.coalesce(func.sum(LLMUsageDailyModel.request_count), 0),
                func.coalesce(func.sum(LLMUsageDailyModel.prompt_tokens), 0),
                func.coalesce(func.sum(LLMUsageDailyModel.completion_tokens), 0),
            )
            .join(LLMModelModel, LLMModelModel.id == LLMUsageDailyModel.model_id, isouter=True)
            .where(*base_filters)
            .group_by(LLMUsageDailyModel.model_id, LLMModelModel.display_name)
            .order_by(total_tokens.desc())
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            ModelUsageRow(
                key=row[0],
                label=row[1] or row[0],
                request_count=int(row[2]),
                prompt_tokens=int(row[3]),
                completion_tokens=int(row[4]),
            )
            for row in rows
        ]

    async def add_audit(self, entry: ModelCallAudit) -> None:
        """写入调用审计

        Args:
            entry: 审计条目
        """
        self._session.add(LLMCallAuditModel(
            user_id=entry.user_id,
            model_id=entry.model_id,
            model_name=entry.model_name,
            scope=entry.scope.value,
            session_id=entry.session_id,
            request_count=entry.request_count,
            prompt_tokens=entry.prompt_tokens,
            completion_tokens=entry.completion_tokens,
            latency_ms=entry.latency_ms,
            status=entry.status.value,
            error_code=entry.error_code,
            created_at=entry.created_at or datetime.now(),
        ))
        await self._session.flush()

    async def list_audit(
            self, from_dt: Optional[datetime], to_dt: Optional[datetime],
            model_id: Optional[str], user_id: Optional[str],
            offset: int, limit: int,
    ) -> Tuple[List[ModelCallAudit], int]:
        """分页查询调用审计

        Args:
            from_dt: 起始时间
            to_dt: 结束时间
            model_id: 模型 ID 过滤
            user_id: 用户 ID 过滤
            offset: 偏移量
            limit: 返回数量上限
        """
        filters = []
        if from_dt is not None:
            filters.append(LLMCallAuditModel.created_at >= from_dt)
        if to_dt is not None:
            filters.append(LLMCallAuditModel.created_at <= to_dt)
        if model_id:
            filters.append(LLMCallAuditModel.model_id == model_id)
        if user_id:
            filters.append(LLMCallAuditModel.user_id == user_id)
        count_stmt = select(func.count()).select_from(LLMCallAuditModel).where(*filters)
        total = int((await self._session.execute(count_stmt)).scalar_one())
        stmt = (
            select(LLMCallAuditModel)
            .where(*filters)
            .order_by(LLMCallAuditModel.created_at.desc(), LLMCallAuditModel.id.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return ([_audit_to_domain(row) for row in rows], total)

    async def cleanup_audit(self, before: datetime) -> int:
        """删除指定时间之前的审计

        Args:
            before: 截止时间
        """
        result = await self._session.execute(
            delete(LLMCallAuditModel).where(LLMCallAuditModel.created_at < before)
        )
        await self._session.flush()
        return int(result.rowcount or 0)


def _audit_to_domain(row: LLMCallAuditModel) -> ModelCallAudit:
    """审计 ORM 行转领域模型

    Args:
        row: ORM 行
    """
    return ModelCallAudit(
        id=row.id,
        user_id=row.user_id,
        model_id=row.model_id,
        model_name=row.model_name,
        scope=ModelScope(row.scope),
        session_id=row.session_id,
        request_count=row.request_count,
        prompt_tokens=row.prompt_tokens,
        completion_tokens=row.completion_tokens,
        latency_ms=row.latency_ms,
        status=ModelCallStatus(row.status),
        error_code=row.error_code,
        created_at=row.created_at,
    )
