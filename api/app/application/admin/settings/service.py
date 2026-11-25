#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""系统设置服务(仅超级管理员可写)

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
    get_login_brand_lines,
    get_nav_settings,
    is_config_override_path,
    refresh_system_settings_overlay,
    set_overrides,
)

logger = logging.getLogger(__name__)

# LOGO 允许 data URL 或 http(s) 直链, 上限约 512KB(避免 JSONB 行过大)
_MAX_LOGO_CHARS = 512 * 1024
_MAX_NAME_CHARS = 64
# 名称中禁止控制字符(保留中文/空格/常见符号)
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")

_ALLOWED_KEYS = set(BRAND_KEYS)


class SystemSettingsService:
    """系统设置服务"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    # ==================== 读取 ====================

    async def get_public_settings(self) -> Dict[str, Any]:
        """公开只读视图(品牌 + 侧边栏显隐), 登录页/侧边栏免鉴权使用"""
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
        }

    async def get_admin_settings(self) -> Dict[str, Any]:
        """管理端视图: 全部覆盖项 + 当前生效值"""
        async with self._uow_factory() as uow:
            overrides = await uow.system_setting.get_all()
        set_overrides(overrides)
        return {
            "overrides": overrides,
            "effective": {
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
            },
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
        logger.info(
            f"系统设置已更新: 写入{len(to_set)}项/删除{len(to_delete)}项, "
            f"version={version or '-'}, by={updated_by or '-'}"
        )
        return {
            "overrides": latest,
            "effective": {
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
            },
        }

    def _validate(self, values: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        """校验并拆分写入项/删除项(非法键直接拒绝, 避免脏配置落库)"""
        if not isinstance(values, dict):
            raise BadRequestError("系统设置格式错误, 应为键值对象")

        to_set: Dict[str, Any] = {}
        to_delete: List[str] = []

        for key, value in values.items():
            if not isinstance(key, str) or not key.strip():
                raise BadRequestError("系统设置键不能为空")
            key = key.strip()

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

            raise BadRequestError(f"不支持的设置项: {key}")

        return to_set, to_delete

    @staticmethod
    def _is_empty(value: Any) -> bool:
        """空值语义: None / 空串 / 空对象 / 空数组 = 删除覆盖项"""
        return value is None or value == "" or value == {} or value == []

    def _validate_brand_value(self, key: str, value: Any) -> Any:
        """品牌/导航键取值校验"""
        if key in (KEY_APP_NAME, KEY_APP_NICKNAME, KEY_APP_CREATOR):
            if not isinstance(value, str):
                raise BadRequestError(f"{key} 必须为字符串")
            text = value.strip()
            if not text:
                raise BadRequestError(f"{key} 不能为空")
            if len(text) > _MAX_NAME_CHARS:
                raise BadRequestError(f"{key} 长度不能超过{_MAX_NAME_CHARS}个字符")
            if _CONTROL_CHARS.search(text):
                raise BadRequestError(f"{key} 不能包含控制字符")
            return text

        if key in (KEY_APP_LOGO, KEY_APP_LOGO_DARK, KEY_APP_BANNER, KEY_APP_BANNER_DARK):
            return self._validate_image_value(key, value)

        if key == KEY_APP_HEADER_MODE:
            if not isinstance(value, str) or value.strip() not in HEADER_MODES:
                raise BadRequestError(f"app_header_mode 仅支持: {', '.join(HEADER_MODES)}")
            return value.strip()

        if key == KEY_LOGIN_BRAND_LINES:
            return self._validate_login_brand_lines(value)

        # KEY_UI_NAV: 与当前生效值深合并, 支持前端只提交变更项
        if not isinstance(value, dict):
            raise BadRequestError("ui_nav 必须为对象")
        allowed_nav = {"knowledge", "skills", "plugins", "more", "more_items"}
        unknown = set(value.keys()) - allowed_nav
        if unknown:
            raise BadRequestError(f"不支持的导航显隐配置: {','.join(sorted(unknown))}")
        merged = get_nav_settings()
        for nav_key in ("knowledge", "skills", "plugins", "more"):
            if nav_key in value:
                if not isinstance(value[nav_key], bool):
                    raise BadRequestError(f"ui_nav.{nav_key} 必须为布尔值")
                merged[nav_key] = value[nav_key]
        more_items = value.get("more_items")
        if more_items is not None:
            if not isinstance(more_items, dict):
                raise BadRequestError("ui_nav.more_items 必须为对象")
            for item_key, item_value in more_items.items():
                if not isinstance(item_value, bool):
                    raise BadRequestError(f"ui_nav.more_items.{item_key} 必须为布尔值")
                merged["more_items"][item_key] = item_value
        return merged

    @staticmethod
    def _validate_login_brand_lines(value: Any) -> List[Dict[str, Any]]:
        """登录页标语行校验: 最多N行, 每行文本 + 样式预设"""
        if not isinstance(value, list):
            raise BadRequestError("login_brand_lines 必须为数组")
        if len(value) > LOGIN_BRAND_LINES_MAX:
            raise BadRequestError(f"登录页标语最多{LOGIN_BRAND_LINES_MAX}行")

        lines: List[Dict[str, Any]] = []
        for item in value:
            if not isinstance(item, dict):
                raise BadRequestError("login_brand_lines 每行必须为对象")
            text = item.get("text")
            if not isinstance(text, str):
                raise BadRequestError("标语内容必须为字符串")
            text = text.strip()
            if not text:
                raise BadRequestError("标语内容不能为空")
            if len(text) > LOGIN_BRAND_LINE_TEXT_MAX:
                raise BadRequestError(f"标语内容不能超过{LOGIN_BRAND_LINE_TEXT_MAX}个字符")
            if _CONTROL_CHARS.search(text):
                raise BadRequestError("标语内容不能包含控制字符")
            style = item.get("style", "default")
            if style not in LOGIN_BRAND_LINE_STYLES:
                raise BadRequestError(f"标语样式仅支持: {', '.join(LOGIN_BRAND_LINE_STYLES)}")
            lines.append({"text": text, "style": style})
        return lines

    @staticmethod
    def _validate_image_value(key: str, value: Any) -> str:
        """LOGO/Banner 图片校验(浅色与深色版本共用): 仅允许 data URL 或 http(s) 地址"""
        label = "Banner" if key.startswith(KEY_APP_BANNER) else "LOGO"
        if not isinstance(value, str):
            raise BadRequestError(f"{key} 必须为字符串(data URL 或 http(s) 地址)")
        image = value.strip()
        if not (
            image.startswith("data:image/")
            or image.startswith("http://")
            or image.startswith("https://")
        ):
            raise BadRequestError(f"{label} 仅支持 data:image/... 或 http(s) 图片地址")
        if len(image) > _MAX_LOGO_CHARS:
            raise BadRequestError(f"{label} 体积过大, 请压缩到 512KB 以内")
        return image

    @staticmethod
    def _ensure_json_serializable(key: str, value: Any) -> None:
        """配置覆盖值必须是JSON兼容类型(JSONB落库前提)"""
        try:
            json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            raise BadRequestError(f"设置项 {key} 的值不是合法的JSON类型")
