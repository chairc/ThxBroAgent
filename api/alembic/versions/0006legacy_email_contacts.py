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

"""Backfill verified email contacts for existing accounts.

Revision ID: 0006emailcontacts
Revises: 0005cleanup
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006emailcontacts"
down_revision: Union[str, Sequence[str], None] = "0005cleanup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Treat existing profile emails as verified contacts so email sign-in works.

    管理员/存量账号的邮箱由受信方写入（创建用户或 SSO 同步），回填后
    邮箱+密码登录可按 verified contact 匹配。重复邮箱只保留一个所有者，
    已有联系人的账号不覆盖。
    """
    op.get_bind().execute(sa.text("""
        INSERT INTO user_contacts (id, user_id, channel, normalized_value, verified_at)
        SELECT md5(candidate.user_id), candidate.user_id, 'email', candidate.normalized,
               CURRENT_TIMESTAMP
        FROM (
            SELECT DISTINCT ON (lower(btrim(u.email)))
                   u.id AS user_id,
                   lower(btrim(u.email)) AS normalized
            FROM users u
            WHERE u.email IS NOT NULL AND btrim(u.email) <> ''
            ORDER BY lower(btrim(u.email)), u.id
        ) AS candidate
        WHERE NOT EXISTS (
            SELECT 1 FROM user_contacts owned
            WHERE owned.channel = 'email' AND owned.normalized_value = candidate.normalized
        )
        AND NOT EXISTS (
            SELECT 1 FROM user_contacts own_channel
            WHERE own_channel.user_id = candidate.user_id AND own_channel.channel = 'email'
        )
        ON CONFLICT DO NOTHING
    """))


def downgrade() -> None:
    """Remove only contacts created by this backfill.

    回填行使用 md5(users.id) 作为固定 id，可与应用生成的 UUID 区分；
    用户改绑邮箱后联系人 id 会变化，不会被误删。
    """
    op.get_bind().execute(sa.text("""
        DELETE FROM user_contacts c
        USING users u
        WHERE c.id = md5(u.id)
          AND c.user_id = u.id
          AND c.channel = 'email'
          AND u.email IS NOT NULL
          AND c.normalized_value = lower(btrim(u.email))
    """))
