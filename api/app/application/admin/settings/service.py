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

"""系统设置覆盖项服务

写权限由调用方路由策略决定：高敏系统设置路由仍为超管专属，
资料库默认配额等专用入口可按动作码委托。

职责:
- 读写 system_settings 表中的覆盖项(DB > config.yaml > core/config.py);
- 写入后刷新进程内覆盖快照并递增 Redis 版本号, 其余副本在下个请求自动热更新;
- 对外提供品牌/导航的公开只读视图(登录页/侧边栏消费)。
"""
import json
import logging
import re
from typing import Any, Callable, Dict, List, Tuple

from app.application.errors.exceptions import BadRequestError
from app.domain.ports.storage.uow import IUnitOfWork
from app.core.system_settings import (
    BRAND_KEYS,
    HEADER_MODES,
    KEY_APP_BANNER,
    KEY_APP_BANNER_DARK,
    KEY_APP_CREATOR,
    KEY_APP_HEADER_MODE,
    KEY_APP_LOGO,
    KEY_APP_LOGO_DARK,
    KEY_APP_NAME,
    KEY_APP_NICKNAME,
    KEY_DEFAULT_LOCALE,
    KEY_LOGIN_BRAND_LINES,
    LOGIN_BRAND_LINE_STYLES,
    LOGIN_BRAND_LINE_TEXT_MAX,
    LOGIN_BRAND_LINES_MAX,
    bump_system_settings_version,
    get_all_overrides,
    get_app_banner,
    get_app_banner_dark,
    get_app_creator,
    get_app_header_mode,
    get_app_logo,
    get_app_logo_dark,
    get_app_name,
    get_app_nickname,
    get_default_locale,
    get_login_brand_lines,
    get_nav_settings,
    is_config_override_path,
    refresh_system_settings_overlay,
    set_overrides,
)
from app.core.features import is_i18n_enabled
from app.core.i18n import localized
from app.core.i18n.locale import SUPPORTED_LOCALES

logger = logging.getLogger(__name__)

# LOGO 允许 data URL 或 http(s) 直链, 上限约 512KB(避免 JSONB 行过大)
_MAX_LOGO_CHARS = 512 * 1024
_MAX_NAME_CHARS = 64
# 名称中禁止控制字符(保留中文/空格/常见符号)
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")

_ALLOWED_KEYS = set(BRAND_KEYS)
_PROTECTED_KEYS = {"auth.smtp"}


