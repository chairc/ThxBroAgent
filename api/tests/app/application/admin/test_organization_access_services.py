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

"""组织 / 角色 / 权限 / 订阅应用服务测试（内存假 UoW）。"""
import pytest

from app.application.admin.services.access_admin_service import AccessAdminService
from app.application.admin.services.organization_admin_service import OrganizationAdminService
from app.application.admin.services.subscription_admin_service import SubscriptionAdminService
from app.application.errors.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.domain.identity.models.permission import Permission
from app.domain.identity.models.role import Role, UserRoleAssignment, UserRoleGrant
from app.domain.identity.models.user import User, UserRole
from app.domain.subscription.models.plan import Plan, SubscriptionStatus


class FakeUserRepository:
    """用户仓储：按 ID 查询、按平台身份计数与授权版本递增"""

    def __init__(self, users) -> None:
        self.users = {user.id: user for user in users}
        self.bumped = []

    async def get_by_id(self, user_id):
        """按 ID 查询用户"""
        return self.users.get(user_id)

    async def list_by_role(self, role):
        """按平台身份（users.role）查询用户"""
        return [user for user in self.users.values() if user.role.value == role]

    async def get_all_paginated(
        self, offset, limit, role=None, search=None, exact=None, **kwargs,
    ):
        """分页查询用户（支持角色、关键词模糊与用户名/手机号精确过滤）"""
        values = list(self.users.values())
        if role:
            values = [user for user in values if user.role.value == role]
        if search:
            keyword = search.lower()
            values = [
                user for user in values
                if keyword in user.username.lower()
                or keyword in user.phone.lower()
                or keyword in (user.display_name or "").lower()
            ]
        if exact:
            values = [
                user for user in values
                if user.username == exact or user.phone == exact
            ]
        return values[offset:offset + limit], len(values)

    async def bump_authz_version(self, user_ids):
        """记录授权快照版本递增的目标用户"""
        self.bumped.extend(user_ids)


class FakeOrganizationRepository:
    """组织仓储（内存）"""

    def __init__(self) -> None:
        self.orgs = {}
        self.members = []

    async def save(self, organization):
        """保存组织"""
        self.orgs[organization.id] = organization

    async def get_by_id(self, org_id):
        """按 ID 查询组织"""
        return self.orgs.get(org_id)

    async def get_by_slug(self, slug):
        """按 slug 查询组织"""
        return next((org for org in self.orgs.values() if org.slug == slug), None)

    async def delete(self, org_id):
        """删除组织（内存假实现同步移除成员，模拟数据库级联）"""
        existed = self.orgs.pop(org_id, None) is not None
        if existed:
            self.members = [member for member in self.members if member.org_id != org_id]
        return existed

    async def list_paginated(self, offset, limit, search=None, status=None):
        """分页查询组织"""
        values = list(self.orgs.values())
        return values[offset:offset + limit], len(values)

    async def list_by_user(self, user_id):
        """查询用户所属组织"""
        org_ids = {member.org_id for member in self.members if member.user_id == user_id}
        return [org for org_id, org in self.orgs.items() if org_id in org_ids]

    async def list_members(self, org_id):
        """查询组织成员"""
        return [member for member in self.members if member.org_id == org_id]

    async def get_member(self, org_id, user_id):
        """查询单个成员关系"""
        return next(
            (member for member in self.members
             if member.org_id == org_id and member.user_id == user_id),
            None,
        )

    async def add_member(self, member):
        """新增成员关系"""
        self.members.append(member)

    async def remove_member(self, org_id, user_id):
        """移除成员关系"""
        self.members = [
            member for member in self.members
            if not (member.org_id == org_id and member.user_id == user_id)
        ]

    async def count_members(self, org_id):
        """统计组织成员数"""
        return len([member for member in self.members if member.org_id == org_id])

    async def count_members_by_org_ids(self, org_ids):
        """批量统计组织成员数"""
        return {
            org_id: len([member for member in self.members if member.org_id == org_id])
            for org_id in org_ids
        }

    async def count_members_by_user_ids(self, user_ids):
        """批量统计用户所属组织数"""
        return {
            user_id: len([member for member in self.members if member.user_id == user_id])
            for user_id in user_ids
        }

    async def count_by_status(self, status):
        """按状态统计组织数"""
        return len([org for org in self.orgs.values() if org.status.value == status])


