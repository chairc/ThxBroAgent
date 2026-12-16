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

"""权限边界与退役码收口测试。

边界口径：RBAC 只覆盖管理端路由；会话 / 资料库 / Bot 等业务对象仍由
服务归属与 ACL 判定，不能靠持有动作码越权访问他人资源。
"""
import pathlib
import re

import pytest

from app.interfaces.http.authz.policy import ROUTE_POLICIES

_API_APP = pathlib.Path(__file__).resolve().parents[4] / "app"
_UI_SRC = pathlib.Path(__file__).resolve().parents[5] / "ui" / "src"
_ALEMBIC = pathlib.Path(__file__).resolve().parents[4] / "alembic" / "versions"

_RETIRED_CODES = (
    "session.create",
    "session.manage",
    "library.read",
    "library.write",
    "library.share",
    # asset.bot.write 已由迁移 0023 重新启用为前台 Bot 写码
    "asset.bot.publish",
    "admin.organizations.write",
    "admin.permissions.write",
    "admin.content.write",
)

_BUSINESS_OBJECT_ROUTES = (
    ("GET", "/sessions/{session_id}"),
    ("GET", "/drive/entries/{entry_id}"),
    ("GET", "/bots/{bot_id}"),
)


def test_retired_codes_are_not_used_by_route_policies():
    """退役码不得再出现在路由策略中"""
    codes = {policy.code for policy in ROUTE_POLICIES.values()}
    assert not (codes & set(_RETIRED_CODES))


def test_business_object_routes_are_not_policed():
    """业务对象路由不进入 RBAC 策略表，归属 / ACL 仍由应用服务承担"""
    for key in _BUSINESS_OBJECT_ROUTES:
        assert key not in ROUTE_POLICIES, key


@pytest.mark.parametrize("root", [_API_APP, _UI_SRC])
def test_retired_codes_absent_from_source(root):
    """后端 / 前端源码不再引用退役权限码"""
    pattern = re.compile(
        r"[\"'](?:" + "|".join(re.escape(code) for code in _RETIRED_CODES) + r")[\"']",
    )
    offenders: list[str] = []
    for path in root.rglob("*"):
        if path.suffix not in {".py", ".ts", ".tsx"}:
            continue
        if "alembic" in path.parts:
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path))
    assert offenders == []


def test_migrations_declare_every_retired_code():
    """退役码必须在迁移中显式声明，保证可审计与可回滚"""
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in _ALEMBIC.glob("*.py")
    )
    missing = [code for code in _RETIRED_CODES if f'"{code}"' not in sources]
    assert missing == []
