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

"""MemoryCompressionMixin._compress_tool_content 拆分后的特征测试。

锁定浏览器/控制台/动作/shell 文件搜索/通用内容压缩输出与截断提示文案，
以及多模态 list、ToolResult 包装解包、空内容处理与超阈值判定。
"""
import json

from app.domain.memory.models.memory.compression import MemoryCompressionMixin

_LONG = "x" * 60000


def test_compress_empty_content_removed_marker():
    assert MemoryCompressionMixin._compress_tool_content("", "x") == "(x output removed)"
    assert MemoryCompressionMixin._compress_tool_content([], "x") == "(x output removed)"


def test_compress_multimodal_list_and_generic_truncation():
    content = [{"type": "text", "text": _LONG}, {"type": "image_url", "image_url": "data:image/png;base64,AAA"}]

    compressed = MemoryCompressionMixin._compress_tool_content(content, "unknown_tool")

    assert compressed.endswith("\n...(truncated)")
    assert len(compressed) < len(_LONG)


def test_compress_browser_view_extracts_state_summary():
    payload = {
        "data": {
            "page_state": {"url": "https://example.com", "title": "Example", "hasBlockingElement": True},
            "interactive_elements": [{"a": 1}, {"b": 2}],
            "screenshot": "base64-data",
            "blob": _LONG,
        },
    }
    content = json.dumps(payload, ensure_ascii=False)

    compressed = MemoryCompressionMixin._compress_tool_content(content, "browser_view")

    assert compressed.startswith("(compressed) [page: https://example.com, title: Example]")
    assert "[has blocking element]" in compressed
    assert "[2 interactive elements]" in compressed
    assert "[screenshot: attached]" in compressed

    short = json.dumps({"page_state": {"url": "https://a", "title": "A"}})
    assert MemoryCompressionMixin._compress_tool_content(short, "browser_view") == short

    invalid = "not-json " + _LONG
    assert MemoryCompressionMixin._compress_tool_content(invalid, "browser_view") == (
        "(browser content removed for context compression)"
    )


def test_compress_browser_console_and_action_tools():
    short = "result-value"
    assert MemoryCompressionMixin._compress_tool_content(short, "browser_console_exec") == short

    long_value = "r" * 40000
    truncated = MemoryCompressionMixin._compress_tool_content(long_value, "browser_console_exec")
    assert truncated.endswith("\n...(console_exec result truncated)")
    assert len(truncated) < len(long_value)

    assert MemoryCompressionMixin._compress_tool_content("anything", "browser_click") == (
        "(browser_click executed)"
    )


def test_compress_shell_keeps_last_console_entry_and_truncates_output():
    payload = {
        "data": {
            "console": [
                {"command": "first", "output": "one"},
                {"command": "second", "output": "o" * 5000},
            ],
        },
    }
    compressed = MemoryCompressionMixin._compress_tool_content(
        json.dumps(payload, ensure_ascii=False), "shell_execute",
    )
    parsed = json.loads(compressed)
    assert len(parsed["console"]) == 1
    assert parsed["console"][0]["command"] == "second"
    assert "shell output truncated" in parsed["console"][0]["output"]

    plain = MemoryCompressionMixin._compress_tool_content("p" * 5000, "shell_execute")
    assert "shell output truncated" in plain

    short = "echo ok"
    assert MemoryCompressionMixin._compress_tool_content(short, "shell_execute") == short


def test_compress_file_extracts_path_and_truncates():
    payload = {"data": {"filepath": "/tmp/demo.py", "content": _LONG}}
    compressed = MemoryCompressionMixin._compress_tool_content(
        json.dumps(payload, ensure_ascii=False), "read_file",
    )
    assert compressed.startswith("(file: /tmp/demo.py, content truncated")
    assert "shell_execute+python" in compressed

    plain = MemoryCompressionMixin._compress_tool_content(_LONG, "read_file")
    assert "file content truncated" in plain

    short = "file-content"
    assert MemoryCompressionMixin._compress_tool_content(short, "read_file") == short


def test_compress_search_and_other_tools_truncate():
    search_long = "s" * 60000
    compressed = MemoryCompressionMixin._compress_tool_content(search_long, "search_web")
    assert compressed.endswith("\n...(search results truncated)")

    assert MemoryCompressionMixin._compress_tool_content("small", "search_web") == "small"

    generic_short = "generic-short"
    assert MemoryCompressionMixin._compress_tool_content(generic_short, "custom_tool") == generic_short
    generic_long = MemoryCompressionMixin._compress_tool_content("z" * 60000, "custom_tool")
    assert generic_long.endswith("\n...(truncated)")