class FakeAccessControlRepository:
    """角色与权限仓储（内存）"""

    def __init__(self, permissions=None, roles=None) -> None:
        self.permissions = list(permissions or [])
        self.roles = {role.id: role for role in (roles or [])}
        self.grants = []

    async def list_permissions(self):
        """查询全部权限码"""
        return sorted(self.permissions, key=lambda item: (item.category, item.code))

    async def list_roles(self, org_id, include_system=True):
        """查询组织角色"""
        values = [
            role for role in self.roles.values()
            if role.scope == "organization"
        ]
        if org_id is None:
            values = [role for role in values if role.org_id is None]
        elif include_system:
            values = [role for role in values if role.org_id in (org_id, None)]
        else:
            values = [role for role in values if role.org_id == org_id]
        return sorted(values, key=lambda role: (not role.is_system, role.key))

    async def list_platform_roles(self):
        """查询平台身份角色"""
        values = [role for role in self.roles.values() if role.scope == "platform"]
        return sorted(values, key=lambda role: role.key)

    async def get_role(self, role_id):
        """按 ID 查询角色"""
        return self.roles.get(role_id)

    async def save_role(self, role):
        """保存角色"""
        self.roles[role.id] = role

    async def delete_role(self, role_id):
        """删除角色"""
        self.roles.pop(role_id, None)

    async def set_user_roles(self, user_id, org_id, role_ids, granted_by=None):
        """全量覆盖用户角色授予"""
        self.grants = [
            grant for grant in self.grants
            if not (grant[0] == user_id and grant[2] == org_id)
        ]
        for role_id in role_ids:
            self.grants.append((user_id, role_id, org_id))

    async def list_user_assignments(self, user_id):
        """查询用户角色授予"""
        return [
            UserRoleAssignment(role=self.roles[role_id], org_id=org_id)
            for grant_user, role_id, org_id in self.grants
            if grant_user == user_id
        ]

    async def list_grants_by_org(self, org_id):
        """查询组织内角色授予"""
        return [
            UserRoleGrant(user_id=user_id, role_id=role_id, org_id=grant_org)
            for user_id, role_id, grant_org in self.grants
            if grant_org == org_id
        ]

    async def list_permission_codes_for_user(self, user_id):
        """查询用户权限码"""
        codes = set()
        for grant_user, role_id, _org_id in self.grants:
            if grant_user == user_id and role_id in self.roles:
                codes.update(self.roles[role_id].permission_codes)
        return sorted(codes)

    async def count_role_assignments(self, role_id):
        """统计角色被授予次数"""
        return len([grant for grant in self.grants if grant[1] == role_id])

    async def list_role_holder_ids(self, role_id):
        """查询持有指定角色的用户 ID"""
        return sorted({grant[0] for grant in self.grants if grant[1] == role_id})

    async def list_assigned_role_ids(self, user_id, org_id):
        """查询作用域内已授予角色"""
        return [
            role_id for grant_user, role_id, grant_org in self.grants
            if grant_user == user_id and grant_org == org_id
        ]


class FakeSubscriptionRepository:
    """订阅仓储（内存）"""

    def __init__(self, plans=None) -> None:
        self.plans = {plan.key: plan for plan in (plans or [])}
        self.subscriptions = []

    async def list_plans(self):
        """查询全部计划"""
        return sorted(self.plans.values(), key=lambda plan: plan.rank)

    async def get_plan(self, plan_key):
        """按 key 查询计划"""
        return self.plans.get(plan_key)

    async def get_default_plan(self):
        """查询默认计划"""
        return next((plan for plan in self.plans.values() if plan.is_default), None)

    async def save_plan(self, plan):
        """保存计划"""
        self.plans[plan.key] = plan

    async def get_active_subscription(self, subject_type, subject_id):
        """查询生效订阅"""
        return next(
            (subscription for subscription in self.subscriptions
             if subscription.subject_type.value == subject_type
             and subscription.subject_id == subject_id
             and subscription.status is SubscriptionStatus.ACTIVE),
            None,
        )

    async def list_active_plan_keys(self, subject_type, subject_ids):
        """批量查询生效计划"""
        return {
            subscription.subject_id: subscription.plan_key
            for subscription in self.subscriptions
            if subscription.subject_type.value == subject_type
            and subscription.subject_id in subject_ids
            and subscription.status is SubscriptionStatus.ACTIVE
        }

    async def save_subscription(self, subscription):
        """保存订阅"""
        for existing in self.subscriptions:
            if (
                existing.subject_type is subscription.subject_type
                and existing.subject_id == subscription.subject_id
                and existing.status is SubscriptionStatus.ACTIVE
            ):
                existing.status = SubscriptionStatus.CANCELED
        self.subscriptions.append(subscription)

    async def delete_by_subject(self, subject_type, subject_id):
        """删除主体全部订阅"""
        self.subscriptions = [
            subscription for subscription in self.subscriptions
            if not (
                subscription.subject_type.value == subject_type
                and subscription.subject_id == subject_id
            )
        ]


class FakeUow:
    """内存工作单元"""

    def __init__(self, users=None, permissions=None, roles=None, plans=None) -> None:
        self.user = FakeUserRepository(users or [])
        self.organization = FakeOrganizationRepository()
        self.access_control = FakeAccessControlRepository(permissions, roles)
        self.subscription = FakeSubscriptionRepository(plans)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def commit(self):
        """提交（内存实现无需处理）"""

    async def rollback(self):
        """回滚（内存实现无需处理）"""


def _permissions():
    """内置权限码样本"""
    return [
        Permission(code="org.read", resource="org", action="read", category="organization"),
        Permission(code="org.member.remove", resource="org", action="member.remove", category="organization"),
        Permission(code="library.read", resource="library", action="read", category="library"),
        Permission(code="admin.users.write", resource="admin.users", action="write", category="admin"),
    ]


def _system_roles():
    """系统内置角色样本"""
    return [
        Role(
            id="role-owner", key="owner", name="Owner", is_system=True,
            permission_codes=["org.read", "org.member.remove"],
        ),
        Role(
            id="role-viewer", key="viewer", name="Viewer", is_system=True,
            permission_codes=["org.read"],
        ),
    ]


