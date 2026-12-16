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

"""Anthropic Messages 协议适配器。

把 OpenAI 格式消息/工具转换为 Anthropic Messages 请求，并把响应还原为
OpenAI assistant 消息；支持流式增量与用量上报，`response_format` 无对应
能力时降级为普通文本输出。转换出口会合并相邻同角色消息，满足 Messages
接口要求 user/assistant 交替、tool_result 位于 user 内容开头的约束。
"""
import base64
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from app.domain.ports.llm.usage import LLMUsageStats
from app.infrastructure.external.llm.http_llm_base import BaseHttpLLM
from app.infrastructure.external.llm.http_message_codec import (
    extract_images,
    extract_text,
    tool_arguments_dict,
)

logger = logging.getLogger(__name__)

_ANTHROPIC_VERSION = "2023-06-01"
_STOP_REASON_MAP = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "tool_use": "tool_calls",
    "max_tokens": "length",
}


class AnthropicLLM(BaseHttpLLM):
    """Anthropic Messages 协议适配器"""

    provider_name = "anthropic"

    def _request_headers(self) -> Dict[str, str]:
        """Anthropic 鉴权与版本头"""
        return {
            "x-api-key": self._config.api_key,
            "anthropic-version": _ANTHROPIC_VERSION,
        }

    @staticmethod
    def _classify_param_rejection(body: str) -> Optional[str]:
        """识别 400 响应中被拒绝的参数类别

        Args:
            body: 错误响应体
        """
        message = (body or "").lower()
        if "thinking" in message or "budget_tokens" in message:
            return "thinking"
        if "tool_choice" in message:
            return "tool_choice"
        return None

    def _thinking_injected(self, tool_choice: Optional[str]) -> bool:
        """强制工具轮与思考不兼容，required 时不下发 thinking

        Args:
            tool_choice: 工具选择策略
        """
        if tool_choice == "required":
            return False
        return super()._thinking_injected(tool_choice)

    def _endpoint(self) -> str:
        """构造 Messages 接口地址"""
        base = str(self._config.base_url).rstrip("/")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        return f"{base}/messages"

    def _build_payload(
            self,
            messages: List[Dict[str, Any]],
            tools: Optional[List[Dict[str, Any]]],
            response_format: Optional[Dict[str, Any]],
            tool_choice: Optional[str],
            stream: bool,
    ) -> Tuple[str, Dict[str, Any]]:
        """构造 Messages 请求

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束（Anthropic 无对应能力，降级忽略）
            tool_choice: 工具选择策略
            stream: 是否流式
        """
        if response_format:
            logger.debug("Anthropic does not support response_format, degraded to plain text output")
        system_text, converted = self._convert_messages(self._prepare_outgoing_messages(messages))
        payload: Dict[str, Any] = {
            "model": self._model_name,
            "max_tokens": max(self._max_tokens, 1),
            "temperature": self._temperature,
            "messages": converted,
        }
        if system_text:
            payload["system"] = system_text
        # 强制工具轮与思考不兼容（tool_choice=any/tool 时 Anthropic 要求关闭思考）
        if not self._thinking_param_rejected and self._thinking_injected(tool_choice):
            budget = self._resolved_thinking_budget()
            if budget is not None:
                payload["thinking"] = {"type": "enabled", "budget_tokens": budget}
                # 开启思考时 Anthropic 要求 temperature 固定为 1
                payload["temperature"] = 1
        if tools:
            payload["tools"] = [
                {
                    "name": tool.get("function", {}).get("name", ""),
                    "description": tool.get("function", {}).get("description", ""),
                    "input_schema": tool.get("function", {}).get("parameters")
                    or {"type": "object", "properties": {}},
                }
                for tool in tools
            ]
            if not self._tool_choice_rejected:
                choice = self._tool_choice(tool_choice)
                if choice:
                    payload["tool_choice"] = choice
        if stream:
            payload["stream"] = True
        payload.update(self._extra_body)
        return self._endpoint(), payload

    @staticmethod
    def _tool_choice(tool_choice: Optional[str]) -> Optional[Dict[str, Any]]:
        """OpenAI 工具选择策略转 Anthropic 结构（禁用并行调用）

        Args:
            tool_choice: OpenAI 策略
        """
        if tool_choice == "required":
            return {"type": "any", "disable_parallel_tool_use": True}
        if tool_choice == "auto":
            return {"type": "auto", "disable_parallel_tool_use": True}
        if tool_choice == "none":
            return {"type": "none"}
        return None

    def _convert_messages(
            self, messages: List[Dict[str, Any]],
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """OpenAI 消息列表转 Anthropic system + messages

        Args:
            messages: OpenAI 格式消息
        """
        system_texts: List[str] = []
        converted: List[Dict[str, Any]] = []
        for message in messages:
            role = str(message.get("role") or "user")
            content = message.get("content")
            if role == "system":
                text = extract_text(content)
                if text:
                    system_texts.append(text)
                continue
            if role == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": str(message.get("tool_call_id") or ""),
                    "content": [{"type": "text", "text": extract_text(content) or "(empty)"}],
                }
                if converted and converted[-1]["role"] == "user" and all(
                        item.get("type") == "tool_result" for item in converted[-1]["content"]):
                    converted[-1]["content"].append(block)
                else:
                    converted.append({"role": "user", "content": [block]})
                continue
            if role == "assistant":
                blocks: List[Dict[str, Any]] = []
                text = extract_text(content)
                if text:
                    blocks.append({"type": "text", "text": text})
                for tool_call in message.get("tool_calls") or []:
                    function = tool_call.get("function") or {}
                    blocks.append({
                        "type": "tool_use",
                        "id": str(tool_call.get("id") or f"call_{len(blocks)}"),
                        "name": str(function.get("name") or ""),
                        "input": tool_arguments_dict(function.get("arguments")),
                    })
                converted.append({
                    "role": "assistant",
                    "content": blocks or [{"type": "text", "text": " "}],
                })
                continue
            blocks = []
            text = extract_text(content)
            if text:
                blocks.append({"type": "text", "text": text})
            for media_type, payload in extract_images(content):
                if media_type:
                    blocks.append({
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64.b64encode(payload).decode("ascii"),
                        },
                    })
                else:
                    blocks.append({"type": "image", "source": {"type": "url", "url": payload}})
            converted.append({
                "role": "user",
                "content": blocks or [{"type": "text", "text": " "}],
            })
        return "\n\n".join(text for text in system_texts if text), self._merge_same_role(converted)

    @staticmethod
    def _merge_same_role(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """合并相邻同角色消息并前置工具结果块

        Anthropic Messages 要求 user/assistant 交替，且 tool_result 块需位于
        user 消息内容开头。OpenAI 历史中可能出现连续同角色消息（多段用户输入、
        连续 assistant 输出，或工具结果后紧跟用户文本），在此统一归一化。

        Args:
            messages: 已转换为 Anthropic 结构（role + content blocks）的消息列表

        Returns:
            合并后的消息列表
        """
        merged: List[Dict[str, Any]] = []
        for message in messages:
            if merged and merged[-1]["role"] == message["role"]:
                merged[-1]["content"].extend(message["content"])
                continue
            merged.append({"role": message["role"], "content": list(message["content"])})
        for message in merged:
            if message["role"] == "user":
                # 稳定排序：tool_result 保持在其它内容块之前
                message["content"].sort(
                    key=lambda block: 0 if block.get("type") == "tool_result" else 1,
                )
        return merged

    def _parse_message(self, data: Dict[str, Any]) -> Tuple[Dict[str, Any], LLMUsageStats]:
        """解析 Messages 响应

        Args:
            data: 响应 JSON
        """
        texts: List[str] = []
        tool_calls: List[Dict[str, Any]] = []
        for block in data.get("content") or []:
            block_type = block.get("type")
            if block_type == "text":
                texts.append(str(block.get("text") or ""))
            elif block_type == "tool_use":
                tool_calls.append({
                    "id": str(block.get("id") or ""),
                    "type": "function",
                    "function": {
                        "name": str(block.get("name") or ""),
                        "arguments": json.dumps(block.get("input") or {}, ensure_ascii=False),
                    },
                })
        message: Dict[str, Any] = {
            "role": "assistant",
            "content": "".join(texts) or None,
        }
        if tool_calls:
            message["tool_calls"] = tool_calls
        usage = data.get("usage") or {}
        stats = LLMUsageStats(
            prompt_tokens=int(usage.get("input_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
        )
        return message, stats

    def _consume_stream_event(
            self, event: Dict[str, Any], state: Dict[str, Any],
    ) -> Optional[Tuple[str, str, Optional[List[Dict[str, Any]]], Optional[str]]]:
        """解析 Anthropic SSE 事件

        Args:
            event: 事件 JSON
            state: 本次流式调用共享状态
        """
        event_type = event.get("type")
        if event_type == "message_start":
            usage = (event.get("message") or {}).get("usage") or {}
            state["usage"] = LLMUsageStats(
                prompt_tokens=int(usage.get("input_tokens") or 0),
                completion_tokens=int(usage.get("output_tokens") or 0),
            )
            return None
        if event_type == "content_block_start":
            block = event.get("content_block") or {}
            if block.get("type") != "tool_use":
                return None
            index = int(event.get("index") or 0)
            state["tool_index"] = index
            return "", "", [{
                "index": index,
                "id": str(block.get("id") or ""),
                "type": "function",
                "function": {"name": str(block.get("name") or ""), "arguments": ""},
            }], None
        if event_type == "content_block_delta":
            delta = event.get("delta") or {}
            delta_type = delta.get("type")
            if delta_type == "text_delta":
                return str(delta.get("text") or ""), "", None, None
            if delta_type == "thinking_delta":
                return "", str(delta.get("thinking") or ""), None, None
            if delta_type == "input_json_delta":
                index = int(state.get("tool_index") or 0)
                return "", "", [{
                    "index": index,
                    "function": {"arguments": str(delta.get("partial_json") or "")},
                }], None
            return None
        if event_type == "message_delta":
            usage = event.get("usage") or {}
            previous = state.get("usage") or LLMUsageStats()
            state["usage"] = LLMUsageStats(
                prompt_tokens=previous.prompt_tokens,
                completion_tokens=int(usage.get("output_tokens") or previous.completion_tokens),
            )
            stop_reason = (event.get("delta") or {}).get("stop_reason")
            return "", "", None, _STOP_REASON_MAP.get(str(stop_reason), "stop")
        return None
