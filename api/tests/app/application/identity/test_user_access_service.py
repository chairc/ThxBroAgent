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

"""用户访问摘要服务测试（内存假 UoW）。"""
import pytest

from app.application.errors.exceptions import BadRequestError
from app.application.identity.access.service import UserAccessService
from app.domain.identity.models.organization import (
    Organization,
    OrganizationMember,
    OrganizationMemberStatus,
)
from app.domain.identity.models.permission import Permission
from app.domain.identity.models.role import Role, UserRoleAssignment
from app.domain.identity.models.user import User, UserRole


class _FakeUserRepository:
    """内存用户仓储"""

    def __init__(self, users) -> None:
        self.users = {user.id: user for user in users}

    async def get_by_id(self, user_id):
        """按 ID 查询用户"""
        return self.users.get(user_id)

    async def save(self, user):
        """保存用户"""
        self.users[user.id] = user


class _FakeOrganizationRepository:
    """内存组织仓储"""

    def __init__(self) -> None:
        self.orgs: dict[str, Organization] = {}
        self.members: list[OrganizationMember] = []

    async def list_by_user(self, user_id):
        """查询用户所属组织"""
        org_ids = {member.org_id for member in self.members if member.user_id == user_id}
        return [org for org_id, org in self.orgs.items() if org_id in org_ids]

    async def get_member(self, org_id, user_id):
        """查询成员关系"""
        return next(
            (
                member for member in self.members
                if member.org_id == org_id and member.user_id == user_id
            ),
            None,
        )


class _FakeAccessControlRepository:
    """内存角色/权限仓储"""

    def __init__(self, permissions, roles, grants) -> None:
        self.permissions = permissions
        self.roles = {role.id: role for role in roles}
        self.grants = grants

    async def list_permissions(self):
        """查询权限码目录"""
        return self.permissions

    async def list_platform_roles(self):
        """查询平台角色"""
        return [role for role in self.roles.values() if role.scope == 'platform']

    async def list_user_assignments(self, user_id):
        """查询用户角色授予"""
        return [
            UserRoleAssignment(role=self.roles[role_id], org_id=org_id)
            for grant_user, role_id, org_id in self.grants
            if grant_user == user_id
        ]


class _FakeUoW:
    """内存工作单元"""

    def __init__(self, users, permissions, roles, grants, organizations, members) -> None:
        self.user = _FakeUserRepository(users)
        self.organization = _FakeOrganizationRepository()
        self.access_control = _FakeAccessControlRepository(permissions, roles, grants)
        for org in organizations:
            self.organization.orgs[org.id] = org
        self.organization.members = members

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _permissions():
    """权限码样本"""
    return [
        Permission(code='org.read', resource='org', action='read', category='organization'),
        Permission(code='org.user.write', resource='org.user', action='write', category='organization'),
        Permission(code='admin.users.read', resource='admin.users', action='read', category='admin'),
    ]


def _roles():
    """角色样本"""
    return [
        Role(
            id='role-owner', key='owner', name='Owner', is_system=True,
            permission_codes=['org.read', 'org.user.write'],
        ),
        Role(
            id='role-member', key='member', name='Member', is_system=True,
            permission_codes=['org.read'],
        ),
        Role(
            id='role-platform-user', key='user', name='User',
            scope='platform', is_system=True, permission_codes=[],
        ),
        Role(
            id='role-platform-super', key='super_admin', name='Super',
            scope='platform', is_system=True, permission_codes=[],
        ),
    ]


def _organization(org_id='org-1', owner='u1'):
    """组织样本"""
    return Organization(id=org_id, slug='design', name='Design', owner_user_id=owner)


def _service(uow):
    return UserAccessService(lambda: uow)


@pytest.mark.asyncio
async def test_organization_owner_can_manage_and_sees_org_permissions():
    """组织 owner 可管理组织，且权限码来自组织角色"""
    uow = _FakeUoW(
        users=[User(id='u1', username='alice', role=UserRole.USER)],
        permissions=_permissions(),
        roles=_roles(),
        grants=[('u1', 'role-owner', 'org-1')],
        organizations=[_organization()],
        members=[OrganizationMember(
            org_id='org-1', user_id='u1', status=OrganizationMemberStatus.ACTIVE,
        )],
    )

    access = await _service(uow).get_access('u1')

    assert access.platform_permissions == []
    assert len(access.organizations) == 1
    org = access.organizations[0]
    assert org.is_owner is True
    assert org.is_manager is True
    assert 'org.read' in org.permissions
    assert 'org.user.write' in org.permissions


@pytest.mark.asyncio
async def test_plain_member_is_not_manager():
    """普通成员不具备组织管理能力"""
    uow = _FakeUoW(
        users=[User(id='u2', username='bob', role=UserRole.USER)],
        permissions=_permissions(),
        roles=_roles(),
        grants=[('u2', 'role-member', 'org-1')],
        organizations=[_organization()],
        members=[OrganizationMember(
            org_id='org-1', user_id='u2', status=OrganizationMemberStatus.ACTIVE,
        )],
    )

    access = await _service(uow).get_access('u2')

    assert access.organizations[0].is_manager is False
    assert 'org.read' in access.organizations[0].permissions