def _plans():
    """计划样本"""
    return [
        Plan(key="free", name="Free", rank=0, is_default=True, entitlements={"storage.bytes": 1}),
        Plan(key="pro", name="Pro", rank=10, entitlements={"storage.bytes": 2}),
    ]


def _platform_roles():
    """平台身份角色样本（key 与 users.role 对应）"""
    return [
        Role(
            id="role-platform-user", key="user", name="Member",
            scope="platform", is_system=True,
        ),
        Role(
            id="role-platform-super_admin", key="super_admin", name="Super Admin",
            scope="platform", is_system=True,
        ),
    ]


def _users():
    """用户样本（普通用户 + 超管）"""
    return [
        User(id="u1", username="alice", phone="", role=UserRole.USER),
        User(id="u2", username="root", phone="", role=UserRole.SUPER_ADMIN),
        User(id="u3", username="bob", phone="", role=UserRole.USER),
    ]


def _uow():
    """构造带默认样本的假 UoW"""
    return FakeUow(users=_users(), permissions=_permissions(), roles=_system_roles(), plans=_plans())


def _org_service(uow):
    return OrganizationAdminService(lambda: uow, None)


def _access_service(uow):
    return AccessAdminService(lambda: uow, None)


@pytest.mark.asyncio
async def test_create_organization_adds_owner_member_and_role():
    """新建组织自动加入属主并授予 owner 角色"""
    uow = _uow()

    item = await _org_service(uow).create_organization(
        slug="design", name="Design Center", owner_user_id="u1",
    )

    assert item.slug == "design"
    assert item.member_count == 1
    assert [member.user_id for member in uow.organization.members] == ["u1"]
    assert uow.access_control.grants == [("u1", "role-owner", item.org_id)]
    assert uow.user.bumped == ["u1"]


@pytest.mark.asyncio
async def test_create_organization_rejects_duplicate_slug_and_missing_owner():
    """重复 slug 与不存在的属主都会被拒绝"""
    uow = _uow()
    service = _org_service(uow)
    await service.create_organization(slug="design", name="Design", owner_user_id="u1")

    with pytest.raises(ConflictError):
        await service.create_organization(slug="design", name="Other", owner_user_id="u1")
    with pytest.raises(BadRequestError):
        await service.create_organization(slug="other", name="Other", owner_user_id="ghost")


@pytest.mark.asyncio
async def test_add_member_rejects_duplicate_membership():
    """同一用户不能重复加入同一组织"""
    uow = _uow()
    item = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    with pytest.raises(ConflictError):
        await _org_service(uow).add_member(item.org_id, "u1", ["role-viewer"])


@pytest.mark.asyncio
async def test_search_candidates_filters_by_exact_username_or_phone():
    """候选用户支持用户名或手机号精确匹配，关键词模糊搜索语义保持不变"""
    uow = _uow()
    uow.user.users["u3"].phone = "13800138000"
    uow.user.users["u4"] = User(
        id="u4", username="dave", phone="13800138009", role=UserRole.USER,
    )
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    operator = User(id="pa", username="pa", role=UserRole.ADMIN)

    by_phone, _ = await _org_service(uow).search_candidates(
        org.org_id, operator, exact=" 13800138000 ",
    )
    assert [item.user_id for item in by_phone] == ["u3"]

    by_username, _ = await _org_service(uow).search_candidates(
        org.org_id, operator, exact="bob",
    )
    assert [item.user_id for item in by_username] == ["u3"]

    partial, _ = await _org_service(uow).search_candidates(
        org.org_id, operator, exact="1380013",
    )
    assert partial == []

    fuzzy, _ = await _org_service(uow).search_candidates(
        org.org_id, operator, search="1380013",
    )
    assert {item.user_id for item in fuzzy} == {"u3", "u4"}


@pytest.mark.asyncio
async def test_delete_organization_clears_org_subscription_and_bumps_members():
    """超管删除组织：组织与订阅被清理，成员授权版本递增"""
    uow = _uow()
    service = _org_service(uow)
    item = await service.create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    await service.add_member(item.org_id, "u3", ["role-viewer"])
    await service.assign_subscription(item.org_id, "pro")
    uow.user.bumped.clear()

    await service.delete_organization(item.org_id, User(id="root2", username="root2", role=UserRole.SUPER_ADMIN))

    assert item.org_id not in uow.organization.orgs
    assert uow.organization.members == []
    assert uow.subscription.subscriptions == []
    assert sorted(uow.user.bumped) == ["u1", "u3"]


@pytest.mark.asyncio
async def test_delete_organization_requires_super_admin():
    """删除组织仅超管可调用；组织不存在时 404"""
    uow = _uow()
    service = _org_service(uow)
    item = await service.create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    with pytest.raises(ForbiddenError):
        await service.delete_organization(
            item.org_id, User(id="pa", username="pa", role=UserRole.ADMIN),
        )
    with pytest.raises(NotFoundError):
        await service.delete_organization(
            "org-missing", User(id="root2", username="root2", role=UserRole.SUPER_ADMIN),
        )
    assert item.org_id in uow.organization.orgs


