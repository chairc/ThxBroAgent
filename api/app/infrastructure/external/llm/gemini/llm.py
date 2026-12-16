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

"""Google Gemini generateContent 协议适配器。

把 OpenAI 格式消息/工具转换为 Gemini contents/functionDeclarations，
并把响应还原为 OpenAI assistant 消息；支持 SSE 流式增量与用量上报。
思考模型的 thought 分片单独归入 reasoning_content，不混入正文。
"""
import base64
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from app.domain.ports.llm.usage import LLMUsageStats
from app.infrastructure.external.llm.http_llm_base import BaseHttpLLM
from app.infrastructure.external.llm.http_message_codec import (
    extract_images,
    extract_text,
    tool_arguments_dict,
)

logger = logging.getLogger(__name__)

_FINISH_REASON_MAP = {
    "STOP": "stop",
    "MAX_TOKENS": "length",
    "SAFETY": "stop",
    "RECITATION": "stop",
    "BLOCKLIST": "stop",
    "PROHIBITED_CONTENT": "stop",
}


class GeminiLLM(BaseHttpLLM):
    """Gemini generateContent 协议适配器"""

    provider_name = "gemini"

    def _request_headers(self) -> Dict[str, str]:
        """Gemini 密钥头"""
        return {"x-goog-api-key": self._config.api_key}

    @staticmethod
    def _classify_param_rejection(body: str) -> Optional[str]:
        """识别 400 响应中被拒绝的参数类别

        Args:
            body: 错误响应体
        """
        message = (body or "").lower()
        if any(marker in message for marker in (
                "thinkingconfig", "thinkingbudget", "include_thoughts",
                "thinking is not supported")):
            return "thinking"
        if any(marker in message for marker in (
                "toolconfig", "tool_config", "functioncallingconfig")):
            return "tool_choice"
        return None

    def _endpoint(self, stream: bool) -> str:
        """构造 generateContent 接口地址

        Args:
            stream: 是否流式
        """
        base = str(self._config.base_url).rstrip("/")
        if not base.rstrip("/").endswith(("/v1beta", "/v1", "/v1alpha")):
            base = f"{base}/v1beta"
        model = self._model_name.strip()
        if model.startswith("models/"):
            model = model.split("/", 1)[1]
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"{base}/models/{quote(model, safe='')}:{action}"

    def _build_payload(
            self,
            messages: List[Dict[str, Any]],
            tools: Optional[List[Dict[str, Any]]],
            response_format: Optional[Dict[str, Any]],
            tool_choice: Optional[str],
            stream: bool,
    ) -> Tuple[str, Dict[str, Any]]:
        """构造 generateContent 请求

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束
            tool_choice: 工具选择策略
            stream: 是否流式
        """
        system_text, contents = self._convert_messages(self._prepare_outgoing_messages(messages))
        generation_config: Dict[str, Any] = {
            "temperature": self._temperature,
            "maxOutputTokens": max(self._max_tokens, 1),
        }
        if response_format and response_format.get("type") in ("json_object", "json_schema"):
            generation_config["responseMimeType"] = "application/json"
        if not self._thinking_param_rejected:
            budget = self._resolved_thinking_budget()
            if budget is not None:
                generation_config["thinkingConfig"] = {
                    "thinkingBudget": budget,
                    "includeThoughts": True,
                }
        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": generation_config,
        }
        if system_text:
            payload["systemInstruction"] = {"parts": [{"text": system_text}]}
        if tools:
            payload["tools"] = [{
                "functionDeclarations": [
                    {
                        "name": tool.get("function", {}).get("name", ""),
                        "description": tool.get("function", {}).get("description", ""),
                        "parameters": tool.get("function", {}).get("parameters")
                        or {"type": "object", "properties": {}},
                    }
                    for tool in tools
                ],
            }]
            if not self._tool_choice_rejected:
                config = self._tool_config(tool_choice)
                if config:
                    payload["toolConfig"] = config
        payload.update(self._extra_body)
        return self._endpoint(stream), payload

    @staticmethod
    def _tool_config(tool_choice: Optional[str]) -> Optional[Dict[str, Any]]:
        """OpenAI 工具选择策略转 Gemini 调用模式

        Args:
            tool_choice: OpenAI 策略
        """
        if tool_choice == "required":
            return {"functionCallingConfig": {"mode": "ANY"}}
        if tool_choice == "auto":
            return {"functionCallingConfig": {"mode": "AUTO"}}
        if tool_choice == "none":
            return {"functionCallingConfig": {"mode": "NONE"}}
        return None

    def _convert_messages(
            self, messages: List[Dict[str, Any]],
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """OpenAI 消息列表转 Gemini systemInstruction + contents

        Args:
            messages: OpenAI 格式消息
        """
        system_texts: List[str] = []
        contents: List[Dict[str, Any]] = []
        tool_names: Dict[str, str] = {}
        for message in messages:
            role = str(message.get("role") or "user")
            content = message.get("content")
            if role == "system":
                text = extract_text(content)
                if text:
                    system_texts.append(text)
                continue
            if role == "tool":
                name = tool_names.get(str(message.get("tool_call_id") or ""), "tool")
                parts = [{"functionResponse": {
                    "name": name,
                    "response": self._tool_response_payload(extract_text(content)),
                }}]
                if contents and contents[-1]["role"] == "user" and all(
                        "functionResponse" in part for part in contents[-1]["parts"]):
                    contents[-1]["parts"].extend(parts)
                else:
                    contents.append({"role": "user", "parts": parts})
                continue
            if role == "assistant":
                parts = []
                text = extract_text(content)
                if text:
                    parts.append({"text": text})
                for tool_call in message.get("tool_calls") or []:
                    function = tool_call.get("function") or {}
                    name = str(function.get("name") or "")
                    tool_names[str(tool_call.get("id") or "")] = name
                    parts.append({"functionCall": {
                        "name": name,
                        "args": tool_arguments_dict(function.get("arguments")),
                    }})
                contents.append({"role": "model", "parts": parts or [{"text": " "}]})
                continue
            parts = []
            text = extract_text(content)
            if text:
                parts.append({"text": text})
            for media_type, payload in extract_images(content):
                if media_type:
                    parts.append({"inlineData": {
                        "mimeType": media_type,
                        "data": base64.b64encode(payload).decode("ascii"),
                    }})
                else:
                    parts.append({"fileData": {"fileUri": payload}})
            contents.append({"role": "user", "parts": parts or [{"text": " "}]})
        return "\n\n".join(text for text in system_texts if text), contents

    @staticmethod
    def _tool_response_payload(text: str) -> Dict[str, Any]:
        """把工具结果文本转换为 functionResponse.response 对象

        Args:
            text: 工具结果文本
        """
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return {"result": text}
        if isinstance(parsed, dict):
            return parsed
        return {"result": parsed}

    def _parse_message(self, data: Dict[str, Any]) -> Tuple[Dict[str, Any], LLMUsageStats]:
        """解析 generateContent 响应

        Args:
            data: 响应 JSON
        """
        candidates = data.get("candidates") or []
        parts = ((candidates[0] or {}).get("content") or {}).get("parts") if candidates else []
        texts: List[str] = []
        thoughts: List[str] = []
        tool_calls: List[Dict[str, Any]] = []
        for part in parts or []:
            # 思考模型的 thought 分片只作为推理内容, 不混入正文
            if part.get("thought") and "text" in part:
                thoughts.append(str(part.get("text") or ""))
                continue
            if "text" in part:
                texts.append(str(part.get("text") or ""))
            if "functionCall" in part:
                function_call = part["functionCall"] or {}
                tool_calls.append({
                    "id": f"call_{len(tool_calls)}",
                    "type": "function",
                    "function": {
                        "name": str(function_call.get("name") or ""),
                        "arguments": json.dumps(function_call.get("args") or {}, ensure_ascii=False),
                    },
                })
        message: Dict[str, Any] = {
            "role": "assistant",
            "content": "".join(texts) or None,
        }
        if thoughts:
            message["reasoning_content"] = "".join(thoughts)
        if tool_calls:
            message["tool_calls"] = tool_calls
        return message, self._usage_from_metadata(data.get("usageMetadata"))

    @staticmethod
    def _usage_from_metadata(metadata: Any) -> LLMUsageStats:
        """由 usageMetadata 构造用量统计

        Args:
            metadata: Gemini usageMetadata
        """
        if not isinstance(metadata, dict):
            return LLMUsageStats()
        return LLMUsageStats(
            prompt_tokens=int(metadata.get("promptTokenCount") or 0),
            cached_tokens=int(metadata.get("cachedContentTokenCount") or 0),
            completion_tokens=int(metadata.get("candidatesTokenCount") or 0),
        )

    def _consume_stream_event(
            self, event: Dict[str, Any], state: Dict[str, Any],
    ) -> Optional[Tuple[str, str, Optional[List[Dict[str, Any]]], Optional[str]]]:
        """解析 Gemini SSE 事件

        Args:
            event: 事件 JSON
            state: 本次流式调用共享状态
        """
        if event.get("usageMetadata"):
            state["usage"] = self._usage_from_metadata(event.get("usageMetadata"))
        candidates = event.get("candidates") or []
        if not candidates:
            return None
        candidate = candidates[0] or {}
        parts = (candidate.get("content") or {}).get("parts") or []
        texts: List[str] = []
        thoughts: List[str] = []
        tool_calls: List[Dict[str, Any]] = []
        for part in parts:
            # 思考分片单独走 reasoning 通道, 避免被当成正文推给用户
            if part.get("thought"):
                if "text" in part:
                    thoughts.append(str(part.get("text") or ""))
                continue
            if "text" in part:
                texts.append(str(part.get("text") or ""))
            if "functionCall" not in part:
                continue
            index = int(state.get("tool_index") or 0)
            state["tool_index"] = index + 1
            function_call = part["functionCall"] or {}
            tool_calls.append({
                "index": index,
                "id": f"call_{index}",
                "type": "function",
                "function": {
                    "name": str(function_call.get("name") or ""),
                    "arguments": json.dumps(function_call.get("args") or {}, ensure_ascii=False),
                },
            })
        text = "".join(texts)
        reasoning = "".join(thoughts)
        finish_reason = None
        raw_finish = candidate.get("finishReason")
        if raw_finish:
            finish_reason = _FINISH_REASON_MAP.get(str(raw_finish), "stop")
        if not text and not reasoning and not tool_calls and not finish_reason:
            return None
        return text, reasoning, tool_calls or None, finish_reason
