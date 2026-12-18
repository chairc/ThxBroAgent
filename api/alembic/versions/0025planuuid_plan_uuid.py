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

"""计划主键改为 UUID：plans.uuid / plan_entitlements.plan_uuid / subscriptions.plan_uuid

Revision ID: 0025planuuid
Revises: 0024plancredits
Create Date: 2026-12-18 15:00:00.000000

- `plans`：新增 `uuid` 主键列并为存量计划确定性回填 UUID，移除旧 `key` 列与主键；
- `plan_entitlements`：`plan_key` 改为 `plan_uuid`（外键指向 `plans.uuid`）；
- `subscriptions`：`plan_key` 改为 `plan_uuid`；
- 存量额度表 `credit_grants` / `credit_ledger` 的 `plan_key` 值同步替换为计划 UUID。

`downgrade` 逆序恢复旧列与旧主键；已知种子计划还原原 key，其余计划回写 UUID 的
32 位 hex，`upgrade` 识别该格式并还原为原 UUID，保证 downgrade→upgrade 往返一致。
"""
import re
import uuid as uuid_lib
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0025planuuid"
down_revision: Union[str, Sequence[str], None] = "0024plancredits"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NAMESPACE = uuid_lib.NAMESPACE_URL
_LEGACY_SEED_KEYS = ("free", "pro", "max", "ultra", "signup_gift")
_HEX32_RE = re.compile(r"^[0-9a-f]{32}$")


def _plan_uuid(key: str) -> str:
    """由旧 key 派生确定性计划 UUID

    32 位小写 hex 视为 downgrade 回写的原 UUID，直接还原以保证往返一致。

    Args:
        key: 旧计划 key

    Returns:
        计划 UUID 字符串
    """
    if _HEX32_RE.fullmatch(key):
        return str(uuid_lib.UUID(key))
    return str(uuid_lib.uuid5(_NAMESPACE, f"thxbro:plan:{key}"))


def _legacy_key(plan_uuid: str) -> str:
    """由计划 UUID 还原旧 key（已知种子键精确还原，其余回写 32 位 hex）

    Args:
        plan_uuid: 计划 UUID

    Returns:
        不超过 32 位的旧 key
    """
    for key in _LEGACY_SEED_KEYS:
        if str(uuid_lib.uuid5(_NAMESPACE, f"thxbro:plan:{key}")) == plan_uuid:
            return key
    return plan_uuid.replace("-", "")


def _columns(bind, table_name: str) -> set[str]:
    """获取表列名集合"""
    return {column["name"] for column in sa.inspect(bind).get_columns(table_name)}