@pytest.mark.asyncio
async def test_update_organization_changes_slug_name_and_description():
    """更新组织可改标识、名称与描述；标识与自身相同不触发冲突"""
    uow = _uow()
    service = _org_service(uow)
    item = await service.create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    operator = User(id="root2", username="root2", role=UserRole.SUPER_ADMIN)

    updated = await service.update_organization(
        item.org_id,
        slug="design-center",
        name="Design Center",
        description="Updated",
        operator=operator,
    )

    assert updated.slug == "design-center"
    assert updated.name == "Design Center"
    assert updated.description == "Updated"

    same_slug = await service.update_organization(
        item.org_id, slug="design-center", operator=operator,
    )
    assert same_slug.slug == "design-center"


@pytest.mark.asyncio
async def test_update_organization_rejects_taken_or_invalid_slug():
    """标识被其他组织占用或格式非法时拒绝更新"""
    uow = _uow()
    service = _org_service(uow)
    await service.create_organization(slug="design", name="Design", owner_user_id="u1")
    other = await service.create_organization(slug="other", name="Other", owner_user_id="u3")
    operator = User(id="root2", username="root2", role=UserRole.SUPER_ADMIN)

    with pytest.raises(ConflictError):
        await service.update_organization(other.org_id, slug="design", operator=operator)
    with pytest.raises(BadRequestError):
        await service.update_organization(other.org_id, slug="Bad Slug!", operator=operator)


@pytest.mark.asyncio
async def test_remove_member_rejects_owner_and_revokes_roles():
    """属主不可移除；普通成员移除后角色被撤销"""
    uow = _uow()
    item = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    await _org_service(uow).add_member(item.org_id, "u3", ["role-viewer"])

    with pytest.raises(BadRequestError):
        await _org_service(uow).remove_member(item.org_id, "u1")

    await _org_service(uow).remove_member(item.org_id, "u3")

    assert [member.user_id for member in uow.organization.members] == ["u1"]
    assert uow.access_control.grants == [("u1", "role-owner", item.org_id)]
    assert "u3" in uow.user.bumped


@pytest.mark.asyncio
async def test_system_roles_are_read_only():
    """系统内置角色不可更新或删除"""
    uow = _uow()
    with pytest.raises(BadRequestError):
        await _access_service(uow).update_role("role-owner", name="Renamed")
    with pytest.raises(BadRequestError):
        await _access_service(uow).delete_role("role-owner")


@pytest.mark.asyncio
async def test_role_in_use_cannot_be_deleted():
    """仍被授予的组织角色不可删除"""
    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    role = await _access_service(uow).create_role(
        org_id=org.org_id, key="reviewer", name="Reviewer",
        permission_codes=["org.read"],
    )
    await _access_service(uow).set_user_roles("u1", org.org_id, ["role-owner", role.role_id])

    with pytest.raises(ConflictError):
        await _access_service(uow).delete_role(role.role_id)


@pytest.mark.asyncio
async def test_require_organization_access_allows_platform_admin_readonly():
    """平台管理员跨组织只读查看：免成员关系与组织权限码（写仍被接口层拒绝）"""
    from app.application.admin.base import require_organization_access

    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    viewer = User(id="pa", username="pa", role=UserRole.ADMIN)

    result = await require_organization_access(uow, viewer, org.org_id, "org.read")

    assert result.id == org.org_id


@pytest.mark.asyncio
async def test_role_permission_change_bumps_holder_versions():
    """角色权限变更递增持有者授权快照版本，旧缓存键自然失效"""
    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    role = await _access_service(uow).create_role(
        org_id=org.org_id, key="reviewer", name="Reviewer",
        permission_codes=["org.read"],
    )
    await _access_service(uow).set_user_roles("u1", org.org_id, [role.role_id])
    uow.user.bumped.clear()

    await _access_service(uow).update_role(
        role.role_id,
        permission_codes=["org.read", "org.member.remove"],
        org_id=org.org_id,
    )

    assert uow.user.bumped == ["u1"]


@pytest.mark.asyncio
async def test_effective_access_keeps_permissions_and_entitlements_separate():
    """计划权益不进入权限码；组织订阅优先于默认计划"""
    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1", plan_key="pro",
    )

    access = await _access_service(uow).get_effective_access("u1", org.org_id)

    assert access.permissions == ["org.member.remove", "org.read"]
    assert "storage.bytes" not in access.permissions
    assert access.entitlements.plan_key == "pro"
    assert access.entitlements.plan_name == "Pro"
    assert access.entitlements.source == "org"
    assert access.entitlements.values["storage.bytes"] == 2
    assert access.entitlements.exempt is False


@pytest.mark.asyncio
async def test_effective_access_marks_super_admin_and_admin_as_plan_exempt():
    """超级管理员与平台管理员的有效权益标记豁免套餐约束"""
    uow = FakeUow(
        users=[
            *_users(),
            User(id="a1", username="ops", phone="", role=UserRole.ADMIN),
        ],
        permissions=_permissions(),
        roles=_system_roles(),
        plans=_plans(),
    )

    super_access = await _access_service(uow).get_effective_access("u2")
    admin_access = await _access_service(uow).get_effective_access("a1")
    user_access = await _access_service(uow).get_effective_access("u1")

    assert super_access.entitlements.exempt is True
    assert admin_access.entitlements.exempt is True
    assert user_access.entitlements.exempt is False


