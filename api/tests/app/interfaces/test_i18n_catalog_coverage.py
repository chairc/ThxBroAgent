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

"""错误文案覆盖度测试

保证三层（interfaces / application / core）面向用户的错误文案：
1. 已英文化（raise 参数与 `detail=` 中零中文）；
2. 每条英文源文案在 `zh-CN` 词典中都有对应译文（关闭态逐字节复用原中文）。
"""
import ast
import json
import pathlib
import re

import pytest

CJK = re.compile(r'[\u4e00-\u9fff]')
APP_DIR = pathlib.Path(__file__).resolve().parents[3] / 'app'
SCAN_ROOTS = ('interfaces', 'application', 'core')
BASE_CLASSES = {'AppException', 'DomainError', 'HTTPException', 'SkillAccessError'}
CATALOG_PATH = APP_DIR / 'core' / 'i18n' / 'locales' / 'zh-CN.json'

# 本来就是英文的文案：没有中文原文，故不入词典（关闭态与改动前逐字节一致）
ALREADY_ENGLISH = {
    "Not Found",
    "Already running",
}
# 面向用户的文案关键字：位置参数即 msg；reason/impact 等机器可读参数不参与翻译
MESSAGE_KEYWORDS = {'msg', 'detail', 'message'}


def _parse(path: pathlib.Path) -> ast.Module:
    return ast.parse(path.read_bytes().decode('utf-8-sig'))


def _error_classes() -> set[str]:
    """由 `app` 全量类定义推导面向用户的异常类集合"""
    parents: dict[str, list[str]] = {}
    for path in APP_DIR.rglob('*.py'):
        for node in ast.walk(_parse(path)):
            if isinstance(node, ast.ClassDef):
                parents[node.name] = [ast.unparse(base).split('.')[-1] for base in node.bases]
    found = set(BASE_CLASSES)
    changed = True
    while changed:
        changed = False
        for name, bases in parents.items():
            if name not in found and any(base in found for base in bases):
                found.add(name)
                changed = True
    return found


def _text_of(node: ast.AST) -> str | None:
    """取出字符串字面量或 f-string 的文本（插值渲染为占位符）"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(str(value.value))
            else:
                parts.append('{' + ast.unparse(value.value) + '}')
        return ''.join(parts)
    return None


def _scan_error_messages():
    """扫描三层中所有错误出口文案

    Returns:
        (中文残留列表, 英文源列表)
    """
    error_classes = _error_classes()
    chinese, english = [], []
    for root in SCAN_ROOTS:
        for path in sorted((APP_DIR / root).rglob('*.py')):
            for node in ast.walk(_parse(path)):
                if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                    if ast.unparse(node.exc.func).split('.')[-1] not in error_classes:
                        continue
                    values = list(node.exc.args[:1]) + [
                        kw.value for kw in node.exc.keywords if kw.arg in MESSAGE_KEYWORDS
                    ]
                    for value in values:
                        text = _text_of(value)
                        if text is None:
                            continue
                        (chinese if CJK.search(text) else english).append((str(path), value.lineno, text))
                elif isinstance(node, ast.Call) and ast.unparse(node.func).split('.')[-1] == 'HTTPException':
                    for kw in node.keywords:
                        if kw.arg != 'detail':
                            continue
                        text = _text_of(kw.value)
                        if text is None:
                            continue
                        (chinese if CJK.search(text) else english).append((str(path), kw.value.lineno, text))
    return chinese, english


def _scan_localized_templates() -> list[tuple[str, int, str]]:
    """扫描 `localized("...")` 的英文源模板"""
    found = []
    for root in SCAN_ROOTS:
        for path in sorted((APP_DIR / root).rglob('*.py')):
            for node in ast.walk(_parse(path)):
                if isinstance(node, ast.Call) and ast.unparse(node.func).split('.')[-1] == 'localized':
                    if node.args:
                        text = _text_of(node.args[0])
                        if text is not None:
                            found.append((str(path), node.lineno, text))
    return found


@pytest.fixture(scope='module')
def catalog() -> dict[str, str]:
    return json.loads(CATALOG_PATH.read_text(encoding='utf-8'))['source']


def test_error_messages_have_no_chinese():
    chinese, _ = _scan_error_messages()
    assert chinese == [], '错误文案仍为中文: ' + repr(chinese[:5])


def test_every_error_message_has_chinese_translation(catalog):
    _, english = _scan_error_messages()
    missing = sorted({
        text for _, _, text in english
        if text not in catalog and text not in ALREADY_ENGLISH
    })
    assert missing == [], '缺少中文译文: ' + repr(missing[:5])


def test_every_localized_template_has_chinese_translation(catalog):
    missing = sorted({text for _, _, text in _scan_localized_templates() if text not in catalog})
    assert missing == [], '缺少中文译文: ' + repr(missing[:5])


def test_catalog_entries_are_non_empty(catalog):
    empty = [key for key, value in catalog.items() if not value.strip()]
    assert empty == []