def _tables(bind) -> set[str]:
    """获取表名集合"""
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    tables = _tables(bind)

    # 1. plans 新增 uuid 并按旧 key 回填
    plan_cols = _columns(bind, "plans")
    if "uuid" not in plan_cols:
        op.add_column("plans", sa.Column("uuid", sa.String(length=36), nullable=True))
    if "key" in plan_cols:
        rows = bind.execute(sa.text("SELECT key FROM plans")).fetchall()
        for (key,) in rows:
            bind.execute(
                sa.text("UPDATE plans SET uuid = :uuid WHERE key = :key"),
                {"uuid": _plan_uuid(key), "key": key},
            )
    op.alter_column("plans", "uuid", nullable=False)

    # 2. 先移除子表指向 plans.key 的旧外键，释放旧主键
    bind.execute(sa.text(
        "ALTER TABLE plan_entitlements DROP CONSTRAINT IF EXISTS plan_entitlements_plan_key_fkey",
    ))
    bind.execute(sa.text(
        "ALTER TABLE subscriptions DROP CONSTRAINT IF EXISTS subscriptions_plan_key_fkey",
    ))

    # 3. plan_entitlements / subscriptions 新增 plan_uuid 并回填
    entitlement_cols = _columns(bind, "plan_entitlements")
    if "plan_uuid" not in entitlement_cols:
        op.add_column(
            "plan_entitlements",
            sa.Column("plan_uuid", sa.String(length=36), nullable=True),
        )
    if "plan_key" in entitlement_cols:
        bind.execute(sa.text(
            "UPDATE plan_entitlements pe SET plan_uuid = p.uuid "
            "FROM plans p WHERE pe.plan_key = p.key",
        ))

    subscription_cols = _columns(bind, "subscriptions")
    if "plan_uuid" not in subscription_cols:
        op.add_column(
            "subscriptions",
            sa.Column("plan_uuid", sa.String(length=36), nullable=True),
        )
    if "plan_key" in subscription_cols:
        bind.execute(sa.text(
            "UPDATE subscriptions s SET plan_uuid = p.uuid "
            "FROM plans p WHERE s.plan_key = p.key",
        ))

    # 4. 额度表存量 plan_key 值同步替换为 UUID
    for table_name in ("credit_grants", "credit_ledger"):
        if table_name in tables and "plan_key" in _columns(bind, table_name):
            bind.execute(sa.text(
                f"UPDATE {table_name} t SET plan_key = p.uuid "
                "FROM plans p WHERE t.plan_key = p.key",
            ))

    # 5. 移除子表旧列与旧约束
    if "plan_key" in _columns(bind, "plan_entitlements"):
        bind.execute(sa.text(
            "ALTER TABLE plan_entitlements DROP CONSTRAINT IF EXISTS pk_plan_entitlements",
        ))
        op.drop_column("plan_entitlements", "plan_key")
    if "plan_key" in _columns(bind, "subscriptions"):
        op.drop_column("subscriptions", "plan_key")

    # 6. 切换 plans 主键：移除旧 key 主键与列，建立 uuid 主键
    if "key" in _columns(bind, "plans"):
        bind.execute(sa.text("ALTER TABLE plans DROP CONSTRAINT IF EXISTS pk_plans_key"))
        op.drop_column("plans", "key")
    bind.execute(sa.text("ALTER TABLE plans DROP CONSTRAINT IF EXISTS pk_plans_uuid"))
    op.create_primary_key("pk_plans_uuid", "plans", ["uuid"])

    # 7. 子表 plan_uuid 非空、重建主键与外键
    op.alter_column("plan_entitlements", "plan_uuid", nullable=False)
    bind.execute(sa.text(
        "ALTER TABLE plan_entitlements DROP CONSTRAINT IF EXISTS fk_plan_entitlements_plan_uuid",
    ))
    op.create_primary_key(
        "pk_plan_entitlements", "plan_entitlements", ["plan_uuid", "entitlement_key"],
    )
    op.create_foreign_key(
        "fk_plan_entitlements_plan_uuid", "plan_entitlements", "plans",
        ["plan_uuid"], ["uuid"], ondelete="CASCADE",
    )

    op.alter_column("subscriptions", "plan_uuid", nullable=False)
    bind.execute(sa.text(
        "ALTER TABLE subscriptions DROP CONSTRAINT IF EXISTS fk_subscriptions_plan_uuid",
    ))
    op.create_foreign_key(
        "fk_subscriptions_plan_uuid", "subscriptions", "plans",
        ["plan_uuid"], ["uuid"], ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    tables = _tables(bind)

    # 1. plans 加回 key 并回填
    plan_cols = _columns(bind, "plans")
    if "key" not in plan_cols:
        op.add_column("plans", sa.Column("key", sa.String(length=32), nullable=True))
        rows = bind.execute(sa.text("SELECT uuid FROM plans")).fetchall()
        for (plan_uuid,) in rows:
            bind.execute(
                sa.text("UPDATE plans SET key = :key WHERE uuid = :uuid"),
                {"key": _legacy_key(str(plan_uuid)), "uuid": plan_uuid},
            )
    op.alter_column("plans", "key", nullable=False)

    # 2. 先移除子表指向 plans.uuid 的新外键
    bind.execute(sa.text(
        "ALTER TABLE plan_entitlements DROP CONSTRAINT IF EXISTS fk_plan_entitlements_plan_uuid",
    ))
    bind.execute(sa.text(
        "ALTER TABLE subscriptions DROP CONSTRAINT IF EXISTS fk_subscriptions_plan_uuid",
    ))

    # 3. 子表恢复 plan_key 并回填
    if "plan_uuid" in _columns(bind, "plan_entitlements"):
        op.add_column(
            "plan_entitlements",
            sa.Column("plan_key", sa.String(length=32), nullable=True),
        )
        bind.execute(sa.text(
            "UPDATE plan_entitlements pe SET plan_key = p.key "
            "FROM plans p WHERE pe.plan_uuid = p.uuid",
        ))
        bind.execute(sa.text(
            "ALTER TABLE plan_entitlements DROP CONSTRAINT IF EXISTS pk_plan_entitlements",
        ))
        op.drop_column("plan_entitlements", "plan_uuid")

    if "plan_uuid" in _columns(bind, "subscriptions"):
        op.add_column(
            "subscriptions",
            sa.Column("plan_key", sa.String(length=32), nullable=True),
        )
        bind.execute(sa.text(
            "UPDATE subscriptions s SET plan_key = p.key "
            "FROM plans p WHERE s.plan_uuid = p.uuid",
        ))
        op.drop_column("subscriptions", "plan_uuid")

    # 4. 额度表 plan_key 由 UUID 还原为旧 key
    for table_name in ("credit_grants", "credit_ledger"):
        if table_name in tables and "plan_key" in _columns(bind, table_name):
            bind.execute(sa.text(
                f"UPDATE {table_name} t SET plan_key = p.key "
                "FROM plans p WHERE t.plan_key = p.uuid",
            ))

    # 5. 切换 plans 主键：移除 uuid 主键并建立 key 主键，再删除 uuid 列
    bind.execute(sa.text("ALTER TABLE plans DROP CONSTRAINT IF EXISTS pk_plans_uuid"))
    op.create_primary_key("pk_plans_key", "plans", ["key"])
    op.drop_column("plans", "uuid")

    # 6. 子表 plan_key 非空、重建主键与外键
    op.alter_column("plan_entitlements", "plan_key", nullable=False)
    op.create_primary_key(
        "pk_plan_entitlements", "plan_entitlements", ["plan_key", "entitlement_key"],
    )
    op.create_foreign_key(
        "plan_entitlements_plan_key_fkey", "plan_entitlements", "plans",
        ["plan_key"], ["key"], ondelete="CASCADE",
    )

    op.alter_column("subscriptions", "plan_key", nullable=False)
    op.create_foreign_key(
        "subscriptions_plan_key_fkey", "subscriptions", "plans",
        ["plan_key"], ["key"], ondelete="RESTRICT",
    )
