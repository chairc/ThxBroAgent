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

"""LLM 端口。

定义对话、流式输出与用量统计的统一接口及流式分片模型。
"""
from dataclasses import dataclass
from typing import Protocol, List, Dict, Any, AsyncGenerator, Optional

# 历史轮次缺少reasoning_content时的回填占位(仅供LLM回放,防网关400)
REASONING_BACKFILL_PLACEHOLDER = "（历史轮次思考占位）"


@dataclass
class LLMStreamChunk:
    """LLM流式输出的单个块

    Attributes:
        delta_content: 文本内容的增量片段，前端逐块累积显示
        delta_reasoning: 推理过程的增量片段（DeepSeek V4思考模式），不展示给前端
        delta_tool_calls: 工具调用的增量片段（流式tool_calls分片），供调用方累积构建完整tool_calls
        finish_reason: 结束原因（stop/length/tool_calls），仅在最后一个块出现
    """
    delta_content: str = ""
    delta_reasoning: str = ""
    delta_tool_calls: Optional[List[Dict[str, Any]]] = None
    finish_reason: Optional[str] = None


class LLM(Protocol):
    """用于Agent应用与LLM进行交互的接口协议"""

    async def invoke(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """一次性调用 LLM 并返回完整 message

        Args:
            messages: OpenAI 格式消息列表
            tools: 工具 schema 列表，可为 None
            response_format: 响应格式约束，可为 None
            tool_choice: 工具选择策略，可为 None

        Returns:
            dict: 完整 message 对象
        """
        ...

    async def astream(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
            keep_response_format: bool = False,
    ) -> AsyncGenerator[LLMStreamChunk, None]:
        """流式调用 LLM，逐块产出增量

        Args:
            messages: OpenAI 格式消息列表
            tools: 工具 schema 列表，可为 None
            response_format: 响应格式约束，可为 None
            tool_choice: 工具选择策略，可为 None
            keep_response_format: True 时保留 response_format 以支持 JSON 输出；False 时纯文本输出

        Yields:
            LLMStreamChunk: 流式增量块。
        """
        ...

    @property
    def model_name(self) -> str:
        """只读属性，返回LLM的名字"""
        ...

    @property
    def temperature(self) -> float:
        """只读属性，返回LLM的温度"""
        ...

    @property
    def max_tokens(self) -> int:
        """只读属性，返回LLM的最大生成token数"""
        ...

    @property
    def supports_images(self) -> bool:
        """只读属性，返回LLM是否支持图像输入(多模态)
        false时工具结果中的截图不构建image_url块，避免非多模态LLM返回400错误。
        """
        ...

    @property
    def thinking_enabled(self) -> bool:
        """只读属性，返回LLM是否配置开启思考模式
        false时(reasoning_content由"始终思考"类模型强制返回的场景)调用方
        不应将reasoning_content作为思考过程推送给用户。
        """
        ...