@pytest.mark.asyncio
async def test_effective_access_preview_filters_org_asset_codes_by_platform_ceiling():
    """有效访问全量预览不包含平台 user 角色未启用的组织历史 asset 授权"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(
                code="asset.task.read", resource="asset.task",
                action="read", category="asset",
            ),
            Permission(
                code="asset.task.write", resource="asset.task",
                action="write", category="asset",
            ),
        ],
        roles=[
            *_system_roles(),
            Role(
                id="role-platform-user", key="user", name="Member",
                scope="platform", is_system=True,
                permission_codes=["asset.task.read"],
            ),
            Role(
                id="role-org-assets", key="org-assets", name="Org Assets",
                org_id="org-1",
                permission_codes=["org.read", "asset.task.read", "asset.task.write"],
            ),
        ],
    )
    uow.access_control.grants = [("u1", "role-org-assets", "org-1")]

    access = await _access_service(uow).get_effective_access("u1")

    assert access.permissions == ["asset.task.read", "org.read"]


@pytest.mark.asyncio
async def test_super_admin_effective_access_includes_all_codes():
    """超级管理员的有效权限为全量权限码"""
    uow = _uow()

    access = await _access_service(uow).get_effective_access("u2")

    assert access.permissions == sorted(item.code for item in _permissions())


@pytest.mark.asyncio
async def test_granting_org_roles_requires_membership():
    """非成员不能被授予组织内角色"""
    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    with pytest.raises(BadRequestError):
        await _access_service(uow).set_user_roles("u2", org.org_id, ["role-viewer"])


@pytest.mark.asyncio
async def test_plan_entitlement_rejects_non_scalar_values():
    """权益值必须是标量，避免把结构塞进配额"""
    uow = _uow()

    with pytest.raises(BadRequestError):
        await SubscriptionAdminService(lambda: uow, None).update_plan(
            "pro", entitlements={"storage.bytes": [1, 2]},
        )


@pytest.mark.asyncio
async def test_platform_roles_are_listed_separately_from_organization_roles():
    """平台身份角色与组织角色分源；平台角色按 users.role 统计人数"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[*_system_roles(), *_platform_roles()],
    )
    service = _access_service(uow)

    platform_items = await service.list_roles(scope="platform")
    org_items = await service.list_roles(None)

    assert [item.key for item in platform_items] == ["super_admin", "user"]
    assert all(item.scope == "platform" for item in platform_items)
    assert [item.assignment_count for item in platform_items] == [1, 2]
    assert [item.key for item in org_items] == ["owner", "viewer"]
    assert all(item.scope == "organization" for item in org_items)


@pytest.mark.asyncio
async def test_platform_role_permissions_are_editable_except_super_admin():
    """平台角色可分配权限；超级管理员恒为全部权限，不可修改；平台角色不可删除"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[*_system_roles(), *_platform_roles()],
    )
    service = _access_service(uow)

    renamed = await service.update_role("role-platform-user", name="Member Plus")
    updated = await service.update_role("role-platform-user", permission_codes=["admin.users.write"])

    assert renamed.name == "Member Plus"
    assert updated.permission_codes == ["admin.users.write"]
    assert uow.access_control.roles["role-platform-user"].permission_codes == ["admin.users.write"]

    with pytest.raises(BadRequestError):
        await service.update_role("role-platform-user", permission_codes=["org.read"])
    with pytest.raises(BadRequestError):
        await service.update_role("role-platform-super_admin", permission_codes=["admin.users.write"])
    with pytest.raises(BadRequestError):
        await service.delete_role("role-platform-user")


@pytest.mark.asyncio
async def test_effective_access_includes_platform_role_permissions():
    """平台角色勾选的权限计入有效访问（超管仍为全量权限）"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[*_system_roles(), *_platform_roles()],
    )
    service = _access_service(uow)
    await service.update_role("role-platform-user", permission_codes=["admin.users.write"])

    access = await service.get_effective_access("u1")

    assert access.permissions == ["admin.users.write"]


