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

"""系统设置运行时覆盖层(DB > config.yaml > core/config.py)

配置优先级:
1. 数据库 system_settings 表(超级管理员经后台修改, 可下发到多副本)
2. config.yaml 文件(运维可直接编辑, 修改即生效)
3. core/config.py 中的字段默认值

覆盖层只负责"运行期读取":
- 品牌/导航键(app_name/app_nickname/app_creator/app_logo/app_logo_dark/
  app_header_mode/app_banner/app_banner_dark/login_brand_lines/ui_nav/
  default_locale)供前后端展示使用;
- 点分路径键(如 agent_config.max_iterations)在 FileAppConfigRepository.load()
  时叠加到 YAML 配置模型上, save() 时写保护还原文件原值。

多副本一致性:
- 管理端保存后 INCR Redis 版本号;
- 各副本在 get_agent_service() 的配置签名校验处调用
  refresh_system_settings_overlay(), 版本变化即重读 DB, 无需重启进程;
- Redis 异常时退化为仅本进程内已加载的覆盖值(最终一致兜底=进程重启)。
"""
import logging
from typing import Any, Dict, Optional

from app.core.config import get_settings
from app.core.i18n.locale import DEFAULT_LOCALE, normalize_locale

logger = logging.getLogger(__name__)

# 品牌与导航类键(非 config.yaml 点分路径)
KEY_APP_NAME = "app_name"
KEY_APP_NICKNAME = "app_nickname"
KEY_APP_CREATOR = "app_creator"
KEY_APP_LOGO = "app_logo"
KEY_APP_LOGO_DARK = "app_logo_dark"
KEY_APP_HEADER_MODE = "app_header_mode"
KEY_APP_BANNER = "app_banner"
KEY_APP_BANNER_DARK = "app_banner_dark"
KEY_LOGIN_BRAND_LINES = "login_brand_lines"
KEY_UI_NAV = "ui_nav"
KEY_DEFAULT_LOCALE = "default_locale"

# 品牌/导航键集合: 值为空时表示"回退到 config.yaml / 代码默认值"
BRAND_KEYS = (
    KEY_APP_NAME,
    KEY_APP_NICKNAME,
    KEY_APP_CREATOR,
    KEY_APP_LOGO,
    KEY_APP_LOGO_DARK,
    KEY_APP_HEADER_MODE,
    KEY_APP_BANNER,
    KEY_APP_BANNER_DARK,
    KEY_LOGIN_BRAND_LINES,
    KEY_UI_NAV,
    KEY_DEFAULT_LOCALE,
)

# 登录页标语行样式: default=常规(正文小字) / subtle=弱化(辅助小字) / accent=强调(主题色)
LOGIN_BRAND_LINE_STYLES = ("default", "subtle", "accent")
LOGIN_BRAND_LINES_MAX = 6
LOGIN_BRAND_LINE_TEXT_MAX = 200

# 登录页标语默认值: 默认留空(未配置时登录页不展示标语行, 避免刷新时闪现默认文案)
DEFAULT_LOGIN_BRAND_LINES = ()

# 侧边栏标题样式: icon=图标+平台名称(默认), banner=单张 Banner 图片
HEADER_MODES = ("icon", "banner")
HEADER_MODE_DEFAULT = "icon"

# 允许经 DB 覆盖的 config.yaml 顶层配置段
# 仅收录"运行期读取/可热重建"的段:
# - agent_config / search_config / tool_* / idempotent_* / file_presentation_config:
#   由AgentService构建期读取, 版本号变化即热重建;
# - auth_config: 每次请求实时读取;
# - automation_config: TaskScheduler按需读取;
# 进程启动期固化项(SECRET_KEY/DB/SSO/沙箱资源/session_prompt_cache单例等)不在此列,
# 避免出现"改了不生效"的误导性入口。
CONFIG_OVERRIDE_ROOTS = frozenset({
    "agent_config",
    "search_config",
    "file_presentation_config",
    "tool_cache_config",
    "idempotent_tool_dedup_config",
    "tool_execution_config",
    "automation_config",
    "auth_config",
    "library_config",
})

# 导航显隐默认值(未配置时全部展示, 与改造前行为一致)
NAV_DEFAULTS: Dict[str, Any] = {
    "knowledge": True,
    "skills": True,
    "plugins": True,
    "more": True,
    "more_items": {},
}

# 系统设置版本号(多副本共享, 任一副本 INCR 全局可见)
SYSTEM_SETTINGS_VERSION_KEY = "system_settings_version"

