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

"""消息与提问工具。

向用户输出消息或发起提问/确认，支持等待用户输入。
"""
import copy
from typing import Any, Dict, List, Optional, Union

from app.core.features import is_ask_user_options_enabled
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool


class MessageTool(BaseTool):
    """消息工具，用于完成消息工具初始化"""
    name: str = "message"

    def __init__(self) -> None:
        """构造函数，完成消息工具包初始化"""
        super().__init__()

    def get_tools(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取工具 schema；开关关闭时对 LLM 隐藏提问候选参数

        Args:
            language: 工作语言；``None``/``zh`` 返回中文母版，其余返回英文覆盖版本

        Returns:
            工具 schema 列表（关闭态与改造前逐项一致）
        """
        tools = super().get_tools(language)
        if is_ask_user_options_enabled():
            return tools
        filtered: List[Dict[str, Any]] = []
        for schema in tools:
            function = schema.get("function", {})
            if function.get("name") != "message_ask_user":
                filtered.append(schema)
                continue
            localized = copy.deepcopy(schema)
            properties = localized.get("function", {}).get("parameters", {}).get("properties")
            if isinstance(properties, dict):
                properties.pop("options", None)
            filtered.append(localized)
        return filtered

    @tool(
        name="message_notify_user",
        description=(
            "向用户发送通知消息，无需用户回复。用于：确认收到消息、提供进度更新、"
            "报告任务完成情况（如「已完成数据清洗」），或解释处理方式的变更。"
            "声明性通知必须使用本工具而非 message_ask_user。"
        ),
        parameters={
            "text": {
                "type": "string",
                "description": "要显示给用户的消息文本",
            },
        },
        required=["text"]
    )
    async def message_notify_user(self, text: str) -> ToolResult:
        """向用户发送通知消息，不需要响应

        Args:
            text: 通知内容

        Returns:
            ToolResult: 继续执行标记
        """
        return ToolResult(success=True, data="Continue")

    @tool(
        name="message_ask_user",
        description=(
            "向用户提问并等待回复。仅用于任务无法继续除非用户回答的场景"
            "（如关键参数缺失需澄清、需用户确认高风险操作、需用户提供凭据）。"
            "提问文本必须包含明确的问题（如「您希望使用哪种格式？」）。"
            "严禁用于：1.通知进度或汇报完成（改用message_notify_user）；"
            "2.声明性文本（如「已完成xxx」会导致会话卡死）；"
            "3.你能自行完成的任务（如自我介绍、事实回答、总结呈现）—直接返回结果JSON即可。"
        ),
        parameters={
            "text": {
                "type": "string",
                "description": "要展示给用户的问题文本，必须包含明确的问题",
            },
            "options": {
                "type": "array",
                "items": {"type": "string"},
                "description": "（可选）当问题有有限个合理答案时，提供2-4个简短候选答案供用户一键选择；用户仍可自定义回答",
            },
            "attachments": {
                "anyOf": [
                    {"type": "string"},
                    {"items": {"type": "string"}, "type": "array"},
                ],
                "description": "(可选)与问题相关的文件或参考资料",
            },
            "suggest_user_takeover": {
                "type": "string",
                "enum": ["none", "browser"],
                "description": "(可选)建议用户接管的操作（例如由用户在浏览器中手动完成某些事）。"
            },
        },
        required=["text"],
    )
    async def message_ask_user(
            self,
            text: str,
            attachments: Optional[Union[str, List[str]]] = None,
            suggest_user_takeover: Optional[str] = None,
            options: Optional[List[str]] = None,
    ) -> ToolResult:
        """向用户提问并等待响应

        Args:
            text: 问题内容
            attachments: 附件路径或路径列表
            suggest_user_takeover: 引导用户接管的提示
            options: 可选的候选答案，供前端渲染一键选择

        Returns:
            ToolResult: 用户响应
        """
        return ToolResult(success=True)