@pytest.mark.asyncio
async def test_platform_admin_manages_platform_roles_within_own_codes():
    """持 admin.roles.write 的平台管理员可管理平台角色，但不得授予自身没有的权限码"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            Permission(code="admin.roles.write", resource="admin.roles", action="write", category="admin"),
            Permission(code="admin.roles.read", resource="admin.roles", action="read", category="admin"),
            Permission(code="admin.permissions.read", resource="admin.permissions", action="read", category="admin"),
            Permission(code="admin.users.write", resource="admin.users", action="write", category="admin"),
        ],
        roles=[
            Role(
                id="role-platform-admin", key="admin", name="Platform Admin",
                scope="platform", is_system=True,
                permission_codes=["admin.roles.write", "admin.roles.read", "admin.permissions.read"],
            ),
            Role(
                id="role-platform-super_admin", key="super_admin", name="Super Admin",
                scope="platform", is_system=True,
            ),
        ],
    )
    operator = User(id="pa", username="pa", role=UserRole.ADMIN)
    service = _access_service(uow)

    created = await service.create_role(
        org_id=None, key="auditor", name="Auditor",
        permission_codes=["admin.permissions.read"], operator=operator,
    )
    assert created.permission_codes == ["admin.permissions.read"]

    with pytest.raises(ForbiddenError):
        await service.create_role(
            org_id=None, key="elevated", name="Elevated",
            permission_codes=["admin.users.write"], operator=operator,
        )

    updated = await service.update_role(
        created.role_id, permission_codes=["admin.roles.read"], operator=operator,
    )
    assert updated.permission_codes == ["admin.roles.read"]

    with pytest.raises(ForbiddenError):
        await service.update_role(
            created.role_id, permission_codes=["admin.users.write"], operator=operator,
        )

    with pytest.raises(ForbiddenError):
        await service.update_role(
            "role-platform-super_admin", name="Renamed", operator=operator,
        )

    await service.delete_role(created.role_id, operator=operator)
    assert created.role_id not in uow.access_control.roles


@pytest.mark.asyncio
async def test_platform_and_org_role_endpoints_keep_scope_isolation():
    """平台角色端点不操作组织角色，组织角色端点不操作平台角色"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            Permission(code="admin.roles.write", resource="admin.roles", action="write", category="admin"),
            Permission(code="org.read", resource="org", action="read", category="organization"),
        ],
        roles=[
            Role(
                id="role-platform-admin", key="admin", name="Platform Admin",
                scope="platform", is_system=True,
                permission_codes=["admin.roles.write"],
            ),
            Role(
                id="role-org-custom", key="custom", name="Custom",
                org_id="org-1", permission_codes=["org.read"],
            ),
        ],
    )
    operator = User(id="pa", username="pa", role=UserRole.ADMIN)
    service = _access_service(uow)

    with pytest.raises(ForbiddenError):
        await service.update_role("role-org-custom", name="Renamed", operator=operator)
    with pytest.raises(ForbiddenError):
        await service.delete_role("role-org-custom", operator=operator)

    org_operator = User(id="u1", username="alice", role=UserRole.USER)
    with pytest.raises(NotFoundError):
        await service.update_role("role-platform-admin", name="Renamed", org_id="org-1", operator=org_operator)
    with pytest.raises(NotFoundError):
        await service.delete_role("role-platform-admin", org_id="org-1", operator=org_operator)


@pytest.mark.asyncio
async def test_platform_custom_role_crud():
    """平台自定义角色可创建、改名与删除；删除后不可再查询"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[*_system_roles(), *_platform_roles()],
    )
    service = _access_service(uow)

    role = await service.create_role(
        org_id=None, key="auditor", name="Auditor",
        permission_codes=["admin.users.write"],
    )

    assert role.scope == "platform"
    assert role.permission_codes == ["admin.users.write"]
    assert any(item.key == "auditor" for item in uow.access_control.roles.values())

    renamed = await service.update_role(role.role_id, name="Auditor Plus")
    assert renamed.name == "Auditor Plus"

    await service.delete_role(role.role_id)
    assert role.role_id not in uow.access_control.roles


@pytest.mark.asyncio
async def test_builtin_platform_roles_cannot_be_granted():
    """平台内置三角色与用户类型绑定，不可作为额外角色授予"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[*_system_roles(), *_platform_roles()],
    )

    with pytest.raises(BadRequestError):
        await _access_service(uow).set_user_roles("u1", None, ["role-platform-user"])


@pytest.mark.asyncio
async def test_org_admin_cannot_grant_permissions_they_do_not_own():
    """组织管理员不能授予超出自身有效权限的角色"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[
            Role(
                id="role-org-admin", key="admin", name="Admin", is_system=True,
                permission_codes=["org.read", "org.member.invite"],
            ),
            Role(
                id="role-privileged", key="privileged", name="Privileged",
                permission_codes=["admin.users.write"],
            ),
        ],
    )
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    uow.access_control.grants = [
        ("u1", "role-org-admin", org.org_id),
    ]

    with pytest.raises(Exception) as error:
        await _org_service(uow).add_member(
            org.org_id, "u3", ["role-privileged"], operator=uow.user.users["u1"],
        )
    assert error.value.__class__.__name__ == "ForbiddenError"


@pytest.mark.asyncio
async def test_only_standard_users_can_join_organization():
    """平台管理员/超管不能作为组织成员被加入"""
    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    with pytest.raises(BadRequestError):
        await _org_service(uow).add_member(org.org_id, "u2", ["role-viewer"])


@pytest.mark.asyncio
async def test_non_member_cannot_list_org_members():
    """非组织成员无法读取组织成员"""
    uow = _uow()
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    with pytest.raises(Exception) as error:
        await _org_service(uow).list_members(
            org.org_id, operator=uow.user.users["u3"],
        )
    assert error.value.__class__.__name__ == "ForbiddenError"


@pytest.mark.asyncio
async def test_organization_permission_catalog_excludes_platform_codes():
    """组织权限目录只返回组织面与业务能力码"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(
                code="page.admin.users", resource="page.admin.users",
                action="view", category="page",
            ),
            Permission(
                code="page.organization.members", resource="page.organization.members",
                action="view", category="page",
            ),
            Permission(
                code="asset.mcp.read", resource="asset.mcp",
                action="read", category="asset",
            ),
            Permission(
                code="asset.task.write", resource="asset.task",
                action="write", category="asset",
            ),
        ],
        roles=[
            *_system_roles(),
            Role(
                id="role-platform-user", key="user", name="Member",
                scope="platform", is_system=True,
                permission_codes=["asset.mcp.read"],
            ),
        ],
    )
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    response = await _access_service(uow).list_organization_permissions(
        org.org_id, uow.user.users["u1"],
    )
    codes = {item.code for item in response.permissions}

    assert "org.read" in codes
    assert "page.organization.members" in codes
    assert "asset.mcp.read" in codes
    assert "asset.task.write" not in codes
    assert "library.read" not in codes
    assert not [code for code in codes if code.startswith(("admin.", "page.admin."))]