# 进程内覆盖值快照(仅由 refresh_system_settings_overlay/set_overrides 写入)
_overrides: Dict[str, Any] = {}
# 已加载的远端版本号; None 表示本进程尚未成功加载过
_loaded_version: Optional[str] = None


def get_all_overrides() -> Dict[str, Any]:
    """返回当前进程内全部覆盖值(只读副本)"""
    return dict(_overrides)


def get_override(key: str, default: Any = None) -> Any:
    """读取单个覆盖值

    Args:
        key: 点分覆盖键
        default: 不存在或为空时返回的默认值

    Returns:
        Any: 覆盖值或默认值
    """
    value = _overrides.get(key)
    return default if value in (None, "") else value


def _as_text(value: Any) -> str:
    """将覆盖值收敛为去空白字符串(非字符串返回空串)"""
    if isinstance(value, str):
        return value.strip()
    return ""


def get_app_name() -> str:
    """生效的平台名称(DB > config.yaml/APP_NAME > 代码默认值)"""
    return _as_text(_overrides.get(KEY_APP_NAME)) or get_settings().app_name


def get_app_nickname() -> str:
    """生效的智能体昵称(DB > .env/APP_NICKNAME > 代码默认值)"""
    return _as_text(_overrides.get(KEY_APP_NICKNAME)) or get_settings().app_nickname


def get_app_creator() -> str:
    """生效的创建方名称(DB > .env > 代码默认值)"""
    return _as_text(_overrides.get(KEY_APP_CREATOR)) or get_settings().app_creator


def get_app_logo() -> str:
    """生效的浅色 LOGO(data URL 或 http(s) 地址; 未配置返回空串由前端回退默认图标)"""
    return _as_text(_overrides.get(KEY_APP_LOGO))


def get_app_logo_dark() -> str:
    """生效的深色 LOGO(未配置返回空串, 前端深色外观下回退浅色 LOGO)"""
    return _as_text(_overrides.get(KEY_APP_LOGO_DARK))


def get_app_header_mode() -> str:
    """侧边栏标题样式: icon(图标+文字) / banner(单张图片), 非法值回退 icon"""
    value = _as_text(_overrides.get(KEY_APP_HEADER_MODE))
    return value if value in HEADER_MODES else HEADER_MODE_DEFAULT


def get_app_banner() -> str:
    """生效的浅色侧边栏 Banner 图片(data URL 或 http(s) 地址; 未配置返回空串)"""
    return _as_text(_overrides.get(KEY_APP_BANNER))


def get_app_banner_dark() -> str:
    """生效的深色侧边栏 Banner 图片(未配置返回空串, 前端深色外观下回退浅色 Banner)"""
    return _as_text(_overrides.get(KEY_APP_BANNER_DARK))


def get_login_brand_lines() -> list:
    """生效的登录页标语行(内容 + 样式预设)

    未配置时返回空列表(登录页不展示标语); 单项文本为空则跳过,
    样式非法值回退 default, 避免脏配置导致登录页渲染异常。
    """
    raw = _overrides.get(KEY_LOGIN_BRAND_LINES)
    if not isinstance(raw, list):
        return [dict(line) for line in DEFAULT_LOGIN_BRAND_LINES]

    lines = []
    for item in raw[:LOGIN_BRAND_LINES_MAX]:
        if not isinstance(item, dict):
            continue
        text = _as_text(item.get("text"))[:LOGIN_BRAND_LINE_TEXT_MAX]
        if not text:
            continue
        style = item.get("style")
        if style not in LOGIN_BRAND_LINE_STYLES:
            style = "default"
        lines.append({"text": text, "style": style})
    return lines


def get_nav_settings() -> Dict[str, Any]:
    """生效的侧边栏显隐配置(与默认值深合并, 缺省项保持展示)"""
    raw = _overrides.get(KEY_UI_NAV)
    merged = {
        "knowledge": NAV_DEFAULTS["knowledge"],
        "skills": NAV_DEFAULTS["skills"],
        "plugins": NAV_DEFAULTS["plugins"],
        "more": NAV_DEFAULTS["more"],
        "more_items": dict(NAV_DEFAULTS["more_items"]),
    }
    if isinstance(raw, dict):
        for key in ("knowledge", "skills", "plugins", "more"):
            if isinstance(raw.get(key), bool):
                merged[key] = raw[key]
        more_items = raw.get("more_items")
        if isinstance(more_items, dict):
            for key, value in more_items.items():
                if isinstance(value, bool):
                    merged["more_items"][key] = value
    return merged


def get_default_locale() -> str:
    """生效的默认语言(DB > 出厂 en-US; 非法值回退出厂默认)"""
    return normalize_locale(_as_text(_overrides.get(KEY_DEFAULT_LOCALE))) or DEFAULT_LOCALE


