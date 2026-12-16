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

"""unbind platform: drop users.managed_mcp_server

Revision ID: 0013unbindplatform
Revises: 0012permissionenforce
Create Date: 2026-12-11 19:00:00.000000

平台管理员改为按权限码管理全平台，不再绑定单个平台 MCP：
- 删除 `users.managed_mcp_server` 列；
- 同步更新平台角色 `admin` 的描述文案。

`downgrade` 重新添加可空列并恢复旧描述；已删除的绑定数据不可恢复。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0013unbindplatform"
down_revision: Union[str, Sequence[str], None] = "0012permissionenforce"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_DESCRIPTION = "Manages a bound platform service"
_NEW_DESCRIPTION = "Manages the platform with delegated permissions"


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column("users", "managed_mcp_server")
    op.get_bind().execute(
        sa.text(
            "UPDATE roles SET description = :description "
            "WHERE scope = 'platform' AND key = 'admin'"
        ),
        {"description": _NEW_DESCRIPTION},
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "users",
        sa.Column("managed_mcp_server", sa.String(length=255), nullable=True),
    )
    op.get_bind().execute(
        sa.text(
            "UPDATE roles SET description = :description "
            "WHERE scope = 'platform' AND key = 'admin'"
        ),
        {"description": _OLD_DESCRIPTION},
    )
