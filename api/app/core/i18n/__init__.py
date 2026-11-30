#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""国际化基础设施

对外统一出口：语言解析、英文源模板渲染与开关判定。
业务层只传英文源文案（可带占位符参数），不感知请求语言。
"""
from app.core.features import is_i18n_enabled
from app.core.i18n.catalog import (
    TranslatedText,
    localize_message,
    localized,
    render_template,
    translate_source,
)
from app.core.i18n.locale import (
    DEFAULT_LOCALE,
    LEGACY_LOCALE,
    SOURCE_LOCALE,
    SUPPORTED_LOCALES,
    negotiate_locale,
    normalize_locale,
    resolve_request_locale,
)

__all__ = [
    "DEFAULT_LOCALE",
    "LEGACY_LOCALE",
    "SOURCE_LOCALE",
    "SUPPORTED_LOCALES",
    "TranslatedText",
    "is_i18n_enabled",
    "localize_message",
    "localized",
    "negotiate_locale",
    "normalize_locale",
    "render_template",
    "resolve_request_locale",
    "translate_source",
]