def config_override_paths() -> Dict[str, Any]:
    """返回可叠加到 config.yaml 的点分路径覆盖项

    过滤规则: 顶层段必须在 CONFIG_OVERRIDE_ROOTS 内, 且路径中不得出现 api_key
    (密钥仍由 .env 独管, 避免经 DB 泄漏/绕过写保护)。
    """
    result: Dict[str, Any] = {}
    for path, value in _overrides.items():
        parts = path.split(".")
        if len(parts) < 2 or parts[0] not in CONFIG_OVERRIDE_ROOTS:
            continue
        if any("api_key" == part.lower() for part in parts):
            continue
        result[path] = value
    return result


def is_config_override_path(path: str) -> bool:
    """判断点分路径是否允许作为 config.yaml 覆盖项

    Args:
        path: 点分路径

    Returns:
        bool: 顶层段在白名单内且不含 api_key 时返回 True
    """
    parts = path.split(".")
    if len(parts) < 2 or parts[0] not in CONFIG_OVERRIDE_ROOTS:
        return False
    return not any("api_key" == part.lower() for part in parts)


def set_path(root: Dict[str, Any], path: str, value: Any) -> bool:
    """按点分路径写入嵌套字典

    Args:
        root: 目标字典
        path: 点分路径
        value: 写入值

    Returns:
        bool: 写入成功返回 True；中间层缺失或非字典返回 False
    """
    parts = path.split(".")
    node: Any = root
    for part in parts[:-1]:
        node = node.get(part) if isinstance(node, dict) else None
        if not isinstance(node, dict):
            return False
    if not isinstance(node, dict):
        return False
    node[parts[-1]] = value
    return True


def apply_app_config_overrides(app_config: Any) -> Any:
    """把数据库覆盖项叠加到 AppConfig

    Args:
        app_config: 原始 AppConfig

    Returns:
        AppConfig: 叠加后的配置；无覆盖或失败时返回原对象
    """
    paths = config_override_paths()
    if not paths:
        return app_config
    try:
        from app.domain.app_config.models.app_config import AppConfig

        data = app_config.model_dump(mode="json")
        applied = False
        for path, value in paths.items():
            if set_path(data, path, value):
                applied = True
        if not applied:
            return app_config
        return AppConfig.model_validate(data)
    except Exception as e:
        logger.error(f"Applying DB config overrides failed, reverted to original config.yaml values: {e}")
        return app_config


def set_overrides(values: Dict[str, Any]) -> None:
    """替换进程内覆盖值快照

    Args:
        values: 新的覆盖键值对

    Returns:
        None
    """
    global _overrides
    _overrides = dict(values or {})


async def get_system_settings_version() -> str:
    """读取系统设置版本号(Redis异常返回空串, 不影响主流程)"""
    try:
        from app.infrastructure.storage.redis import get_redis

        version = await get_redis().client.get(SYSTEM_SETTINGS_VERSION_KEY)
        return str(version) if version is not None else "0"
    except Exception as e:
        logger.warning(f"System settings version read failed (degraded to values loaded in this process): {e}")
        return ""


async def bump_system_settings_version() -> None:
    """递增系统设置版本号(多副本热更新信号, 静默失败)"""
    try:
        from app.infrastructure.storage.redis import get_redis

        await get_redis().client.incr(SYSTEM_SETTINGS_VERSION_KEY)
        logger.info("System settings version bumped (all replicas will reload DB config)")
    except Exception as e:
        logger.warning(f"System settings version bump failed (process restart as fallback): {e}")


async def refresh_system_settings_overlay(force: bool = False) -> str:
    """按版本号增量刷新进程内覆盖快照

    Returns:
        当前生效的远端版本号(Redis异常时为空串)

    说明:
    - 版本号未变化时零DB开销, 适合在每个请求的配置签名校验处调用;
    - force=True 用于启动初始化/管理端保存后强制回读;
    - DB异常时保留旧快照并返回版本号, 下次调用继续尝试
    """
    global _overrides, _loaded_version

    remote = await get_system_settings_version()
    if not force and _loaded_version is not None and remote == _loaded_version:
        return remote

    try:
        from app.infrastructure.storage.postgres import get_uow

        async with get_uow() as uow:
            values = await uow.system_setting.get_all()
    except Exception as e:
        logger.warning(f"System settings load failed (keeping already-loaded override values): {e}")
        return remote

    _overrides = dict(values or {})
    _loaded_version = remote
    logger.info(f"System settings loaded: {len(_overrides)} items (version={remote or '-'})")
    return remote
