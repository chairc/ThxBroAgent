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

"""HTTP 协议 LLM 适配器基类。

为 Anthropic / Gemini 提供统一的 HTTP 客户端、并发限流、网络层重试、
SSE 流式解析骨架与用量上报；协议差异由子类实现
`_build_payload` / `_parse_message` / `_consume_stream_event` 与
`_classify_param_rejection`。400 参数不兼容时按标志降级重发，
图片被拒时先降档重压缩、仍失败再持久剥离。
"""
import asyncio
import json
import logging
import time
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt

from app.core.config import get_settings
from app.domain.app_config.models.app_config import LLMConfig, ThinkingMode
from app.domain.ports.llm.llm import LLM, LLMStreamChunk
from app.domain.ports.llm.usage import LLMUsageStats, report_llm_usage
from app.infrastructure.external.llm.exceptions import (
    NonRetryableLLMError,
    RetryableLLMError,
)
from app.infrastructure.external.llm.http_message_codec import (
    classify_image_rejection,
    contains_image_url,
    downscale_image_url_blocks,
    strip_image_url_blocks,
)
from app.infrastructure.external.llm.http_retry import (
    _WATCHDOG_TIMEOUT_MARGIN_SECONDS,
    _select_wait_strategy,
)

logger = logging.getLogger(__name__)

# 单条错误响应体最大保留长度（写入异常消息，便于排查）
_ERROR_BODY_LIMIT = 800

# reasoning_effort → 思考预算 token 映射（Anthropic budget_tokens / Gemini thinkingBudget）
_THINKING_BUDGET_BY_EFFORT = {
    "low": 1024,
    "medium": 4096,
    "high": 8192,
    "max": 16384,
    "xhigh": 24576,
}

# 思考预算下限（Anthropic budget_tokens 最小 1024），同时为输出预留同等空间
_MIN_THINKING_BUDGET = 1024

# 400 参数降级重发上限（thinking / tool_choice / 图片降档 / 图片剥离）
_MAX_DEGRADE_ATTEMPTS = 5