class SystemSettingsService:
    """系统设置服务"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ==================== 读取 ====================

    @staticmethod
    def _effective_ui_settings() -> Dict[str, Any]:
        """当前生效的前端展示配置(品牌 + 导航 + 语言)"""
        return {
            "app_name": get_app_name(),
            "app_nickname": get_app_nickname(),
            "app_creator": get_app_creator(),
            "app_logo": get_app_logo(),
            "app_logo_dark": get_app_logo_dark(),
            "app_header_mode": get_app_header_mode(),
            "app_banner": get_app_banner(),
            "app_banner_dark": get_app_banner_dark(),
            "login_brand_lines": get_login_brand_lines(),
            "nav": get_nav_settings(),
            "default_locale": get_default_locale(),
            "i18n_enabled": is_i18n_enabled(),
        }

    async def get_public_settings(self) -> Dict[str, Any]:
        """公开只读视图(品牌 + 侧边栏显隐 + 语言), 登录页/侧边栏免鉴权使用"""
        return self._effective_ui_settings()

    async def get_admin_settings(self) -> Dict[str, Any]:
        """管理端视图: 全部覆盖项 + 当前生效值"""
        async with self._uow_factory() as uow:
            overrides = await uow.system_setting.get_all()
        overrides.pop("auth.smtp", None)
        set_overrides(overrides)
        return {
            "overrides": overrides,
            "effective": self._effective_ui_settings(),
        }

    # ==================== 写入 ====================

    async def update_settings(self, values: Dict[str, Any], updated_by: str | None) -> Dict[str, Any]:
        """批量更新覆盖项(空值=删除该项, 回退到 config.yaml/默认值)

        Args:
            values: {key: value}; 支持的 key 见 BRAND_KEYS 与 config.yaml 点分路径
            updated_by: 操作人id(审计字段)
        """
        to_set, to_delete = self._validate(values)

        async with self._uow_factory() as uow:
            await uow.system_setting.upsert_many(to_set, updated_by)
            await uow.system_setting.delete_many(to_delete)

        # 先递增版本号(通知其他副本), 再强制回读全量刷新本进程快照
        await bump_system_settings_version()
        version = await refresh_system_settings_overlay(force=True)
        latest = get_all_overrides()
        latest.pop("auth.smtp", None)
        logger.info(
            f"system settings updated: wrote {len(to_set)} items / deleted {len(to_delete)} items, "
            f"version={version or '-'}, by={updated_by or '-'}"
        )
        return {
            "overrides": latest,
            "effective": self._effective_ui_settings(),
        }

    def _validate(self, values: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        """校验并拆分写入项/删除项(非法键直接拒绝, 避免脏配置落库)"""
        if not isinstance(values, dict):
            raise BadRequestError("Invalid system settings format, a key-value object is expected")

        to_set: Dict[str, Any] = {}
        to_delete: List[str] = []

        for key, value in values.items():
            if not isinstance(key, str) or not key.strip():
                raise BadRequestError("The system settings key cannot be empty")
            key = key.strip()

            if key in _PROTECTED_KEYS:
                raise BadRequestError("This setting must be managed through the protected email configuration API")

            if key in _ALLOWED_KEYS:
                if self._is_empty(value):
                    to_delete.append(key)
                    continue
                to_set[key] = self._validate_brand_value(key, value)
                continue

            if is_config_override_path(key):
                if value is None:
                    to_delete.append(key)
                    continue
                self._ensure_json_serializable(key, value)
                to_set[key] = value
                continue

            raise BadRequestError(localized("Unsupported setting: {key}", key=key))

        return to_set, to_delete

    @staticmethod
    def _is_empty(value: Any) -> bool:
        """空值语义: None / 空串 / 空对象 / 空数组 = 删除覆盖项"""
        return value is None or value == "" or value == {} or value == []

    def _validate_brand_value(self, key: str, value: Any) -> Any:
        """品牌/导航键取值校验"""
        if key in (KEY_APP_NAME, KEY_APP_NICKNAME, KEY_APP_CREATOR):
            if not isinstance(value, str):
                raise BadRequestError(localized("{key} must be a string", key=key))
            text = value.strip()
            if not text:
                raise BadRequestError(localized("{key} cannot be empty", key=key))
            if len(text) > _MAX_NAME_CHARS:
                raise BadRequestError(localized("{key} cannot be longer than {_MAX_NAME_CHARS} characters", key=key, _MAX_NAME_CHARS=_MAX_NAME_CHARS))
            if _CONTROL_CHARS.search(text):
                raise BadRequestError(localized("{key} cannot contain control characters", key=key))
            return text

        if key in (KEY_APP_LOGO, KEY_APP_LOGO_DARK, KEY_APP_BANNER, KEY_APP_BANNER_DARK):
            return self._validate_image_value(key, value)

        if key == KEY_APP_HEADER_MODE:
            if not isinstance(value, str) or value.strip() not in HEADER_MODES:
                raise BadRequestError(localized("app_header_mode only supports: {join}", join=', '.join(HEADER_MODES)))
            return value.strip()

        if key == KEY_DEFAULT_LOCALE:
            if not isinstance(value, str) or value.strip() not in SUPPORTED_LOCALES:
                raise BadRequestError(localized("default_locale only supports: {join}", join=', '.join(SUPPORTED_LOCALES)))
            return value.strip()

        if key == KEY_LOGIN_BRAND_LINES:
            return self._validate_login_brand_lines(value)

        # KEY_UI_NAV: 与当前生效值深合并, 支持前端只提交变更项
        if not isinstance(value, dict):
            raise BadRequestError("ui_nav must be an object")
        allowed_nav = {"knowledge", "skills", "plugins", "more", "more_items"}
        unknown = set(value.keys()) - allowed_nav
        if unknown:
            raise BadRequestError(localized("Unsupported navigation visibility settings: {join}", join=','.join(sorted(unknown))))
        merged = get_nav_settings()
        for nav_key in ("knowledge", "skills", "plugins", "more"):
            if nav_key in value:
                if not isinstance(value[nav_key], bool):
                    raise BadRequestError(localized("ui_nav.{nav_key} must be a boolean", nav_key=nav_key))
                merged[nav_key] = value[nav_key]
        more_items = value.get("more_items")
        if more_items is not None:
            if not isinstance(more_items, dict):
                raise BadRequestError("ui_nav.more_items must be an object")
            for item_key, item_value in more_items.items():
                if not isinstance(item_value, bool):
                    raise BadRequestError(localized("ui_nav.more_items.{item_key} must be a boolean", item_key=item_key))
                merged["more_items"][item_key] = item_value
        return merged

    @staticmethod
    def _validate_login_brand_lines(value: Any) -> List[Dict[str, Any]]:
        """登录页标语行校验: 最多N行, 每行文本 + 样式预设"""
        if not isinstance(value, list):
            raise BadRequestError("login_brand_lines must be an array")
        if len(value) > LOGIN_BRAND_LINES_MAX:
            raise BadRequestError(localized("The login page supports at most {LOGIN_BRAND_LINES_MAX} tagline lines", LOGIN_BRAND_LINES_MAX=LOGIN_BRAND_LINES_MAX))

        lines: List[Dict[str, Any]] = []
        for item in value:
            if not isinstance(item, dict):
                raise BadRequestError("Each item of login_brand_lines must be an object")
            text = item.get("text")
            if not isinstance(text, str):
                raise BadRequestError("The tagline text must be a string")
            text = text.strip()
            if not text:
                raise BadRequestError("The tagline text cannot be empty")
            if len(text) > LOGIN_BRAND_LINE_TEXT_MAX:
                raise BadRequestError(localized("The tagline text cannot exceed {LOGIN_BRAND_LINE_TEXT_MAX} characters", LOGIN_BRAND_LINE_TEXT_MAX=LOGIN_BRAND_LINE_TEXT_MAX))
            if _CONTROL_CHARS.search(text):
                raise BadRequestError("The tagline text cannot contain control characters")
            style = item.get("style", "default")
            if style not in LOGIN_BRAND_LINE_STYLES:
                raise BadRequestError(localized("Tagline styles only support: {join}", join=', '.join(LOGIN_BRAND_LINE_STYLES)))
            lines.append({"text": text, "style": style})
        return lines

    @staticmethod
    def _validate_image_value(key: str, value: Any) -> str:
        """LOGO/Banner 图片校验(浅色与深色版本共用): 仅允许 data URL 或 http(s) 地址"""
        label = "Banner" if key.startswith(KEY_APP_BANNER) else "LOGO"
        if not isinstance(value, str):
            raise BadRequestError(localized("{key} must be a string (a data URL or http(s) address)", key=key))
        image = value.strip()
        if not (
            image.startswith("data:image/")
            or image.startswith("http://")
            or image.startswith("https://")
        ):
            raise BadRequestError(localized("{label} only supports data:image/... or http(s) image addresses", label=label))
        if len(image) > _MAX_LOGO_CHARS:
            raise BadRequestError(localized("{label} is too large, please compress it to 512KB or less", label=label))
        return image

    @staticmethod
    def _ensure_json_serializable(key: str, value: Any) -> None:
        """配置覆盖值必须是JSON兼容类型(JSONB落库前提)"""
        try:
            json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            raise BadRequestError(localized("The value of setting {key} is not a valid JSON type", key=key))
