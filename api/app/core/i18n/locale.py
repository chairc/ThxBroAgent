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

"""请求语言解析

定义受支持语言与解析优先级，供接口层统一得到本次请求应使用的语言：
开关开启时 `X-Locale` > `Accept-Language`（含 q 权重）> 默认语言；
开关关闭（`I18N_MODE=off`）时恒返回 legacy 语言，保证输出与改动前一致。
"""
import logging

from app.core.features import is_i18n_enabled

logger = logging.getLogger(__name__)

# 受支持语言（源语言在前）
SUPPORTED_LOCALES: tuple[str, ...] = ("en-US", "zh-CN")
# 源语言：所有字典模板的基准
SOURCE_LOCALE = "en-US"
# 默认语言：请求未声明或声明了不支持的语言时使用
DEFAULT_LOCALE = "en-US"
# 关闭态语言：保持与改动前一致
LEGACY_LOCALE = "zh-CN"

# Accept-Language 主语言前缀到受支持语言的映射（缺少区域码时按主语言归属）
_LANGUAGE_PREFIX_MAP = {
    "en": "en-US",
    "zh": "zh-CN",
}


def normalize_locale(value: str | None) -> str | None:
    """把任意语言标记归一化为受支持语言

    Args:
        value: 语言标记，如 `zh-CN`、`zh_CN`、`en`、`zh-TW`

    Returns:
        受支持语言；无法识别时返回 `None`
    """
    if not value:
        return None
    tag = value.strip().replace("_", "-")
    if not tag:
        return None
    lowered = tag.lower()
    for candidate in SUPPORTED_LOCALES:
        if candidate.lower() == lowered:
            return candidate
    primary = lowered.split("-", 1)[0]
    return _LANGUAGE_PREFIX_MAP.get(primary)


def _parse_accept_language(accept_language: str | None) -> list[str]:
    """按 q 权重降序展开 Accept-Language 中的语言标记

    Args:
        accept_language: 请求头原文，如 `zh-CN,zh;q=0.9,en;q=0.8`

    Returns:
        语言标记列表，权重高者在前，权重相同保持原始顺序；`*` 与空项被丢弃
    """
    if not accept_language:
        return []
    entries: list[tuple[float, int, str]] = []
    for index, part in enumerate(accept_language.split(",")):
        segments = part.strip().split(";")
        tag = segments[0].strip()
        if not tag or tag == "*":
            continue
        quality = 1.0
        for segment in segments[1:]:
            key, _, raw = segment.partition("=")
            if key.strip().lower() != "q":
                continue
            try:
                quality = float(raw.strip())
            except ValueError:
                quality = 1.0
        entries.append((quality, index, tag))
    entries.sort(key=lambda item: (-item[0], item[1]))
    return [tag for _, _, tag in entries]


def negotiate_locale(x_locale: str | None, accept_language: str | None) -> str:
    """纯函数：仅按请求头协商语言，不做开关判定

    Args:
        x_locale: `X-Locale` 请求头
        accept_language: `Accept-Language` 请求头

    Returns:
        协商结果，可能为 `DEFAULT_LOCALE`
    """
    explicit = normalize_locale(x_locale)
    if explicit:
        return explicit
    for tag in _parse_accept_language(accept_language):
        matched = normalize_locale(tag)
        if matched:
            return matched
    return DEFAULT_LOCALE


def resolve_request_locale(x_locale: str | None, accept_language: str | None) -> str:
    """解析本次请求应使用的语言

    Args:
        x_locale: `X-Locale` 请求头
        accept_language: `Accept-Language` 请求头

    Returns:
        开关关闭时为 `LEGACY_LOCALE`，否则为请求头协商结果
    """
    if not is_i18n_enabled():
        return LEGACY_LOCALE
    return negotiate_locale(x_locale, accept_language)
