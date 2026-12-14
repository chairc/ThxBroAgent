# -*- coding: utf-8 -*-
"""迁移 0015 / 0016 数据变更契约测试。

迁移脚本不在应用包内，无法随应用测试自然导入；这里按文件加载并以记录型
连接断言 upgrade / downgrade 对目录、模板与退役码的实际数据操作，防止
后续改动迁移脚本时静默破坏组织模板或退役码收敛。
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
