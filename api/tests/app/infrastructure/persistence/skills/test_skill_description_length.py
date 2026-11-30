# -*- coding: utf-8 -*-
"""skills.description 列宽与写入截断回归测试

skills.description 需容纳 1000 字符(与 SKILL_DESCRIPTION_MAX_LENGTH 一致),
原 varchar(200) 曾在写入链路被截断。
"""
import pytest

from app.domain.skills.authoring.spec_validator import SKILL_DESCRIPTION_MAX_LENGTH
from app.domain.skills.models.skill_catalog import SkillRecord, SkillVersion
from app.infrastructure.persistence.skills.models.skill_catalog import (
    SkillModel,
    SkillVersionModel,
)
from app.infrastructure.persistence.skills.repositories.skill_catalog_queries import (
    SkillCatalogQueriesMixin,
)
from app.infrastructure.persistence.skills.repositories.skill_version_assets import (
    SkillVersionAssetsMixin,
)


class _FakeSession:
    """记录写入对象的会话桩, 仅支撑 create_skill 的 flush/get"""

    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    def add_all(self, objs):
        self.added.extend(objs)

    async def flush(self):
        return None

    async def get(self, model, pk):
        return next(
            (o for o in self.added if isinstance(o, model) and o.id == pk),
            None,
        )


class _Repo(SkillCatalogQueriesMixin, SkillVersionAssetsMixin):
    def __init__(self):
        self.db_session = _FakeSession()


def test_description_column_holds_1000_chars():
    assert SkillModel.__table__.c.description.type.length == 1000
    assert SKILL_DESCRIPTION_MAX_LENGTH == 1000


@pytest.mark.asyncio
async def test_create_skill_keeps_long_description():
    repo = _Repo()
    description = "d" * 300

    await repo.create_skill(
        SkillRecord(id="", name="demo", description=description, owner_user_id="u1"),
        SkillVersion(id="", skill_id="", version_no=1, content="body", body="body"),
    )

    stored = next(o for o in repo.db_session.added if isinstance(o, SkillModel))
    assert len(stored.description) == 300
    assert all(isinstance(o, (SkillModel, SkillVersionModel)) for o in repo.db_session.added)
