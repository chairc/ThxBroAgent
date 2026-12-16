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

"""Transfer or delete organizations owned by platform admins

Revision ID: 0019orgownerfix
Revises: 0018authzversion
Create Date: 2026-12-14 16:00:00.000000

组织属主必须是普通用户（`users.role = 'user'`）；历史数据中因角色提升成为
平台管理员 / 超管的用户可能仍持有组织属主。本迁移把这些组织：

- 有普通用户成员时：属主转移给最早加入的普通用户成员（授予内置 owner
  角色、移除原属主的成员身份与全部组织角色授予）；
- 无普通用户成员时：删除组织（成员 / 组织角色 / 授权由数据库级联清理）
  并删除其订阅记录。

受影响用户的 `authz_version` 递增，使旧权限快照缓存失效。

`downgrade` 无法重建已删除的组织数据，保持空操作。
"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0019orgownerfix"
down_revision: Union[str, Sequence[str], None] = "0018authzversion"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OWNER_ROLE_QUERY = (
    "SELECT id FROM roles WHERE org_id IS NULL AND key = 'owner'"
)
# 平台管理员 / 超管不可担任组织属主（与创建、转移属主的服务端校验一致）
_OFFENDER_ORGS_QUERY = (
    "SELECT o.id, o.owner_user_id FROM organizations o "
    "JOIN users u ON u.id = o.owner_user_id "
    "WHERE u.role IN ('admin', 'super_admin') ORDER BY o.id"
)
_CANDIDATE_QUERY = (
    "SELECT m.user_id FROM organization_members m "
    "JOIN users u ON u.id = m.user_id "
    "WHERE m.org_id = :org_id AND m.status = 'active' "
    "AND u.role = 'user' AND m.user_id != :old_owner "
    "ORDER BY m.joined_at ASC LIMIT 1"
)


def _bump_authz_version(bind, user_ids: list[str]) -> None:
    """递增指定用户的授权快照版本

    Args:
        bind: 数据库连接
        user_ids: 用户 ID 列表
    """
    for user_id in sorted(set(user_ids)):
        bind.execute(
            sa.text("UPDATE users SET authz_version = authz_version + 1 WHERE id = :user_id"),
            {"user_id": user_id},
        )


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    owner_role_id = bind.execute(sa.text(_OWNER_ROLE_QUERY)).scalar()
    offender_orgs = bind.execute(sa.text(_OFFENDER_ORGS_QUERY)).all()

    transferred = 0
    deleted = 0
    for org_id, old_owner_id in offender_orgs:
        candidate_id = bind.execute(
            sa.text(_CANDIDATE_QUERY),
            {"org_id": org_id, "old_owner": old_owner_id},
        ).scalar()

        if candidate_id:
            bind.execute(
                sa.text("UPDATE organizations SET owner_user_id = :owner WHERE id = :org_id"),
                {"owner": candidate_id, "org_id": org_id},
            )
            if owner_role_id:
                bind.execute(
                    sa.text(
                        "DELETE FROM user_roles WHERE user_id = :user_id "
                        "AND org_id = :org_id AND role_id = :role_id"
                    ),
                    {"user_id": old_owner_id, "org_id": org_id, "role_id": owner_role_id},
                )
                bind.execute(
                    sa.text(
                        "INSERT INTO user_roles (id, user_id, role_id, org_id) "
                        "VALUES (:id, :user_id, :role_id, :org_id) ON CONFLICT DO NOTHING"
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "user_id": candidate_id,
                        "role_id": owner_role_id,
                        "org_id": org_id,
                    },
                )
            # 原属主（管理员）不允许留在组织内：移除全部组织角色与成员身份
            bind.execute(
                sa.text(
                    "DELETE FROM user_roles WHERE user_id = :user_id AND org_id = :org_id"
                ),
                {"user_id": old_owner_id, "org_id": org_id},
            )
            bind.execute(
                sa.text(
                    "DELETE FROM organization_members "
                    "WHERE org_id = :org_id AND user_id = :user_id"
                ),
                {"org_id": org_id, "user_id": old_owner_id},
            )
            _bump_authz_version(bind, [old_owner_id, candidate_id])
            transferred += 1
        else:
            member_rows = bind.execute(
                sa.text("SELECT user_id FROM organization_members WHERE org_id = :org_id"),
                {"org_id": org_id},
            ).all()
            member_ids = [row[0] for row in member_rows]
            # 组织行删除即级联清理成员 / 组织角色 / 授权（数据库外键 CASCADE）
            bind.execute(
                sa.text("DELETE FROM organizations WHERE id = :org_id"),
                {"org_id": org_id},
            )
            bind.execute(
                sa.text(
                    "DELETE FROM subscriptions WHERE subject_type = 'org' AND subject_id = :org_id"
                ),
                {"org_id": org_id},
            )
            _bump_authz_version(bind, member_ids)
            deleted += 1

    if offender_orgs:
        print(
            f"org owner fix: transferred={transferred} deleted={deleted} "
            f"total={len(offender_orgs)}",
        )


def downgrade() -> None:
    """Downgrade schema."""
    # 属主转移与组织删除不可逆：已删除的组织数据无法重建，保持空操作
