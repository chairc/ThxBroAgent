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

"""授权审计写入与查询测试。"""
import logging
from types import SimpleNamespace

import pytest

from app.application.identity.authz_audit_service import (
    query_audit_events,
    record_authz_event,
)
from app.core import features
from app.domain.identity.models.organization import (
    Organization,
    OrganizationMember,
    OrganizationMemberStatus,
)
from app.domain.identity.models.user import User, UserRole


class _AuditRepo:
    """审计仓储替身"""

    def __init__(self, fail: bool = False) -> None:
        self.events = []
        self.calls = []
        self.fail = fail

    async def add(self, event) -> None:
        if self.fail:
            raise RuntimeError("audit storage down")
        self.events.append(event)

    async def list_events(self, **kwargs):
        self.calls.append(kwargs)
        return list(self.events), len(self.events)


class _FakeUoW:
    """最小 UoW 替身（含组织与访问控制）"""

    def __init__(self, audit: _AuditRepo, member: bool = True) -> None:
        self.authz_audit = audit
        self.organization = SimpleNamespace(
            get_by_id=self._get_org,
            get_member=self._get_member,
        )
        self.access_control = SimpleNamespace(
            list_permissions=self._list_permissions,
            list_platform_roles=self._list_platform_roles,
            list_user_assignments=self._list_assignments,
        )
        self._member = member

    async def _get_org(self, org_id: str):
        return Organization(id=org_id, slug="acme", name="Acme", owner_user_id="u1")

    async def _get_member(self, org_id: str, user_id: str):
        if not self._member:
            return None
        return OrganizationMember(
            org_id=org_id, user_id=user_id, status=OrganizationMemberStatus.ACTIVE,
        )

    async def _list_permissions(self):
        return [SimpleNamespace(code="org.audit.read")]

    async def _list_platform_roles(self):
        return []

    async def _list_assignments(self, user_id: str):
        return [
            SimpleNamespace(org_id="org-1", role=SimpleNamespace(permission_codes=["org.audit.read"])),
        ]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


def _operator() -> User:
    """组织成员操作者"""
    return User(id="u1", username="alice", role=UserRole.USER)


def _super_admin() -> User:
    """超级管理员"""
    return User(id="root", username="root", role=UserRole.SUPER_ADMIN)


@pytest.mark.asyncio
async def test_record_event_uses_actor_and_scope(monkeypatch):
    """事件记录作用域、操作者与脱敏明细"""
    monkeypatch.delenv("AUTHZ_AUDIT_REQUIRED", raising=False)
    audit = _AuditRepo()
    uow = _FakeUoW(audit)

    await record_authz_event(
        uow,
        action="role.create",
        target_type="role",
        operator=_operator(),
        org_id="org-1",
        target_id="role-1",
        detail={"key": "custom"},
    )

    event = audit.events[0]
    assert event.scope == "organization"
    assert event.org_id == "org-1"
    assert event.actor_user_id == "u1"
    assert event.action == "role.create"
    assert event.detail == {"key": "custom"}


@pytest.mark.asyncio
async def test_required_mode_propagates_write_failure(monkeypatch):
    """强制模式下审计失败向上抛出，由业务事务回滚"""
    monkeypatch.setenv("AUTHZ_AUDIT_REQUIRED", "on")
    uow = _FakeUoW(_AuditRepo(fail=True))

    with pytest.raises(RuntimeError):
        await record_authz_event(
            uow, action="role.update", target_type="role", operator=_operator(),
        )


@pytest.mark.asyncio
async def test_best_effort_mode_swallows_failure(monkeypatch, caplog):
    """默认 best-effort：审计失败只记结构化日志"""
    monkeypatch.delenv("AUTHZ_AUDIT_REQUIRED", raising=False)
    uow = _FakeUoW(_AuditRepo(fail=True))

    with caplog.at_level(logging.WARNING, logger="app.application.identity.authz_audit"):
        await record_authz_event(
            uow, action="role.delete", target_type="role", operator=_operator(),
        )

    assert any("authz audit write failed" in record.getMessage() for record in caplog.records)


@pytest.mark.asyncio
async def test_organization_query_forces_org_filter():
    """组织查询强制按 org_id 过滤并校验 org.audit.read"""
    audit = _AuditRepo()
    uow = _FakeUoW(audit)

    events, total = await query_audit_events(
        lambda: uow, operator=_operator(), org_id="org-1", limit=10,
    )

    assert events == []
    assert total == 0
    assert audit.calls[0]["org_id"] == "org-1"
    assert audit.calls[0]["scope"] is None


@pytest.mark.asyncio
async def test_platform_query_is_scoped_to_platform():
    """平台查询只返回平台作用域事件"""
    audit = _AuditRepo()
    uow = _FakeUoW(audit)

    await query_audit_events(lambda: uow, operator=_super_admin())

    assert audit.calls[0]["scope"] == "platform"
    assert audit.calls[0]["org_id"] is None


@pytest.mark.asyncio
async def test_non_member_cannot_query_organization_audit():
    """非成员查询组织审计被拒绝"""
    from app.application.errors.exceptions import ForbiddenError

    audit = _AuditRepo()
    uow = _FakeUoW(audit, member=False)

    with pytest.raises(ForbiddenError):
        await query_audit_events(lambda: uow, operator=_operator(), org_id="org-1")
    assert audit.calls == []
