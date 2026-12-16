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

"""Bot 工具策略运行时视图（U2）

不复制工具实现，也不改写既有工具：用代理对象过滤 `get_tools()` 暴露给
LLM 的 schema，并在 `invoke()` 处做二次拒绝，避免模型绕过 schema 直调。
非 Bot 会话不构建代理，工具列表与现状逐字等价。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.domain.bots.models.bot_runtime import BotToolPolicy
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool


class PolicyBoundTool(BaseTool):
    """按 Bot 工具策略过滤后的工具代理"""

    def __init__(self, inner: BaseTool, policy: BotToolPolicy) -> None:
        super().__init__()
        self._inner = inner
        self._policy = policy
        # 内层工具集规模快照: MCP按需补装会在运行中追加schema,
        # 规模变化时重建缓存, 避免新工具对本会话永久不可见
        self._inner_count = -1

    @property
    def name(self) -> str:  # type: ignore[override]
        """返回策略名称

        Returns:
            str: 策略名
        """
        return getattr(self._inner, "name", "")

    def get_tools(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """只暴露策略允许的工具 schema（内层工具集增长时重建缓存）

        Args:
            language: 工作语言；中英 schema 分别缓存
        """
        english = language not in (None, "zh")
        inner_tools = self._inner.get_tools(language)
        if english:
            cache_attr, count_attr = "_tools_cache_en", "_inner_count_en"
        else:
            cache_attr, count_attr = "_tools_cache", "_inner_count"
        cached = getattr(self, cache_attr, None)
        if cached is None or len(inner_tools) != getattr(self, count_attr, None):
            setattr(self, count_attr, len(inner_tools))
            cached = [
                schema for schema in inner_tools
                if self._schema_allowed(schema)
            ]
            setattr(self, cache_attr, cached)
        return cached

    def has_tool(self, tool_name: str) -> bool:
        """判断策略是否允许指定工具

        Args:
            tool_name: 工具名

        Returns:
            bool: 允许返回 True
        """
        return self._policy.allows(tool_name) and self._inner.has_tool(tool_name)

    async def invoke(self, tool_name: str, **kwargs) -> ToolResult:
        """按策略过滤并调用工具

        Args:
            tool_name: 工具名
        """
        if not self._policy.allows(tool_name):
            return ToolResult(
                success=False,
                message=(
                    f"工具[{tool_name}]未授权给当前 Bot。"
                    "请改用已开放的工具，或联系 Bot 管理员调整工具策略。"
                ),
            )
        return await self._inner.invoke(tool_name, **kwargs)

    def __getattr__(self, item: str) -> Any:
        """其余属性/方法透传给真实工具（如 shell 取消、进度回调等）"""
        try:
            inner = object.__getattribute__(self, "_inner")
        except AttributeError as exc:
            raise AttributeError(item) from exc
        return getattr(inner, item)

    def _schema_allowed(self, schema: Dict[str, Any]) -> bool:
        function = schema.get("function") or {}
        return self._policy.allows(str(function.get("name") or ""))


def bind_tool_policy(
        tools: List[BaseTool],
        policy: BotToolPolicy,
) -> List[BaseTool]:
    """把工具策略绑定到工具列表

    Args:
        tools: 工具列表
        policy: 工具策略
    """
    return [PolicyBoundTool(tool, policy) for tool in tools]
