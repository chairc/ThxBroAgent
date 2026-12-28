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

"""技能回滚和独立用户操作的回归"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.dialects import postgresql

from app.application.skills.service import SkillCatalogService
from app.infrastructure.persistence.skills.repositories.db_skill_catalog_repository import DBSkillCatalogRepository


@pytest.mark.asyncio
async def test_rollback_restores_search_fields_including_empty_lists() -> None:
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    repo = uow.skill_catalog
    service = SkillCatalogService(Mock(return_value=uow))
    service._get_visible = AsyncMock()
    service.can_manage = Mock(return_value=True)
    repo.list_assets.return_value = []
    meta = dict(description="old", category="docs", keywords=["a"], file_extensions=[])
    repo.get_version.return_value = SimpleNamespace(
        skill_id="s", content="a", body="a", metadata=meta, version_no=1, content_hash="012",
    )
    await service.rollback("u", "s", "v1")
    repo.update_skill_fields.assert_awaited_once_with("s", **meta)
    version = repo.create_version.await_args.args[1]
    assert repo.create_version.await_args.args[0] == "s"
    assert version.change_note == "回滚到版本 v1"
    assert version.body == "a"


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["favorite", "installed"])
async def test_user_action_is_single_partial_upsert(action: str) -> None:
    db = AsyncMock()
    db.execute.return_value = Mock()
    db.execute.return_value.scalar_one.return_value = SimpleNamespace(
        user_id="u", skill_id="s", installed=True, enabled=True, favorite=True,
        installed_at=None, favorited_at=None, updated_at=None,
    )
    repo = DBSkillCatalogRepository(db)
    await repo.set_state("u", "s", **{action: True})
    stmt = db.execute.await_args_list[0].args[0].compile(dialect=postgresql.dialect())
    update = str(stmt).split("DO UPDATE SET ")[1].split(" RETURNING")[0]
    assert f"{action} =" in update
    other = "installed" if action == "favorite" else "favorite"
    assert f"{other} =" not in update
    assert "enabled =" not in update