@pytest.mark.asyncio
async def test_organization_role_permission_catalog_is_platform_readable():
    """平台组织角色权限目录仅返回组织可配置码，不要求指定组织"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(
                code="admin.permissions.org.read", resource="admin.permissions.org",
                action="read", category="admin",
            ),
            Permission(
                code="page.organization.members", resource="page.organization.members",
                action="view", category="page",
            ),
            Permission(
                code="asset.mcp.read", resource="asset.mcp",
                action="read", category="asset",
            ),
        ],
        roles=[
            *_system_roles(),
            Role(
                id="role-platform-user", key="user", name="Member",
                scope="platform", is_system=True,
                permission_codes=["asset.mcp.read"],
            ),
        ],
    )

    response = await _access_service(uow).list_organization_role_permissions()
    codes = {item.code for item in response.permissions}

    assert codes == {
        "org.read",
        "org.member.remove",
        "page.organization.members",
        "asset.mcp.read",
    }
    assert response.categories.get("organization")


@pytest.mark.asyncio
async def test_organization_asset_codes_limited_by_platform_user_role():
    """平台 user 角色未启用的 asset 码：组织角色不可授予且列表不展示历史配置"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(
                code="asset.mcp.read", resource="asset.mcp",
                action="read", category="asset",
            ),
            Permission(
                code="asset.task.write", resource="asset.task",
                action="write", category="asset",
            ),
        ],
        roles=[
            *_system_roles(),
            Role(
                id="role-platform-user", key="user", name="Member",
                scope="platform", is_system=True,
                permission_codes=["asset.mcp.read"],
            ),
            Role(
                id="role-org-stale", key="stale", name="Stale", org_id="org-1",
                permission_codes=["org.read", "asset.mcp.read", "asset.task.write"],
            ),
        ],
    )
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    uow.access_control.roles["role-org-stale"].org_id = org.org_id
    service = _access_service(uow)

    with pytest.raises(BadRequestError):
        await service.create_role(
            org_id=org.org_id, key="reviewer", name="Reviewer",
            permission_codes=["asset.task.write"],
        )
    created = await service.create_role(
        org_id=org.org_id, key="reviewer", name="Reviewer",
        permission_codes=["asset.mcp.read", "org.read"],
    )
    assert created.permission_codes == ["asset.mcp.read", "org.read"]

    roles = await service.list_roles(org.org_id)
    stale = next(item for item in roles if item.role_id == "role-org-stale")
    assert stale.permission_codes == ["org.read", "asset.mcp.read"]

    with pytest.raises(BadRequestError):
        await service.update_role(
            "role-org-stale", permission_codes=["asset.task.write"],
            org_id=org.org_id,
        )


@pytest.mark.asyncio
async def test_organization_role_rejects_platform_permission_codes():
    """组织角色不允许持有平台管理面权限码"""
    uow = FakeUow(users=_users(), permissions=_permissions(), roles=_system_roles())
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )

    with pytest.raises(BadRequestError):
        await _access_service(uow).create_role(
            org_id=org.org_id,
            key="auditor",
            name="Auditor",
            permission_codes=["admin.users.write"],
        )
    with pytest.raises(BadRequestError):
        await _access_service(uow).create_role(
            org_id=org.org_id,
            key="billing",
            name="Billing",
            permission_codes=["library.read"],
        )
    with pytest.raises(BadRequestError):
        await _access_service(uow).create_role(
            org_id=None,
            key="platform-org-code",
            name="Platform Org Code",
            permission_codes=["org.read"],
        )


@pytest.mark.asyncio
async def test_platform_role_accepts_billing_plan_manage():
    """平台角色可配置 billing.plan.manage，组织角色仍不可配置"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(
                code="billing.plan.manage", resource="billing.plan",
                action="manage", category="billing",
            ),
        ],
        roles=[*_system_roles(), *_platform_roles()],
    )
    service = _access_service(uow)

    created = await service.create_role(
        org_id=None, key="billing", name="Billing",
        permission_codes=["billing.plan.manage"],
    )
    assert created.permission_codes == ["billing.plan.manage"]

    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    with pytest.raises(BadRequestError):
        await service.create_role(
            org_id=org.org_id, key="org-billing", name="Org Billing",
            permission_codes=["billing.plan.manage"],
        )


@pytest.mark.asyncio
async def test_platform_permission_item_carries_surface():
    """平台权限目录为每个码标注作用面"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            Permission(code="admin.users.write", resource="admin.users", action="write", category="admin"),
            Permission(code="org.read", resource="org", action="read", category="organization"),
            Permission(code="library.read", resource="library", action="read", category="library"),
        ],
        roles=_system_roles(),
    )

    response = await _access_service(uow).list_permissions()
    surfaces = {item.code: item.surface for item in response.permissions}

    assert surfaces["admin.users.write"] == "admin"
    assert surfaces["org.read"] == "organization"
    assert surfaces["library.read"] == "business"