@pytest.mark.asyncio
async def test_organization_asset_permissions_require_org_grant_and_platform_ceiling():
    """组织作用域 asset 权限取组织角色授予与平台 user 角色上限的交集"""
    uow = _FakeUoW(
        users=[User(id='u1', username='alice', role=UserRole.USER)],
        permissions=[
            *_permissions(),
            Permission(code='asset.task.read', resource='asset.task', action='read', category='asset'),
            Permission(code='asset.task.write', resource='asset.task', action='write', category='asset'),
            Permission(code='asset.automation.read', resource='asset.automation', action='read', category='asset'),
        ],
        roles=[
            *_roles(),
            Role(
                id='role-platform-member-assets', key='member', name='Member',
                permission_codes=[
                    'org.read',
                    'asset.task.read',
                    'asset.task.write',
                    'asset.automation.read',
                ],
            ),
            Role(
                id='role-platform-user', key='user', name='User',
                scope='platform', is_system=True,
                permission_codes=['asset.task.read', 'asset.task.write'],
            ),
        ],
        grants=[('u1', 'role-platform-member-assets', 'org-1')],
        organizations=[_organization()],
        members=[OrganizationMember(
            org_id='org-1', user_id='u1', status=OrganizationMemberStatus.ACTIVE,
        )],
    )

    access = await _service(uow).get_access('u1')

    assert access.platform_permissions == ['asset.task.read', 'asset.task.write']
    assert access.active_org_id is None
    assert access.organizations[0].permissions == [
        'asset.task.read',
        'asset.task.write',
        'org.read',
    ]


@pytest.mark.asyncio
async def test_exited_organization_falls_back_to_platform_asset_permissions():
    """退出组织（成员关系失效）后当前组织为空并恢复平台级 asset 权限"""
    user = User(
        id='u1', username='alice', role=UserRole.USER, active_org_id='org-1',
    )
    uow = _FakeUoW(
        users=[user],
        permissions=[
            *_permissions(),
            Permission(code='asset.task.read', resource='asset.task', action='read', category='asset'),
            Permission(code='asset.task.write', resource='asset.task', action='write', category='asset'),
        ],
        roles=[
            *_roles(),
            Role(
                id='role-platform-user', key='user', name='User',
                scope='platform', is_system=True,
                permission_codes=['asset.task.read', 'asset.task.write'],
            ),
        ],
        grants=[],
        organizations=[_organization()],
        members=[],
    )

    access = await _service(uow).get_access('u1')

    assert access.organizations == []
    assert access.active_org_id is None
    assert access.platform_permissions == ['asset.task.read', 'asset.task.write']


@pytest.mark.asyncio
async def test_platform_scope_ignores_organization_grants():
    """平台作用域权限不并入组织内授予"""
    uow = _FakeUoW(
        users=[User(id='u1', username='alice', role=UserRole.USER)],
        permissions=_permissions(),
        roles=_roles(),
        grants=[('u1', 'role-owner', 'org-1')],
        organizations=[_organization()],
        members=[OrganizationMember(
            org_id='org-1', user_id='u1', status=OrganizationMemberStatus.ACTIVE,
        )],
    )

    access = await _service(uow).get_access('u1')

    assert access.platform_permissions == []
    assert 'org.read' not in access.platform_permissions


@pytest.mark.asyncio
async def test_super_admin_gets_all_platform_permissions():
    """超级管理员平台作用域权限为全量"""
    uow = _FakeUoW(
        users=[User(id='root', username='root', role=UserRole.SUPER_ADMIN)],
        permissions=_permissions(),
        roles=_roles(),
        grants=[('root', 'role-owner', 'org-1')],
        organizations=[_organization(owner='root')],
        members=[OrganizationMember(
            org_id='org-1', user_id='root', status=OrganizationMemberStatus.ACTIVE,
        )],
    )

    access = await _service(uow).get_access('root')

    assert set(access.platform_permissions) == {
        'org.read', 'org.user.write', 'admin.users.read',
    }
    assert access.organizations[0].is_manager is True


@pytest.mark.asyncio
async def test_switch_active_organization_rejects_non_member():
    """切换组织要求 active 成员关系"""
    uow = _FakeUoW(
        users=[User(id='u1', username='alice', role=UserRole.USER)],
        permissions=_permissions(),
        roles=_roles(),
        grants=[],
        organizations=[_organization()],
        members=[],
    )

    with pytest.raises(BadRequestError):
        await _service(uow).set_active_organization('u1', 'org-1')


@pytest.mark.asyncio
async def test_switch_active_organization_persists_selection():
    """切换组织会写回 active_org_id"""
    user = User(id='u1', username='alice', role=UserRole.USER)
    uow = _FakeUoW(
        users=[user],
        permissions=_permissions(),
        roles=_roles(),
        grants=[('u1', 'role-owner', 'org-1')],
        organizations=[_organization()],
        members=[OrganizationMember(
            org_id='org-1', user_id='u1', status=OrganizationMemberStatus.ACTIVE,
        )],
    )

    access = await _service(uow).set_active_organization('u1', 'org-1')

    assert access.active_org_id == 'org-1'
    assert uow.user.users['u1'].active_org_id == 'org-1'
