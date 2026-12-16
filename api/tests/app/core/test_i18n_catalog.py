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

"""语言词典单元测试（英文源翻译/占位符渲染/缺词条降级）"""
import json

import pytest

from app.core.i18n import catalog
from app.core.i18n.catalog import render_template, translate_source


@pytest.fixture
def catalogs(tmp_path, monkeypatch):
    """把词典目录指向临时目录，测试结束后清除缓存避免污染其他用例"""
    monkeypatch.setattr(catalog, "_LOCALES_DIR", tmp_path)
    catalog.clear_catalog_cache()
    yield tmp_path
    catalog.clear_catalog_cache()


def _write(path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _warnings(caplog) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.levelname == "WARNING"]


def test_translate_source_hits_target_catalog(catalogs):
    _write(catalogs / "zh-CN.json", {"source": {"Session not found": "会话不存在"}})
    catalog.clear_catalog_cache()
    assert translate_source("Session not found", "zh-CN") == "会话不存在"


def test_translate_source_returns_source_for_source_locale(catalogs):
    _write(catalogs / "zh-CN.json", {"source": {"Session not found": "会话不存在"}})
    catalog.clear_catalog_cache()
    assert translate_source("Session not found", "en-US") == "Session not found"


def test_translate_source_falls_back_and_warns_once(catalogs, caplog):
    _write(catalogs / "zh-CN.json", {"source": {}})
    catalog.clear_catalog_cache()
    assert translate_source("Session not found", "zh-CN") == "Session not found"
    assert translate_source("Session not found", "zh-CN") == "Session not found"
    assert len([line for line in _warnings(caplog) if "Session not found" in line]) == 1


def test_translate_source_renders_placeholders(catalogs):
    _write(catalogs / "zh-CN.json", {"source": {"User [{user_id}] not found": "用户[{user_id}]不存在"}})
    catalog.clear_catalog_cache()
    assert translate_source("User [{user_id}] not found", "zh-CN", {"user_id": "u1"}) == "用户[u1]不存在"
    assert translate_source("User [{user_id}] not found", "en-US", {"user_id": "u1"}) == "User [u1] not found"


def test_translate_source_missing_param_keeps_placeholder(catalogs):
    _write(catalogs / "zh-CN.json", {"source": {}})
    catalog.clear_catalog_cache()
    assert translate_source("User [{user_id}] not found", "en-US", {}) == "User [{user_id}] not found"


def test_translate_source_unknown_locale_falls_back_to_source(catalogs):
    _write(catalogs / "zh-CN.json", {"source": {"Session not found": "会话不存在"}})
    catalog.clear_catalog_cache()
    assert translate_source("Session not found", "fr-FR") == "Session not found"


def test_catalog_missing_file_degrades_to_empty(catalogs, caplog):
    assert translate_source("Session not found", "zh-CN") == "Session not found"
    assert any("catalog unavailable" in line for line in _warnings(caplog))


def test_render_template_keeps_invalid_template(catalogs):
    assert render_template("Broken {template", {"template": "x"}) == "Broken {template"


def test_clear_catalog_cache_allows_reload(catalogs):
    _write(catalogs / "zh-CN.json", {"source": {"Session not found": "会话不存在"}})
    catalog.clear_catalog_cache()
    assert translate_source("Session not found", "zh-CN") == "会话不存在"

    _write(catalogs / "zh-CN.json", {"source": {"Session not found": "会话已不存在"}})
    assert translate_source("Session not found", "zh-CN") == "会话不存在"
    catalog.clear_catalog_cache()
    assert translate_source("Session not found", "zh-CN") == "会话已不存在"
