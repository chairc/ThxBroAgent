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

"""组织 / RBAC / 订阅链路集成测试（需真实 PostgreSQL）。

覆盖三个真实数据库才暴露的行为：
1. 新建组织时父行（organizations）必须先于成员行（organization_members）落库；
2. 新建角色时角色行必须先于角色权限行落库；
3. 组织订阅在有效访问中优先，且计划权益不进入权限码集合。

运行方式见同目录 README.md；未设置 `TEST_POSTGRES_URL` 时跳过。
用例使用带随机后缀的标识，结束后按外键顺序显式清理，不污染数据库。
"""
import os
import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.application.admin.services.access_admin_service import AccessAdminService
from app.application.admin.services.organization_admin_service import OrganizationAdminService
from app.domain.identity.models.user import User, UserRole
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.identity.models.organization import (
    OrganizationMemberModel,
    OrganizationModel,
)
from app.infrastructure.persistence.identity.models.permission import PermissionModel
from app.infrastructure.persistence.identity.models.role import (
    RoleModel,
    RolePermissionModel,
    UserRoleModel,
)
from app.infrastructure.persistence.identity.models.user import UserModel
from app.infrastructure.persistence.subscription.models.plan import (
    PlanEntitlementModel,
    PlanModel,
    SubscriptionModel,
)
from app.infrastructure.persistence.uow import DBUnitOfWork

_URL_ENV = "TEST_POSTGRES_URL"

_TABLES = [
    UserModel.__table__,
    OrganizationModel.__table__,
    OrganizationMemberModel.__table__,
    PermissionModel.__table__,
    RoleModel.__table__,
    RolePermissionModel.__table__,
    UserRoleModel.__table__,
    PlanModel.__table__,
    PlanEntitlementModel.__table__,
    SubscriptionModel.__table__,
]


def _dsn() -> str:
    """读取集成测试数据库连接串"""
    dsn = os.getenv(_URL_ENV, "").strip()
    if not dsn:
        pytest.skip(f"未设置 {_URL_ENV}，跳过需要真实 PostgreSQL 的集成用例（见 README.md）")
    return dsn


async def _cleanup(session: AsyncSession, suffix: str) -> None:
    """按外键顺序清理本用例写入的数据"""
    await session.execute(delete(UserRoleModel).where(UserRoleModel.user_id == f"it-user-{suffix}"))
    role_ids = (
        await session.execute(
            select(RoleModel.id).where(RoleModel.key == f"it-role-{suffix}"),
        )
    ).scalars().all()
    if role_ids:
        await session.execute(
            delete(RolePermissionModel).where(RolePermissionModel.role_id.in_(role_ids)),
        )
    await session.execute(delete(RoleModel).where(RoleModel.key == f"it-role-{suffix}"))
    await session.execute(
        delete(OrganizationMemberModel).where(
            OrganizationMemberModel.user_id == f"it-user-{suffix}",
        )
    )
    await session.execute(
        delete(SubscriptionModel).where(SubscriptionModel.plan_key == f"it-pro-{suffix}"),
    )
    await session.execute(delete(OrganizationModel).where(OrganizationModel.slug == f"it-org-{suffix}"))
    await session.execute(
        delete(PlanEntitlementModel).where(PlanEntitlementModel.plan_key == f"it-pro-{suffix}"),
    )
    await session.execute(delete(PlanModel).where(PlanModel.key == f"it-pro-{suffix}"))
    await session.execute(
        delete(PermissionModel).where(PermissionModel.code == f"it.perm.{suffix}"),
    )
    await session.execute(delete(UserModel).where(UserModel.id == f"it-user-{suffix}"))
    await session.commit()


@pytest.mark.asyncio
async def test_organization_rbac_and_subscription_flow():
    """组织创建、角色授予与组织订阅解析在真实数据库上的完整链路"""
    suffix = uuid.uuid4().hex[:8]
    user_id = f"it-user-{suffix}"
    permission_code = f"it.perm.{suffix}"
    plan_key = f"it-pro-{suffix}"

    engine = create_async_engine(_dsn(), poolclass=NullPool)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    def uow_factory() -> DBUnitOfWork:
        return DBUnitOfWork(session_factory)

    try:
        async with engine.begin() as conn:
            await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=_TABLES))

        # 预置权限码与计划（角色与订阅的外键前置）
        async with session_factory() as session:
            session.add(PermissionModel(
                code=permission_code, resource="it", action="test",
                category="organization", name="Integration permission",
            ))
            session.add(PlanModel(key=plan_key, name="IT Pro", rank=1))
            await session.flush()
            session.add(PlanEntitlementModel(
                plan_key=plan_key, entitlement_key="storage.bytes",
                value_type="int", value_json=123,
            ))
            await session.commit()

        async with uow_factory() as uow:
            await uow.user.save(User(
                id=user_id, username=f"it_{suffix}", phone="",
                hashed_password="x", role=UserRole.USER,
            ))

        # 1) 建组织：父行先落库，成员行才能引用（回归点）
        org = await OrganizationAdminService(uow_factory, None).create_organization(
            slug=f"it-org-{suffix}", name="IT Org", owner_user_id=user_id,
        )
        assert org.member_count == 1

        members = await OrganizationAdminService(uow_factory, None).list_members(org.org_id)
        assert [member.user_id for member in members] == [user_id]

        # 2) 建角色：角色行先于角色权限行落库（回归点）
        access = AccessAdminService(uow_factory, None)
        role = await access.create_role(
            org_id=org.org_id,
            key=f"it-role-{suffix}",
            name="IT Role",
            permission_codes=[permission_code],
        )
        assert role.permission_codes == [permission_code]

        # 3) 组织订阅优先，权益不进入权限码
        await OrganizationAdminService(uow_factory, None).assign_subscription(org.org_id, plan_key)
        await access.set_user_roles(user_id, org.org_id, [role.role_id])

        effective = await access.get_effective_access(user_id, org.org_id)
        assert effective.permissions == [permission_code]
        assert effective.entitlements.plan_key == plan_key
        assert effective.entitlements.source == "org"
        assert effective.entitlements.values["storage.bytes"] == 123
    finally:
        # 断言失败也清理，避免残留数据影响后续运行
        try:
            async with session_factory() as session:
                await _cleanup(session, suffix)
        except Exception:  # noqa: BLE001 - 清理失败不覆盖原始断言错误
            pass
        await engine.dispose()
