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

"""技能中心服务: 创建个人技能时的同名判重(含归档记录)回归测试"""
from types import SimpleNamespace
from typing import Optional
from unittest.mock import AsyncMock

import pytest

from app.application.skills.service import SkillCatalogService
from app.domain.skills.models.skill_catalog import (
    SKILL_REVIEW_APPROVED,
    SKILL_SCOPE_PERSONAL,
    SKILL_STATUS_ARCHIVED,
    SKILL_STATUS_PUBLISHED,
    SkillRecord,
)


class _FakeUow:
    """仅暴露 skill_catalog 的最小工作单元桩"""

    def __init__(self, catalog: AsyncMock):
        self.skill_catalog = catalog

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _build_service(existing: Optional[SkillRecord]) -> tuple:
    catalog = AsyncMock()
    catalog.get_by_name.return_value = existing
    catalog.count_personal_by_owner.return_value = 0
    catalog.update_skill_fields.return_value = existing or SkillRecord(id="created", name="demo")
    catalog.create_skill.return_value = SkillRecord(id="created", name="demo")
    service = SkillCatalogService(lambda: _FakeUow(catalog))
    return service, catalog


@pytest.fixture(autouse=True)
def _no_quota(monkeypatch):
    """关闭个人技能配额, 避免测试依赖配置"""
    monkeypatch.setattr(
        "app.application.skills.service.get_settings",
        lambda: SimpleNamespace(user_max_personal_skills=0),
    )


@pytest.mark.asyncio
async def test_archived_same_name_is_revived_instead_of_inserted():
    archived = SkillRecord(
        id="archived-1", name="demo", owner_user_id="u1",
        status=SKILL_STATUS_ARCHIVED, enabled=False,
    )
    service, catalog = _build_service(archived)

    skill = await service.create_personal(
        "u1", name="demo", description="desc", content="body",
    )

    assert skill.id == "archived-1"
    catalog.create_skill.assert_not_awaited()
    version = catalog.create_version.await_args.args[1]
    assert catalog.create_version.await_args.args[0] == "archived-1"
    assert version.body == "body"
    fields = catalog.update_skill_fields.await_args.kwargs
    assert fields["status"] == SKILL_STATUS_PUBLISHED
    assert fields["enabled"] is True
    assert fields["description"] == "desc"
    assert fields["scope"] == SKILL_SCOPE_PERSONAL
    assert fields["review_status"] == SKILL_REVIEW_APPROVED
    catalog.set_state.assert_awaited_once()


@pytest.mark.asyncio
async def test_active_same_name_still_rejected():
    active = SkillRecord(id="s1", name="demo", owner_user_id="u1")
    service, catalog = _build_service(active)

    with pytest.raises(ValueError):
        await service.create_personal("u1", name="demo", description="desc", content="body")

    catalog.create_version.assert_not_awaited()
    catalog.create_skill.assert_not_awaited()


@pytest.mark.asyncio
async def test_new_name_creates_skill():
    service, catalog = _build_service(None)

    skill = await service.create_personal(
        "u1", name="demo", description="desc", content="body",
    )

    assert skill.id == "created"
    catalog.create_skill.assert_awaited_once()
    assert catalog.get_by_name.await_args.kwargs["include_archived"] is True
    catalog.create_version.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_personal_validates_content_and_spec():
    """空正文与不合规技能名在进入仓储前被拒绝"""
    service, catalog = _build_service(None)

    with pytest.raises(ValueError, match="技能正文不能为空"):
        await service.create_personal("u1", name="demo", description="desc", content="   ")

    with pytest.raises(ValueError, match="技能规范不合规"):
        await service.create_personal("u1", name="", description="desc", content="body")

    catalog.get_by_name.assert_not_awaited()
    catalog.create_skill.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_personal_quota_reached_rejects_before_write(monkeypatch):
    """个人技能数量达上限时拒绝新建且不写技能/版本"""
    service, catalog = _build_service(None)
    catalog.count_personal_by_owner.return_value = 2
    monkeypatch.setattr(
        "app.application.skills.service.get_settings",
        lambda: SimpleNamespace(user_max_personal_skills=2),
    )

    with pytest.raises(ValueError, match="个人技能数量已达上限"):
        await service.create_personal("u1", name="demo", description="desc", content="body")

    catalog.count_personal_by_owner.assert_awaited_once_with("u1", include_archived=False)
    catalog.create_skill.assert_not_awaited()
    catalog.create_version.assert_not_awaited()
    catalog.set_state.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_personal_writes_new_version_snapshot():
    """编辑技能正文追加新版本快照并更新描述字段"""
    existing = SkillRecord(
        id="s1", name="demo", owner_user_id="u1",
        description="old desc", content="old body", metadata={},
    )
    catalog = AsyncMock()
    catalog.create_version.return_value = SimpleNamespace(id="v2")
    catalog.update_skill_fields.return_value = existing
    service = SkillCatalogService(lambda: _FakeUow(catalog))
    service._get_visible = AsyncMock(return_value=existing)

    updated = await service.update_personal(
        "u1", "s1", description="new desc", content="new body", change_note="迭代",
    )

    version = catalog.create_version.await_args.args[1]
    assert catalog.create_version.await_args.args[0] == "s1"
    assert version.body == "new body"
    assert version.change_note == "迭代"
    assert catalog.update_skill_fields.await_args.kwargs["description"] == "new desc"
    assert updated is existing
