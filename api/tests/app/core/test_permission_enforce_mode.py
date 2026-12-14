# -*- coding: utf-8 -*-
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


def test_invalid_mode_falls_back_to_off(monkeypatch):
    """非法取值回落到关闭，避免误开启"""
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "yes-please")
    assert get_permission_enforce_mode() is PermissionEnforceMode.OFF


def test_invalid_mode_warns_once(monkeypatch, caplog):
    """非法取值只告警一次，避免请求期刷屏"""
    monkeypatch.setattr(features, "_invalid_permission_mode_warned", False)
    monkeypatch.setenv("PERMISSION_ENFORCE_MODE", "yes-please")
    caplog.set_level(logging.WARNING, logger=features.__name__)
    assert get_permission_enforce_mode() is PermissionEnforceMode.OFF
    assert get_permission_enforce_mode() is PermissionEnforceMode.OFF
    assert caplog.text.count("invalid PERMISSION_ENFORCE_MODE") == 1