class BaseHttpLLM(LLM):
    """HTTP 协议 LLM 适配器基类"""

    provider_name = "http"

    def __init__(self, llm_config: LLMConfig, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        """构造函数

        Args:
            llm_config: 运行时配置
            transport: 可选自定义传输层（测试注入）
        """
        self._config = llm_config
        self._model_name = llm_config.model_name
        self._temperature = llm_config.temperature
        self._max_tokens = llm_config.max_tokens
        self._extra_body = dict(llm_config.extra_body or {})
        self._max_retries = max(1, llm_config.max_retries)

        watchdog_ceiling = (
            get_settings().task_no_event_timeout_seconds - _WATCHDOG_TIMEOUT_MARGIN_SECONDS
        )
        self._timeout = max(30, min(llm_config.timeout_seconds, watchdog_ceiling))
        self._supports_image_input = llm_config.resolved_image_support
        # 思考模式按模型配置注入协议对应参数（Anthropic thinking / Gemini thinkingConfig）
        self._thinking_mode = llm_config.thinking_mode
        self._thinking_enabled = llm_config.thinking_mode == ThinkingMode.ENABLED
        self._thinking_budget = _THINKING_BUDGET_BY_EFFORT.get(
            llm_config.reasoning_effort, _THINKING_BUDGET_BY_EFFORT["high"],
        )
        # 运行时参数自愈：参数被 400 拒绝后置位，重发时不再下发
        self._thinking_param_rejected = False
        self._tool_choice_rejected = False
        # 图片兼容：体积类先降档重试一次，能力类/仍失败则持久剥离
        self._images_rejected = False
        self._image_downscale_done = False
        self._semaphore: Optional[asyncio.Semaphore] = (
            asyncio.Semaphore(llm_config.max_concurrency)
            if llm_config.max_concurrency > 0 else None
        )
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout),
            transport=transport,
            headers=dict(llm_config.extra_headers) or None,
        )

    # ==================== LLM 属性 ====================

    @property
    def model_name(self) -> str:
        """模型名称"""
        return self._model_name

    @property
    def temperature(self) -> float:
        """温度参数"""
        return self._temperature

    @property
    def max_tokens(self) -> int:
        """最大生成 token 数"""
        return self._max_tokens

    @property
    def supports_images(self) -> bool:
        """是否支持图像输入"""
        return self._supports_image_input

    @property
    def thinking_enabled(self) -> bool:
        """是否开启思考模式（HTTP 适配器不启用）"""
        return self._thinking_enabled

    async def aclose(self) -> None:
        """关闭底层 HTTP 客户端"""
        await self._client.aclose()

    # ==================== 子类必须实现 ====================

    def _build_payload(
            self,
            messages: List[Dict[str, Any]],
            tools: Optional[List[Dict[str, Any]]],
            response_format: Optional[Dict[str, Any]],
            tool_choice: Optional[str],
            stream: bool,
    ) -> Tuple[str, Dict[str, Any]]:
        """构造请求地址与请求体

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束
            tool_choice: 工具选择策略
            stream: 是否流式
        """
        raise NotImplementedError

    def _parse_message(self, data: Dict[str, Any]) -> Tuple[Dict[str, Any], LLMUsageStats]:
        """解析非流式响应为 OpenAI assistant 消息与用量

        Args:
            data: 响应 JSON
        """
        raise NotImplementedError

    def _consume_stream_event(
            self, event: Dict[str, Any], state: Dict[str, Any],
    ) -> Optional[Tuple[str, str, Optional[List[Dict[str, Any]]], Optional[str]]]:
        """解析单个 SSE 事件

        Args:
            event: 事件 JSON
            state: 本次流式调用共享状态

        Returns:
            (delta_content, delta_reasoning, delta_tool_calls, finish_reason)；
            无需产出时返回 None
        """
        raise NotImplementedError

    def _request_headers(self) -> Dict[str, str]:
        """鉴权与协议版本请求头"""
        return {}

    # ==================== 兼容兜底 ====================

    def _prepare_outgoing_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """按图片兼容标志处理请求消息（剥离或降档）

        Args:
            messages: OpenAI 格式消息

        Returns:
            处理后的消息列表
        """
        if self._images_rejected:
            return strip_image_url_blocks(messages)
        if self._image_downscale_done:
            return downscale_image_url_blocks(messages)
        return messages

    def _resolved_thinking_budget(self) -> Optional[int]:
        """解析本次请求可用的思考预算

        max_tokens 过小时不注入：Anthropic 要求 budget_tokens < max_tokens，
        且预算与输出都需保留最低空间。

        Returns:
            可用预算；不满足注入条件时返回 None
        """
        if not self._thinking_enabled:
            return None
        budget = min(self._thinking_budget, self._max_tokens - _MIN_THINKING_BUDGET)
        return budget if budget >= _MIN_THINKING_BUDGET else None

    def _classify_param_rejection(self, body: str) -> Optional[str]:
        """识别 400 响应中被网关拒绝的参数类别

        Args:
            body: 错误响应体

        Returns:
            "thinking" / "tool_choice"；未命中返回 None
        """
        return None

    def _thinking_injected(self, tool_choice: Optional[str]) -> bool:
        """本次请求是否实际下发了思考参数（子类按协议收窄条件）

        Args:
            tool_choice: 工具选择策略
        """
        return self._resolved_thinking_budget() is not None

    def _degrade_on_400(
            self,
            status_code: int,
            body: str,
            messages: List[Dict[str, Any]],
            tools: Optional[List[Dict[str, Any]]],
            tool_choice: Optional[str],
    ) -> bool:
        """400 时按参数类别置位降级标志，指示是否可重发

        Args:
            status_code: HTTP 状态码
            body: 响应体
            messages: 原始请求消息（判断是否含图片）
            tools: 工具 schema
            tool_choice: 工具选择策略

        Returns:
            True 表示已置位降级标志，可重发；False 表示不可恢复
        """
        if status_code != 400:
            return False
        kind = self._classify_param_rejection(body)
        if (kind == "thinking"
                and not self._thinking_param_rejected
                and self._thinking_injected(tool_choice)):
            self._thinking_param_rejected = True
            logger.warning(
                "%s rejected thinking parameters, retrying without them: %s",
                self.provider_name, (body or "")[:_ERROR_BODY_LIMIT],
            )
            return True
        if kind == "tool_choice" and tools and tool_choice and not self._tool_choice_rejected:
            self._tool_choice_rejected = True
            logger.warning(
                "%s rejected tool_choice=%r, retrying without it: %s",
                self.provider_name, tool_choice, (body or "")[:_ERROR_BODY_LIMIT],
            )
            return True
        if self._supports_image_input and not self._images_rejected and contains_image_url(messages):
            image_kind = classify_image_rejection(body)
            if image_kind == "capability" or (
                    image_kind == "size" and self._image_downscale_done):
                self._images_rejected = True
                logger.warning(
                    "%s rejected image input (kind=%s), retrying without images: %s",
                    self.provider_name, image_kind, (body or "")[:_ERROR_BODY_LIMIT],
                )
                return True
            if image_kind == "size":
                self._image_downscale_done = True
                logger.warning(
                    "%s rejected image size, downscaling before retry: %s",
                    self.provider_name, (body or "")[:_ERROR_BODY_LIMIT],
                )
                return True
        return False

    # ==================== 调用入口 ====================

    async def invoke(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """调用模型并返回 OpenAI 格式 assistant 消息

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束
            tool_choice: 工具选择策略
        """
        result: Optional[Dict[str, Any]] = None
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(RetryableLLMError),
            stop=stop_after_attempt(self._max_retries),
            wait=_select_wait_strategy,
            reraise=True,
        ):
            with attempt:
                result = await self._invoke_once(messages, tools, response_format, tool_choice)
        return result

    async def astream(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
            keep_response_format: bool = False,
    ) -> AsyncGenerator[LLMStreamChunk, None]:
        """流式调用模型

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束
            tool_choice: 工具选择策略
            keep_response_format: 是否保留响应格式（HTTP 协议无该参数，忽略）
        """
        state: Dict[str, Any] = {"usage": LLMUsageStats()}
        await self._acquire_slot()
        response: Optional[httpx.Response] = None
        try:
            response = await self._open_stream(
                messages, tools, response_format, tool_choice, keep_response_format,
            )
            try:
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        logger.debug("Skipped malformed SSE event: %s", raw[:200])
                        continue
                    consumed = self._consume_stream_event(event, state)
                    if consumed is None:
                        continue
                    delta_content, delta_reasoning, delta_tool_calls, finish_reason = consumed
                    if not delta_content and not delta_reasoning and not delta_tool_calls and not finish_reason:
                        continue
                    yield LLMStreamChunk(
                        delta_content=delta_content,
                        delta_reasoning=delta_reasoning,
                        delta_tool_calls=delta_tool_calls,
                        finish_reason=finish_reason,
                    )
            finally:
                await response.aclose()
            report_llm_usage(state.get("usage") or LLMUsageStats())
        finally:
            self._release_slot()

    async def _open_stream(
            self,
            messages: List[Dict[str, Any]],
            tools: Optional[List[Dict[str, Any]]],
            response_format: Optional[Dict[str, Any]],
            tool_choice: Optional[str],
            keep_response_format: bool,
    ) -> httpx.Response:
        """建立流式连接；400 参数不兼容时按降级标志重建请求重发

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束
            tool_choice: 工具选择策略
            keep_response_format: 是否保留响应格式

        Returns:
            状态码小于 400 的流式响应

        Raises:
            RetryableLLMError: 网络层错误
            NonRetryableLLMError: 不可恢复的 HTTP 错误
        """
        for attempt in range(_MAX_DEGRADE_ATTEMPTS):
            url, payload = self._build_payload(
                messages, tools, response_format if keep_response_format else None,
                tool_choice, stream=True,
            )
            request = self._client.build_request(
                "POST", url, json=payload, headers=self._request_headers(),
            )
            try:
                response = await self._client.send(request, stream=True)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise RetryableLLMError(
                    f"{self.provider_name} streaming transport error: {e}",
                ) from e
            if response.status_code < 400:
                return response
            status_code = response.status_code
            body = (await response.aread()).decode("utf-8", errors="replace")
            await response.aclose()
            if attempt + 1 < _MAX_DEGRADE_ATTEMPTS and self._degrade_on_400(
                    status_code, body, messages, tools, tool_choice,
            ):
                continue
            self._raise_status(status_code, body)
        raise NonRetryableLLMError(f"{self.provider_name} streaming request failed")

    # ==================== 内部辅助 ====================

    async def _invoke_once(
            self,
            messages: List[Dict[str, Any]],
            tools: Optional[List[Dict[str, Any]]],
            response_format: Optional[Dict[str, Any]],
            tool_choice: Optional[str],
    ) -> Dict[str, Any]:
        """执行单次非流式调用（不含重试）

        Args:
            messages: OpenAI 格式消息
            tools: 工具 schema
            response_format: 响应格式约束
            tool_choice: 工具选择策略
        """
        url, payload = self._build_payload(messages, tools, response_format, tool_choice, stream=False)
        await self._acquire_slot()
        try:
            start = time.monotonic()
            try:
                response = await self._client.post(
                    url, json=payload, headers=self._request_headers(),
                )
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise RetryableLLMError(f"{self.provider_name} transport error: {e}") from e
            if response.status_code >= 400:
                if self._degrade_on_400(
                        response.status_code, response.text, messages, tools, tool_choice,
                ):
                    raise RetryableLLMError(
                        f"{self.provider_name} HTTP {response.status_code}: "
                        f"degraded incompatible parameter(s), retrying",
                        status_code=response.status_code,
                    )
                self._raise_status(response.status_code, response.text)
            try:
                data = response.json()
            except ValueError as e:
                raise NonRetryableLLMError(
                    f"{self.provider_name} returned non-JSON response",
                ) from e
            message, stats = self._parse_message(data)
            report_llm_usage(stats)
            logger.debug(
                "%s call finished: model=%s latency=%.2fs",
                self.provider_name, self._model_name, time.monotonic() - start,
            )
            return message
        finally:
            self._release_slot()

    @staticmethod
    def _raise_status(status_code: int, body: str) -> None:
        """按状态码抛出可重试/不可重试异常

        Args:
            status_code: HTTP 状态码
            body: 响应体文本
        """
        detail = (body or "")[:_ERROR_BODY_LIMIT]
        message = f"HTTP {status_code}: {detail}"
        if status_code == 429 or status_code >= 500:
            raise RetryableLLMError(message, status_code=status_code)
        raise NonRetryableLLMError(message, status_code=status_code)

    async def _acquire_slot(self) -> None:
        """获取并发槽位"""
        if self._semaphore is not None:
            await self._semaphore.acquire()

    def _release_slot(self) -> None:
        """释放并发槽位"""
        if self._semaphore is not None:
            self._semaphore.release()
