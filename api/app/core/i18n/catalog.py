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

"""语言词典加载与翻译

词典是纯数据（`locales/*.json`），进程内只加载一次并只读缓存：
`<locale>.json` 的 `source` 以**英文模板**为键、目标语言模板为值，
与 gettext 的 msgid 语义一致，代码里只维护英文源文案。

带参数的动态文案把英文模板与参数一起交给异常对象，出口处按请求语言取模板
再渲染；缺词条时回落英文并告警，同一词条仅告警一次。
"""
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from app.core.i18n.locale import DEFAULT_LOCALE, SOURCE_LOCALE, normalize_locale

logger = logging.getLogger(__name__)

_LOCALES_DIR = Path(__file__).resolve().parent / "locales"

# 已告警的去重标识集合
_warned: set[str] = set()


class _SafeParams(dict):
    """占位符参数容器：缺失的键保持 `{name}` 原样，不抛 `KeyError`"""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _warn_once(token: str, message: str) -> None:
    """同一 token 只告警一次，避免请求期日志刷屏

    Args:
        token: 去重标识
        message: 告警内容
    """
    if token in _warned:
        return
    _warned.add(token)
    logger.warning(message)


@lru_cache(maxsize=None)
def _load_catalog(locale: str) -> dict[str, str]:
    """加载指定语言的词典（只读缓存，缺失或损坏时降级为空词典）

    Args:
        locale: 受支持语言

    Returns:
        英文模板到目标语言模板的映射
    """
    path = _LOCALES_DIR / f"{locale}.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _warn_once(f"catalog:{locale}", f"i18n catalog unavailable: {path} ({exc})")
        return {}
    source = raw.get("source")
    return dict(source) if isinstance(source, dict) else {}


def render_template(template: str, params: Mapping[str, Any] | None = None) -> str:
    """按参数渲染占位符模板

    Args:
        template: 含 `{name}` 占位符的模板
        params: 占位符取值

    Returns:
        渲染结果；模板非法或参数不是字符串时返回模板原文
    """
    if not params:
        return template
    try:
        return template.format_map(_SafeParams({key: str(value) for key, value in params.items()}))
    except (ValueError, IndexError):
        return template


class TranslatedText(str):
    """携带英文源模板与参数的字符串

    作为普通字符串使用时等于英文渲染结果（日志、`str(e)` 均可用）；
    统一出口按请求语言重新渲染，便于带参数的动态文案也能本地化。

    Attributes:
        source: 英文源模板
        params: 占位符取值
    """

    __slots__ = ("source", "params")

    def __new__(cls, source: str, params: Mapping[str, Any] | None = None) -> "TranslatedText":
        """用英文源模板与参数构造

        Args:
            source: 英文源模板
            params: 占位符取值
        """
        instance = super().__new__(cls, render_template(source, params))
        instance.source = source
        instance.params = dict(params or {})
        return instance


def localized(source: str, /, **params: Any) -> TranslatedText:
    """构造可本地化的动态文案

    Args:
        source: 英文源模板，如 `Session [{session_id}] not found`
        **params: 占位符取值

    Returns:
        携带模板与参数的字符串
    """
    return TranslatedText(source, params)


def translate_source(
        source: str,
        locale: str | None = None,
        params: Mapping[str, Any] | None = None,
) -> str:
    """把英文源文案渲染为目标语言文案

    Args:
        source: 英文源模板（代码中的原文，可含 `{name}` 占位符）
        locale: 目标语言，缺省按 `DEFAULT_LOCALE`
        params: 占位符取值

    Returns:
        目标语言文案；源语言、无法识别的语言或缺词条时为英文源渲染结果
    """
    target = normalize_locale(locale) or DEFAULT_LOCALE
    if target == SOURCE_LOCALE:
        return render_template(source, params)
    template = _load_catalog(target).get(source)
    if template is None:
        _warn_once(f"source:{target}:{source}", f"i18n source text missing: locale={target} source={source!r}")
        template = source
    return render_template(template, params)


def clear_catalog_cache() -> None:
    """清空词典缓存与告警去重状态（供测试替换词典后重新加载）"""
    _load_catalog.cache_clear()
    _warned.clear()


def localize_message(message: str, locale: str | None = None) -> str:
    """按请求语言渲染异常文案

    Args:
        message: 异常文案；`TranslatedText` 时按携带的模板与参数渲染，否则按英文原文查词典
        locale: 目标语言

    Returns:
        目标语言文案
    """
    if isinstance(message, TranslatedText):
        return translate_source(message.source, locale, message.params)
    return translate_source(message, locale)
