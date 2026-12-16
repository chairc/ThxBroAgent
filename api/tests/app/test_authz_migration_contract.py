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

"""迁移 0015 / 0016 / 0019 / 0020 数据变更契约测试。

迁移脚本不在应用包内，无法随应用测试自然导入；这里按文件加载并以记录型
连接断言 upgrade / downgrade 对目录、模板、退役码与组织属主修复的实际数据
操作，防止后续改动迁移脚本时静默破坏组织模板、退役码收敛或属主约束。
"""
import importlib.util
from pathlib import Path

_API_ROOT = Path(__file__).resolve().parents[2]
_VERSIONS = _API_ROOT / "alembic" / "versions"

_ALL_CODES = (
    "admin.drive.read",
    "admin.users.read",
    "asset.mcp.read",
    "org.read",
    "page.admin.users",
    "page.organization.overview",
)


class _Result:
    """最小 SQL 结果替身"""

    def __init__(self, values=None, scalar_value=None) -> None:
        self._values = list(values or [])
        self._scalar = scalar_value

    def scalars(self):
        return self

    def all(self):
        return self._values

    def scalar(self):
        return self._scalar


class _RecordingBind:
    """记录迁移执行的全部 SQL 与参数"""

    def __init__(self) -> None:
        self.calls = []

    def execute(self, statement, params=None):
        sql = str(statement)
        values = dict(params or {})
        self.calls.append((sql, values))
        if sql.startswith("SELECT id FROM roles"):
            if "key = 'admin'" in sql:
                return _Result(scalar_value="role-platform-admin")
            return _Result(scalar_value=f"role-{values.get('scope')}-{values.get('key')}")
        if sql.startswith("SELECT code FROM permissions"):
            return _Result(values=_ALL_CODES)
        if sql.startswith("SELECT rp.role_id FROM role_permissions rp"):
            return _Result(values=[("role-platform-admin",), ("role-platform-custom",)])
        if sql.startswith("SELECT permission_code FROM role_permissions"):
            return _Result(values=[])
        return _Result()

    def params_for(self, prefix: str, key: str) -> list:
        """按 SQL 前缀与参数键筛选执行参数"""
        return [
            params[key] for sql, params in self.calls
            if sql.startswith(prefix) and key in params
        ]


