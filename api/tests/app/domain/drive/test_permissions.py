#!/usr/bin/env python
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

"""文件库权限规则单元测试。"""
from app.domain.drive.services.permissions import (
    can_write,
    has_permission,
    is_owner,
    normalize_permission,
    resolve_permission,
)


def test_owner_always_has_highest_permission():
    assert resolve_permission("u1", "u1") == "owner"
    assert resolve_permission("u1", "u1", direct_permission="viewer") == "owner"


def test_editor_beats_viewer():
    assert resolve_permission("owner", "u2", "viewer", "editor") == "editor"
    assert resolve_permission("owner", "u2", "editor", "viewer") == "editor"


def test_inherited_permission_without_direct_share():
    assert resolve_permission("owner", "u2", None, "viewer") == "viewer"


def test_no_permission_returns_none():
    assert resolve_permission("owner", "u2") is None
    assert resolve_permission("owner", "u2", "invalid", None) is None


def test_normalize_permission_rejects_unknown():
    assert normalize_permission("owner") == "owner"
    assert normalize_permission("admin") is None
    assert normalize_permission(None) is None


def test_has_permission_uses_rank():
    assert has_permission("owner", "editor") is True
    assert has_permission("editor", "editor") is True
    assert has_permission("viewer", "editor") is False
    assert has_permission(None, "viewer") is False


def test_can_write_and_is_owner():
    assert can_write("editor") is True
    assert can_write("owner") is True
    assert can_write("viewer") is False
    assert is_owner("owner") is True
    assert is_owner("editor") is False