@pytest.mark.asyncio
async def test_update_role_missing_role_or_cross_org_role_raises_not_found():
    """更新不存在的角色或跨组织角色返回 NotFound"""
    uow = _uow()
    service = _access_service(uow)
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    created = await service.create_role(
        org_id=org.org_id, key="auditor", name="Auditor",
        permission_codes=["org.read"],
    )

    with pytest.raises(NotFoundError):
        await service.update_role("missing-role", name="X")

    with pytest.raises(NotFoundError):
        await service.update_role(
            created.role_id, name="Renamed", org_id="other-org",
        )


@pytest.mark.asyncio
async def test_super_admin_role_rename_allowed_only_for_super_admin():
    """仅超管可修改超管角色名称；超管角色权限码始终不可修改"""
    uow = FakeUow(
        users=_users(),
        permissions=_permissions(),
        roles=[*_system_roles(), *_platform_roles()],
    )
    service = _access_service(uow)
    admin_operator = User(id="pa", username="pa", role=UserRole.ADMIN)
    super_operator = next(user for user in _users() if user.role is UserRole.SUPER_ADMIN)

    with pytest.raises(ForbiddenError):
        await service.update_role(
            "role-platform-super_admin", name="Renamed", operator=admin_operator,
        )

    renamed = await service.update_role(
        "role-platform-super_admin", name="Root", operator=super_operator,
    )
    assert renamed.name == "Root"

    with pytest.raises(BadRequestError):
        await service.update_role(
            "role-platform-super_admin",
            permission_codes=["admin.users.write"],
            operator=super_operator,
        )


@pytest.mark.asyncio
async def test_update_org_role_permission_codes_must_be_subset_of_operator():
    """组织角色更新权限码不得超出操作者自身拥有的权限子集"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(code="org.role.manage", resource="org", action="role.manage", category="organization"),
            Permission(code="org.billing", resource="org", action="billing", category="organization"),
        ],
        roles=[
            Role(
                id="role-owner", key="owner", name="Owner", is_system=True,
                permission_codes=["org.read", "org.member.remove", "org.role.manage"],
            ),
            Role(
                id="role-viewer", key="viewer", name="Viewer", is_system=True,
                permission_codes=["org.read"],
            ),
        ],
        plans=_plans(),
    )
    service = _access_service(uow)
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    created = await service.create_role(
        org_id=org.org_id, key="auditor", name="Auditor",
        permission_codes=["org.read"],
    )
    operator = uow.user.users["u1"]

    with pytest.raises(ForbiddenError):
        await service.update_role(
            created.role_id,
            permission_codes=["org.billing"],
            org_id=org.org_id,
            operator=operator,
        )

    updated = await service.update_role(
        created.role_id,
        permission_codes=["org.read", "org.member.remove"],
        org_id=org.org_id,
        operator=operator,
    )
    assert updated.permission_codes == sorted(["org.read", "org.member.remove"])


@pytest.mark.asyncio
async def test_effective_access_missing_user_or_org_raises_not_found():
    """有效访问预览对缺失用户或缺失组织返回 NotFound"""
    uow = _uow()
    service = _access_service(uow)

    with pytest.raises(NotFoundError):
        await service.get_effective_access("ghost")

    with pytest.raises(NotFoundError):
        await service.get_effective_access("u1", "missing-org")


@pytest.mark.asyncio
async def test_effective_access_org_scope_merges_platform_and_org_roles():
    """组织作用域有效权限并入平台非特权码与目标组织角色码，平台特权码被过滤"""
    uow = FakeUow(
        users=_users(),
        permissions=[
            *_permissions(),
            Permission(code="admin.roles.read", resource="admin.roles", action="read", category="admin"),
        ],
        roles=[
            *_system_roles(),
            Role(
                id="role-platform-user", key="user", name="Member",
                scope="platform", is_system=True,
                permission_codes=["library.read", "admin.roles.read"],
            ),
            Role(
                id="role-platform-super_admin", key="super_admin", name="Super Admin",
                scope="platform", is_system=True,
            ),
            Role(
                id="role-org-custom", key="custom", name="Custom",
                org_id="org-1", permission_codes=["org.read"],
            ),
        ],
        plans=_plans(),
    )
    org = await _org_service(uow).create_organization(
        slug="design", name="Design", owner_user_id="u1",
    )
    uow.access_control.roles["role-org-custom"] = uow.access_control.roles["role-org-custom"].model_copy(
        update={"org_id": org.org_id},
    )
    uow.access_control.grants.append(("u1", "role-org-custom", org.org_id))

    access = await _access_service(uow).get_effective_access("u1", org.org_id)

    assert "org.read" in access.permissions
    assert "library.read" in access.permissions
    assert "admin.roles.read" not in access.permissions
    assert "admin.users.write" not in access.permissions
    assert any(item.role_id == "role-org-custom" for item in access.roles)
