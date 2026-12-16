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

"""接口 RBAC 鉴权模式开关测试。"""
import logging

from app.core import features
from app.core.features import PermissionEnforceMode, get_permission_enforce_mode


def test_default_mode_is_on(monkeypatch):
    """未设置时默认开启，权限系统默认生效"""
    monkeypatch.delenv("PERMISSION_ENFORCE_MODE", raising=False)
    assert get_permission_enforce_mode() is PermissionEnforceMode.ON


def test_shadow_and_on_are_parsed(monkeypatch):
    """合法取值按枚举解析"""
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "shadow")
    assert get_permission_enforce_mode() is PermissionEnforceMode.SHADOW
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "on")
    assert get_permission_enforce_mode() is PermissionEnforceMode.ON


def test_invalid_mode_falls_back_to_on(monkeypatch):
    """非法取值同样按开启处理，配置错误不得 fail-open"""
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "yes-please")
    assert get_permission_enforce_mode() is PermissionEnforceMode.ON


def test_off_mode_is_retired(monkeypatch):
    """`off` 已退役，显式设置也按开启处理"""
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "off")
    assert get_permission_enforce_mode() is PermissionEnforceMode.ON


def test_only_shadow_and_on_are_valid_modes():
    """启动自检口径：只允许 shadow / on，不存在关闭态"""
    assert {mode.value for mode in PermissionEnforceMode} == {"shadow", "on"}


def test_invalid_mode_warns_once(monkeypatch, caplog):
    """非法取值只告警一次，避免请求期刷屏"""
    monkeypatch.setattr(features, "_invalid_permission_mode_warned", False)
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "yes-please")
    caplog.set_level(logging.WARNING, logger=features.__name__)
    assert get_permission_enforce_mode() is PermissionEnforceMode.ON
    assert get_permission_enforce_mode() is PermissionEnforceMode.ON
    assert caplog.text.count("invalid PERMISSION_ENFORCE_MODE") == 1
