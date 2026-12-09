#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""HTTP 协议 LLM 适配器基类。

为 Anthropic / Gemini 提供统一的 HTTP 客户端、并发限流、网络层重试、
SSE 流式解析骨架与用量上报；协议差异由子类实现
`_build_payload` / `_parse_message` / `_consume_stream_event`。
"""
import asyncio
import json
import logging
import time
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt

from app.core.config import get_settings
from app.domain.app_config.models.app_config import LLMConfig
from app.domain.ports.llm.llm import LLM, LLMStreamChunk
from app.domain.ports.llm.usage import LLMUsageStats, report_llm_usage
from app.infrastructure.external.llm.exceptions import (
    NonRetryableLLMError,
    RetryableLLMError,
)
from app.infrastructure.external.llm.openai_llm_support import (
    _WATCHDOG_TIMEOUT_MARGIN_SECONDS,
    _select_wait_strategy,
)

logger = logging.getLogger(__name__)

# 单条错误响应体最大保留长度（写入异常消息，便于排查）
_ERROR_BODY_LIMIT = 800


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
        # 非 OpenAI 协议不注入 DeepSeek thinking 参数
        self._thinking_enabled = False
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
        url, payload = self._build_payload(
            messages, tools, response_format if keep_response_format else None,
            tool_choice, stream=True,
        )
        state: Dict[str, Any] = {"usage": LLMUsageStats()}
        await self._acquire_slot()
        try:
            try:
                async with self._client.stream(
                        "POST", url, json=payload, headers=self._request_headers(),
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", errors="replace")
                        self._raise_status(response.status_code, body)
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
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise RetryableLLMError(f"{self.provider_name} streaming transport error: {e}") from e
            report_llm_usage(state.get("usage") or LLMUsageStats())
        finally:
            self._release_slot()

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