def _load(name: str, filename: str):
    """按文件路径加载迁移模块"""
    spec = importlib.util.spec_from_file_location(name, _VERSIONS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _OrgOwnerBind(_RecordingBind):
    """0019 数据驱动替身：模拟管理员属主组织、成员与用户角色

    Attributes:
        offenders: 属主为管理员/超管的组织 (org_id, owner_user_id) 列表
        members: org_id → [(user_id, status, role, joined_at)] 成员表
        user_roles: (user_id, org_id) 已授予角色集合（用于断言删除）
    """

    def __init__(self, offenders, members) -> None:
        super().__init__()
        self.offenders = list(offenders)
        self.members = {org_id: list(rows) for org_id, rows in members.items()}
        self.user_roles = set()

    def execute(self, statement, params=None):
        sql = str(statement)
        values = dict(params or {})
        self.calls.append((sql, values))
        if "key = 'owner'" in sql:
            return _Result(scalar_value="role-owner")
        if sql.startswith("SELECT o.id, o.owner_user_id FROM organizations"):
            return _Result(values=self.offenders)
        if sql.startswith("SELECT m.user_id FROM organization_members"):
            candidates = [
                (joined_at, user_id)
                for user_id, status, role, joined_at in self.members.get(values["org_id"], [])
                if status == "active" and role == "user" and user_id != values["old_owner"]
            ]
            return _Result(scalar_value=min(candidates)[1] if candidates else None)
        if sql.startswith("SELECT user_id FROM organization_members"):
            return _Result(
                values=[(row[0],) for row in self.members.get(values["org_id"], [])],
            )
        if sql.startswith("DELETE FROM user_roles"):
            self.user_roles.discard((values.get("user_id"), values.get("org_id")))
            return _Result()
        if sql.startswith("INSERT INTO user_roles"):
            self.user_roles.add((values["user_id"], values["org_id"]))
            return _Result()
        return _Result()


def _run(module, monkeypatch, action: str) -> _RecordingBind:
    """执行迁移的 upgrade / downgrade 并返回记录"""
    bind = _RecordingBind()
    monkeypatch.setattr(module.op, "get_bind", lambda: bind)
    getattr(module, action)()
    return bind


def test_consolidation_upgrade_retires_codes_and_cleans_org_templates(monkeypatch):
    """0015 upgrade：退役码删除、组织模板剥离平台码并写入组织页面码"""
    module = _load("migration_0015", "0015authzconsolidation_authz_consolidation.py")
    bind = _run(module, monkeypatch, "upgrade")

    retired_deletes = set(bind.params_for("DELETE FROM permissions", "code"))
    assert set(module._RETIRED_CODES) <= retired_deletes
    assert set(module._RETIRED_CODES) <= set(
        bind.params_for("DELETE FROM role_permissions", "code"),
    )

    cleanup = [
        sql for sql, _ in bind.calls
        if sql.startswith("DELETE FROM role_permissions WHERE role_id IN")
    ]
    assert cleanup and "LIKE 'admin.%'" in cleanup[0] and "page.admin.%" in cleanup[0]

    inserted_by_role = {}
    for sql, params in bind.calls:
        if sql.startswith("INSERT INTO role_permissions"):
            # downgrade 末尾补回的 admin.organizations.read 为 SQL 字面量
            code = params.get("code") or "admin.organizations.read"
            inserted_by_role.setdefault(params["role_id"], set()).add(code)

    for key, codes in module._ORG_ROLE_DEFAULTS.items():
        role_id = f"role-organization-{key}"
        assert role_id in inserted_by_role
        assert set(codes) <= inserted_by_role[role_id]
        assert not any(
            code.startswith("admin.") or code.startswith("page.admin.")
            for code in inserted_by_role[role_id]
        )
        if key in {"owner", "admin"}:
            assert any(
                code.startswith("page.organization.") for code in inserted_by_role[role_id]
            )

    super_codes = inserted_by_role["role-platform-super_admin"]
    assert super_codes == set(_ALL_CODES)
    assert "admin.drive.read" in inserted_by_role["role-platform-admin"]


def test_consolidation_downgrade_restores_legacy_templates(monkeypatch):
    """0015 downgrade：恢复退役码与 0014 组织模板映射"""
    module = _load("migration_0015", "0015authzconsolidation_authz_consolidation.py")
    bind = _run(module, monkeypatch, "downgrade")

    inserted_codes = set(bind.params_for("INSERT INTO permissions", "code"))
    assert {
        "session.create", "session.manage", "library.share",
        "asset.bot.write", "asset.bot.publish",
    } <= inserted_codes
    new_codes = {item[0] for item in module._NEW_PERMISSIONS}
    assert new_codes <= set(
        bind.params_for("DELETE FROM permissions", "code"),
    )
    inserted_by_role = {}
    for sql, params in bind.calls:
        if sql.startswith("INSERT INTO role_permissions"):
            code = params.get("code") or "admin.organizations.read"
            inserted_by_role.setdefault(params["role_id"], set()).add(code)

    for key, codes in module._LEGACY_ORG_ROLE_DEFAULTS.items():
        assert set(codes) <= inserted_by_role[f"role-organization-{key}"]

    assert "session.create" in inserted_by_role["role-organization-member"]
    admin_delete_calls = [
        params for sql, params in bind.calls
        if sql.startswith("DELETE FROM role_permissions WHERE role_id = :role_id")
        and params.get("role_id") == "role-platform-admin"
    ]
    assert admin_delete_calls


def test_drive_code_migration_retires_and_restores_library_codes(monkeypatch):
    """0016：资料库配额改用 admin.drive.* 后退役并可按需恢复 library.read/write"""
    module = _load("migration_0016", "0016authzdrivecodes_retire_library_codes.py")
    upgrade_bind = _run(module, monkeypatch, "upgrade")
    assert {"library.read", "library.write"} <= set(
        upgrade_bind.params_for("DELETE FROM permissions", "code"),
    )

    monkeypatch.setattr(module.op, "get_bind", lambda: upgrade_bind)
    module.downgrade()
    assert {"library.read", "library.write"} <= set(
        upgrade_bind.params_for("INSERT INTO permissions", "code"),
    )


def test_permissions_org_read_migration_adds_and_removes_code(monkeypatch):
    """0020：新增 admin.permissions.org.read 并挂载 super_admin，降级可逆"""
    module = _load(
        "migration_0020",
        "0020permissionsorgread_admin_permissions_org_read.py",
    )
    upgrade_bind = _run(module, monkeypatch, "upgrade")
    assert "admin.permissions.org.read" in upgrade_bind.params_for(
        "INSERT INTO permissions", "code",
    )
    assert "admin.permissions.org.read" in upgrade_bind.params_for(
        "INSERT INTO role_permissions", "code",
    )
    assert "role-platform-super_admin" in upgrade_bind.params_for(
        "INSERT INTO role_permissions", "role_id",
    )

    monkeypatch.setattr(module.op, "get_bind", lambda: upgrade_bind)
    module.downgrade()
    assert "admin.permissions.org.read" in upgrade_bind.params_for(
        "DELETE FROM role_permissions", "code",
    )
    assert "admin.permissions.org.read" in upgrade_bind.params_for(
        "DELETE FROM permissions", "code",
    )


def test_admin_module_permissions_migration_maps_and_retires_content_write(monkeypatch):
    """0021：新增模块权限码、映射平台角色旧码并移除 admin.content.write"""
    module = _load(
        "migration_0021",
        "0021adminmodulepermissions_admin_module_permissions.py",
    )
    upgrade_bind = _run(module, monkeypatch, "upgrade")
    inserted_codes = set(upgrade_bind.params_for("INSERT INTO permissions", "code"))
    assert {
        "admin.organizations.read",
        "admin.skill.read",
        "admin.skill.write",
        "admin.bot.read",
        "admin.bot.write",
        "admin.mcp.read",
        "admin.mcp.write",
        "admin.a2a.read",
        "admin.a2a.write",
        "admin.server.overview.read",
        "admin.tools.read",
        "admin.content.governance.read",
        "admin.content.governance.write",
        "admin.content.review.read",
        "admin.content.review.write",
        "admin.asset.overview.read",
        "admin.asset.orphans.read",
        "admin.asset.orphans.write",
    } <= inserted_codes
    assert "admin.content.write" not in inserted_codes

    role_code_pairs = {
        (params.get("role_id"), params.get("code"))
        for sql, params in upgrade_bind.calls
        if sql.startswith("INSERT INTO role_permissions")
    }
    assert ("role-platform-custom", "admin.content.governance.write") in role_code_pairs
    assert ("role-platform-custom", "admin.content.governance.read") in role_code_pairs
    assert ("role-platform-custom", "admin.skill.read") in role_code_pairs
    assert ("role-platform-custom", "admin.tools.read") in role_code_pairs
    assert ("role-platform-admin", "admin.bot.write") in role_code_pairs
    assert ("role-platform-super_admin", "admin.asset.orphans.write") in role_code_pairs
    assert "admin.content.write" in upgrade_bind.params_for(
        "DELETE FROM permissions", "code",
    )
    assert "admin.content.write" in upgrade_bind.params_for(
        "DELETE FROM role_permissions", "code",
    )
    assert any(
        sql.startswith("UPDATE users SET authz_version = authz_version + 1")
        for sql, _ in upgrade_bind.calls
    )

    monkeypatch.setattr(module.op, "get_bind", lambda: upgrade_bind)
    module.downgrade()
    downgrade_inserts = set(upgrade_bind.params_for("INSERT INTO permissions", "code"))
    assert "admin.content.write" in downgrade_inserts
    downgrade_deletes = set(upgrade_bind.params_for("DELETE FROM permissions", "code"))
    assert {
        "admin.content.governance.write",
        "admin.skill.read",
        "admin.asset.orphans.write",
    } <= downgrade_deletes


def test_model_release_permissions_migration_splits_settings_codes(monkeypatch):
    """0022：新增模型供应商 / 版本管理权限码，按 settings 映射补齐并支持降级"""
    module = _load(
        "migration_0022",
        "0022modelreleasepermissions_model_release_permissions.py",
    )
    upgrade_bind = _run(module, monkeypatch, "upgrade")
    inserted_codes = set(upgrade_bind.params_for("INSERT INTO permissions", "code"))
    new_codes = {
        "admin.model.read",
        "admin.model.write",
        "admin.releases.read",
        "admin.releases.write",
    }
    assert new_codes <= inserted_codes

    role_code_pairs = {
        (params.get("role_id"), params.get("code"))
        for sql, params in upgrade_bind.calls
        if sql.startswith("INSERT INTO role_permissions")
    }
    assert ("role-platform-admin", "admin.model.read") in role_code_pairs
    assert ("role-platform-admin", "admin.releases.read") in role_code_pairs
    assert ("role-platform-custom", "admin.model.write") in role_code_pairs
    assert ("role-platform-custom", "admin.releases.write") in role_code_pairs
    assert ("role-platform-super_admin", "admin.model.write") in role_code_pairs
    assert ("role-platform-super_admin", "admin.releases.write") in role_code_pairs
    assert any(
        sql.startswith("UPDATE users SET authz_version = authz_version + 1")
        for sql, _ in upgrade_bind.calls
    )

    monkeypatch.setattr(module.op, "get_bind", lambda: upgrade_bind)
    module.downgrade()
    assert new_codes <= set(upgrade_bind.params_for("DELETE FROM permissions", "code"))
    assert new_codes <= set(
        upgrade_bind.params_for("DELETE FROM role_permissions", "code"),
    )


def test_asset_frontend_permissions_migration_seeds_roles_and_downgrades(monkeypatch):
    """0023：新增前台 asset 权限码、补齐默认角色映射并支持降级"""
    module = _load(
        "migration_0023",
        "0023assetfrontendpermissions_asset_frontend_permissions.py",
    )
    upgrade_bind = _run(module, monkeypatch, "upgrade")
    inserted_codes = set(upgrade_bind.params_for("INSERT INTO permissions", "code"))
    new_codes = {
        "asset.task.read",
        "asset.task.write",
        "asset.task.overview.read",
        "asset.automation.read",
        "asset.automation.write",
        "asset.library.knowledge.read",
        "asset.library.knowledge.write",
        "asset.library.drive.read",
        "asset.library.drive.write",
        "asset.bot.write",
    }
    assert new_codes <= inserted_codes

    role_code_pairs = {
        (params.get("role_id"), params.get("code"))
        for sql, params in upgrade_bind.calls
        if sql.startswith("INSERT INTO role_permissions")
    }
    assert ("role-platform-user", "asset.task.read") in role_code_pairs
    assert ("role-platform-user", "asset.task.write") in role_code_pairs
    assert ("role-platform-user", "asset.mcp.read") in role_code_pairs
    assert ("role-platform-admin", "asset.task.write") in role_code_pairs
    assert ("role-platform-super_admin", "asset.bot.write") in role_code_pairs
    assert ("role-organization-owner", "asset.library.knowledge.write") in role_code_pairs
    assert ("role-organization-member", "asset.automation.write") in role_code_pairs
    assert ("role-organization-reading_member", "asset.task.read") in role_code_pairs
    assert (
        "role-organization-reading_member",
        "asset.task.write",
    ) not in role_code_pairs
    assert any(
        sql.startswith("UPDATE users SET authz_version = authz_version + 1")
        for sql, _ in upgrade_bind.calls
    )

    monkeypatch.setattr(module.op, "get_bind", lambda: upgrade_bind)
    module.downgrade()
    assert new_codes <= set(upgrade_bind.params_for("DELETE FROM permissions", "code"))
    assert new_codes <= set(
        upgrade_bind.params_for("DELETE FROM role_permissions", "code"),
    )
    deleted_user_codes = {
        params.get("code")
        for sql, params in upgrade_bind.calls
        if sql.startswith("DELETE FROM role_permissions WHERE role_id = :role_id")
        and params.get("role_id") == "role-platform-user"
    }
    assert "asset.mcp.read" in deleted_user_codes


def test_org_owner_migration_transfers_to_earliest_regular_member(monkeypatch):
    """0019：管理员属主的组织转移给最早加入的普通用户成员，原属主退出组织"""
    module = _load("migration_0019", "0019orgownerfix_transfer_admin_owned_orgs.py")
    bind = _OrgOwnerBind(
        offenders=[("org-a", "admin-1")],
        members={
            # bob 更早加入，应被选为新属主
            "org-a": [
                ("bob", "active", "user", "2026-01-02"),
                ("alice", "active", "user", "2026-03-01"),
                ("admin-1", "active", "admin", "2026-01-01"),
            ],
        },
    )
    monkeypatch.setattr(module.op, "get_bind", lambda: bind)

    module.upgrade()

    owner_updates = bind.params_for("UPDATE organizations SET owner_user_id", "owner")
    assert owner_updates == ["bob"]
    owner_grants = [
        params for sql, params in bind.calls
        if sql.startswith("INSERT INTO user_roles")
    ]
    assert {"user_id": "bob", "org_id": "org-a"} in [
        {key: params[key] for key in ("user_id", "org_id")} for params in owner_grants
    ]
    removed_owner_roles = bind.params_for(
        "DELETE FROM user_roles WHERE user_id = :user_id "
        "AND org_id = :org_id AND role_id = :role_id", "user_id",
    )
    assert removed_owner_roles == ["admin-1"]
    removed_memberships = bind.params_for(
        "DELETE FROM organization_members "
        "WHERE org_id = :org_id AND user_id = :user_id", "user_id",
    )
    assert removed_memberships == ["admin-1"]
    assert set(bind.params_for(
        "UPDATE users SET authz_version = authz_version + 1", "user_id",
    )) == {"admin-1", "bob"}
    assert not bind.params_for("DELETE FROM organizations", "org_id")
    assert not bind.params_for("DELETE FROM subscriptions", "org_id")


def test_org_owner_migration_deletes_org_without_regular_member(monkeypatch):
    """0019：无普通用户成员可接手时删除组织并清理订阅"""
    module = _load("migration_0019", "0019orgownerfix_transfer_admin_owned_orgs.py")
    bind = _OrgOwnerBind(
        offenders=[("org-b", "super-1")],
        members={
            "org-b": [
                ("super-1", "active", "super_admin", "2026-01-01"),
                ("admin-2", "active", "admin", "2026-02-01"),
            ],
        },
    )
    monkeypatch.setattr(module.op, "get_bind", lambda: bind)

    module.upgrade()

    assert bind.params_for("DELETE FROM organizations", "org_id") == ["org-b"]
    assert bind.params_for("DELETE FROM subscriptions", "org_id") == ["org-b"]
    assert not bind.params_for("UPDATE organizations SET owner_user_id", "owner")
    assert set(bind.params_for(
        "UPDATE users SET authz_version = authz_version + 1", "user_id",
    )) == {"admin-2", "super-1"}


def test_org_owner_migration_downgrade_is_noop(monkeypatch):
    """0019 downgrade：数据修复不可逆，空操作"""
    module = _load("migration_0019", "0019orgownerfix_transfer_admin_owned_orgs.py")
    bind = _OrgOwnerBind(offenders=[("org-a", "admin-1")], members={})
    monkeypatch.setattr(module.op, "get_bind", lambda: bind)

    module.downgrade()

    assert bind.calls == []
