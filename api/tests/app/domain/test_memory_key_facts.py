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

"""Memory.extract_key_facts 行为特征测试（拆分前后等价）。"""
import json

from app.domain.memory.models.memory.core import KeyFact
from app.domain.memory.models.memory.model import Memory


def _by_category(facts) -> dict:
    """按分类聚合事实内容列表"""
    grouped: dict = {}
    for fact in facts:
        grouped.setdefault(fact.category, []).append(fact.content)
    return grouped


def test_extracts_user_requirement_and_skips_system_prompts() -> None:
    """提取用户需求；跳过系统/计划合成/步骤执行类用户消息"""
    memory = Memory(messages=[
        {"role": "user", "content": "请帮我分析这份销售数据并输出报告"},
        {"role": "user", "content": "任务已完成，你需要将最终结果整理输出"},
        {"role": "user", "content": "【系统提示】内部指令"},
        {"role": "user", "content": "你现在正在根据用户的消息创建一个计划: 工具清单..."},
        {"role": "user", "content": "短消息"},
    ])

    facts = memory.extract_key_facts()

    assert _by_category(facts) == {
        "requirement": ["请帮我分析这份销售数据并输出报告"],
    }


def test_extracts_step_completed_facts_from_step_messages() -> None:
    """步骤执行用户消息中提取已完成步骤事实"""
    content = (
        "你正在执行任务。\n"
        "- 步骤1(已完成)：读取数据\n"
        "- 步骤2(已完成)：" + "汇总" * 30 + "\n"
    )
    memory = Memory(messages=[{"role": "user", "content": content}])

    facts = memory.extract_key_facts()

    grouped = _by_category(facts)
    assert grouped["step_completed"][0] == "步骤1已完成: 读取数据"
    assert grouped["step_completed"][1].startswith("步骤2已完成: ")
    assert len(grouped["step_completed"][1]) <= len("步骤2已完成: ") + 80
    assert "requirement" not in grouped


def test_extracts_tool_facts_for_browser_file_shell_mcp_and_error() -> None:
    """工具结果提取 URL/page_title/file/cmd/mcp_tool/error，顺序与旧实现一致"""
    search_payload = json.dumps({
        "success": True,
        "data": json.dumps({"matches": [
            {"name": "mcp_demo_one"}, {"name": "mcp_demo_two"},
        ]}),
    }, ensure_ascii=False)
    memory = Memory(messages=[
        {
            "role": "tool", "function_name": "browser_view",
            "content": json.dumps({
                "success": True,
                "data": {"page_state": {
                    "url": "https://example.com/a?x=1",
                    "title": "示例页面",
                }},
            }, ensure_ascii=False),
        },
        {
            "role": "tool", "function_name": "write_file",
            "content": json.dumps({
                "success": True, "data": {"filepath": "/home/ubuntu/out.xlsx"},
            }, ensure_ascii=False),
        },
        {
            "role": "tool", "function_name": "shell_execute",
            "content": json.dumps({
                "success": True,
                "data": {"console": [{"command": "python3 build.py"}]},
            }, ensure_ascii=False),
        },
        {
            "role": "tool", "function_name": "mcp_demo_one",
            "content": json.dumps({"success": False, "message": "tool exploded"},
                                  ensure_ascii=False),
        },
        {
            "role": "tool", "function_name": "mcp_tool_search",
            "content": search_payload,
        },
    ])

    facts = memory.extract_key_facts()
    grouped = _by_category(facts)

    assert grouped["url"] == ["https://example.com/a?x=1"]
    assert grouped["page_title"] == ["示例页面"]
    assert grouped["file"] == ["/home/ubuntu/out.xlsx"]
    assert grouped["cmd"] == ["python3 build.py"]
    assert grouped["mcp_tool"] == [
        "mcp_demo_one", "mcp_tool_search", "mcp_demo_two",
    ]
    assert grouped["error"] == ["tool exploded"]


def test_extracts_assistant_decision_facts() -> None:
    """assistant 文本含决策关键词时提取 decision 事实"""
    memory = Memory(messages=[
        {"role": "assistant", "content": "我决定采用方案A来处理数据"},
        {"role": "assistant", "content": "普通回复内容不含关键词"},
    ])

    facts = memory.extract_key_facts()

    assert _by_category(facts) == {
        "decision": ["我决定采用方案A来处理数据"],
    }


def test_dedupes_by_hash_and_updates_timestamp() -> None:
    """相同归一化内容不重复添加，仅刷新已有事实时间戳"""
    existing = KeyFact(
        category="requirement",
        content="请帮我分析这份销售数据并输出报告",
        timestamp="2020-01-01T00:00:00",
    )
    memory = Memory(
        messages=[
            {"role": "user", "content": "请帮我分析这份销售数据并输出报告"},
        ],
        key_facts=[existing],
    )

    facts = memory.extract_key_facts()

    assert len(facts) == 1
    assert facts[0].content == "请帮我分析这份销售数据并输出报告"
    assert facts[0].timestamp != "2020-01-01T00:00:00"


def test_category_quota_and_total_limit() -> None:
    """分类配额保留最新条目：requirement 最多 2 条，总数受上限约束"""
    messages = [
        {"role": "user", "content": f"这是第{i}条足够长的用户需求描述内容"}
        for i in range(4)
    ]
    memory = Memory(messages=messages)

    facts = memory.extract_key_facts()

    requirement_facts = [f for f in facts if f.category == "requirement"]
    assert len(requirement_facts) == 2
    assert all(f.content.startswith("这是第") for f in requirement_facts)
