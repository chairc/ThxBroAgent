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

"""基于 OpenAI SDK 的 OpenAI 兼容协议流式调用实现。

逐块解析 chat.completions 流式增量（正文、思考内容、tool_calls 分片），
采集 TTFT 与 usage，并把 SDK 异常转换为统一的可重试/不可重试错误；
适用于 DeepSeek/GLM/Qwen/Kimi 等 OpenAI 兼容服务。
"""
import logging
import time
from typing import List, Dict, Any, Optional, AsyncGenerator, Tuple

from openai import APIError, APIStatusError, APITimeoutError, APIConnectionError, RateLimitError

from app.domain.errors import ServerRequestsError
from app.domain.ports.llm.llm import LLMStreamChunk
from app.infrastructure.external.llm.exceptions import RetryableLLMError, NonRetryableLLMError
from app.domain.ports.llm.usage import (
    extract_usage,
    report_llm_usage,
    with_ttft,
)
from app.core.metrics import observe_llm_rate_limited

logger = logging.getLogger(__name__)

# 可重试的 HTTP 状态码：限流与服务端瞬时错误
from app.infrastructure.external.llm.http_retry import (
    _RETRYABLE_STATUS_CODES,
)


class OpenaiLlmStreamMixin:
    """OpenAI LLM 适配器的stream职责。"""

    _STREAM_USAGE_OPTIONS = {"include_usage": True}

    def _build_stream_kwargs(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
            keep_response_format: bool = False,
            *,
            include_usage: bool = True,
    ) -> Dict[str, Any]:
        """构造流式请求参数

        Args:
            messages: 消息列表
            tools: 工具列表
            response_format: 响应格式
            tool_choice: 工具选择策略
            keep_response_format: 是否保留响应格式
            include_usage: 是否请求末块携带 usage

        Returns:
            传给 chat.completions.create 的参数
        """
        create_kwargs = self._build_create_kwargs(
            messages, tools, response_format, tool_choice,
        )
        create_kwargs["stream"] = True
        # 可观测性(Phase 0): 请求末块携带usage(真实token数+缓存命中)
        if include_usage:
            create_kwargs["stream_options"] = dict(self._STREAM_USAGE_OPTIONS)
        # keep_response_format=False时移除response_format(默认行为,Summarize场景防JSON片段)
        # keep_response_format=True时保留(ReAct流式场景,delta_content仅累积不直推前端)
        if not keep_response_format:
            create_kwargs.pop("response_format", None)
        return create_kwargs

    async def _create_stream_response(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]],
            response_format: Dict[str, Any],
            tool_choice: str,
            keep_response_format: bool,
    ) -> Any:
        """建立流式连接并在 400 时按既有优先级自愈重发

        Args:
            messages: 消息列表
            tools: 工具列表
            response_format: 响应格式
            tool_choice: 工具选择策略
            keep_response_format: 是否保留响应格式

        Returns:
            SDK 流式响应对象
        """
        create_kwargs = self._build_stream_kwargs(
            messages, tools, response_format, tool_choice, keep_response_format,
        )
        try:
            return await self._client.chat.completions.create(**create_kwargs)
        except APIStatusError as e:
            recovered = await self._recover_stream_status_error(
                e,
                create_kwargs,
                messages=messages,
                tools=tools,
                response_format=response_format,
                tool_choice=tool_choice,
                keep_response_format=keep_response_format,
            )
            if recovered is None:
                raise
            return recovered

    async def _recover_stream_status_error(
            self,
            error: APIStatusError,
            create_kwargs: Dict[str, Any],
            *,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]],
            response_format: Dict[str, Any],
            tool_choice: str,
            keep_response_format: bool,
    ) -> Optional[Any]:
        """处理流式建连 400 的运行时自愈重发

        优先级保持既有实现：先移除 stream_options 重发；该分支命中后不再触发
        tool_choice/图片参数自愈（流式路径现状，拆分不改语义）。

        Args:
            error: SDK 抛出的 APIStatusError
            create_kwargs: 首次请求参数
            messages: 消息列表
            tools: 工具列表
            response_format: 响应格式
            tool_choice: 工具选择策略
            keep_response_format: 是否保留响应格式

        Returns:
            自愈重发后的流式响应；未命中任何自愈分支时返回 None
        """
        if getattr(error, "status_code", None) == 400 and "stream_options" in create_kwargs:
            # 部分兼容网关不支持stream_options(400): 降级重发,仅丢失流式usage统计
            logger.warning("LLM gateway does not support stream_options, resending with fallback (streaming usage stats lost)")
            create_kwargs.pop("stream_options", None)
            return await self._client.chat.completions.create(**create_kwargs)

        if self._should_recover_tool_choice(error, tool_choice):
            # 运行时参数自愈: required被网关拒绝→置位后重建kwargs重发
            # (流式路径tenacity不适用,局部重发;降级后不再发送tool_choice并恢复思考)
            self._tool_choice_rejected = True
            logger.warning(
                f"tool_choice='required' rejected by gateway (streaming, model {self._model_name}), "
                f"degraded to omitting the parameter and resending: {str(error)}"
            )
            retry_kwargs = self._build_stream_kwargs(
                messages, tools, response_format, None, keep_response_format,
            )
            return await self._client.chat.completions.create(**retry_kwargs)

        image_kind = self._classify_stream_image_rejection(error, messages)
        if image_kind:
            self._apply_stream_image_recovery(image_kind, error)
            retry_kwargs = self._build_stream_kwargs(
                messages, tools, response_format, tool_choice, keep_response_format,
                include_usage=False,
            )
            return await self._client.chat.completions.create(**retry_kwargs)

        return None

    def _should_recover_tool_choice(
            self,
            error: APIStatusError,
            tool_choice: str,
    ) -> bool:
        """判断 400 是否属于 tool_choice='required' 被拒的自愈场景

        Args:
            error: SDK 抛出的 APIStatusError
            tool_choice: 本次请求的工具选择策略

        Returns:
            是否应置位并去掉 tool_choice 重发
        """
        return (
            getattr(error, "status_code", None) == 400
            and tool_choice == "required"
            and not getattr(self, "_tool_choice_rejected", False)
            and self._is_tool_choice_rejection(str(error))
        )

    def _classify_stream_image_rejection(
            self,
            error: APIStatusError,
            messages: List[Dict[str, Any]],
    ) -> Optional[str]:
        """判断 400 是否属于图片被拒及对应语义档位

        Args:
            error: SDK 抛出的 APIStatusError
            messages: 本次请求消息

        Returns:
            "size" / "capability"；不适用时返回 None
        """
        if getattr(error, "status_code", None) != 400:
            return None
        if not self._supports_image_input or getattr(self, "_images_rejected", False):
            return None
        if not self._contains_image_url(messages):
            return None
        return self._classify_image_rejection(str(error))

    def _apply_stream_image_recovery(self, kind: str, error: APIStatusError) -> None:
        """记录图片自愈档位并输出降级日志

        Args:
            kind: 图片拒绝语义档位（size / capability）
            error: 触发的 APIStatusError
        """
        if kind == "capability" or getattr(self, "_image_downscale_done", False):
            self._images_rejected = True
            logger.warning(
                f"image_url content rejected by gateway (streaming, model {self._model_name}, kind={kind}), "
                f"degraded to stripping images and resending (subsequent requests in this session will omit images): {str(error)}"
            )
        else:
            self._image_downscale_done = True
            logger.warning(
                f"Image size rejected by gateway (streaming, model {self._model_name}), "
                f"downscaled (half budget/half width) and recompressed before resend to preserve multimodal capability: {str(error)}"
            )

    @staticmethod
    def _extract_stream_choice(
            choice: Any,
    ) -> Tuple[str, str, Optional[List[Dict[str, Any]]], Optional[str]]:
        """提取单个 choice 的增量内容与结束原因

        Args:
            choice: 流式 chunk 的首个 choice

        Returns:
            (delta_content, delta_reasoning, delta_tool_calls, finish_reason)
        """
        delta = choice.delta
        delta_content = ""
        delta_reasoning = ""
        delta_tool_calls = None

        if delta:
            if hasattr(delta, "content") and delta.content:
                delta_content = delta.content
            # 思考类模型（DeepSeek/GLM 等）的推理内容增量（SDK 扩展字段，用 hasattr 安全检查）
            if hasattr(delta, "reasoning_content") and delta.reasoning_content:
                delta_reasoning = delta.reasoning_content
            # 流式tool_calls增量(OpenAI SDK: delta.tool_calls按index分片返回)
            # 每个分片包含index/id/type/function.name/function.arguments的部分内容
            # 调用方按index累积合并,构建完整tool_calls
            if hasattr(delta, "tool_calls") and delta.tool_calls:
                delta_tool_calls = [
                    tc.model_dump(exclude_none=True) if hasattr(tc, "model_dump") else tc
                    for tc in delta.tool_calls
                ]

        finish_reason = choice.finish_reason if choice.finish_reason else None
        return delta_content, delta_reasoning, delta_tool_calls, finish_reason

    async def astream(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
            keep_response_format: bool = False,
    ) -> AsyncGenerator[LLMStreamChunk, None]:
        """流式调用LLM，yield LLMStreamChunk

        自动注入思考模式参数。
        keep_response_format=False(默认): 移除response_format,纯文本输出,防止JSON片段(Summarize场景)
        keep_response_format=True: 保留response_format,支持JSON输出(ReAct流式调用场景,
            delta_content仅累积不直推前端,JSON片段不会到达前端)
        不加 @retry：tenacity 与 async generator 不兼容，重试由调用方处理。
        网络层错误抛出 RetryableLLMError/NonRetryableLLMError，由调用方处理降级。

        并发限流: 信号量在整个流式连接期间持有(从首个chunk到流结束),
        通过finally确保generator被关闭时也能释放信号量。

        Args:
            messages: 消息列表
            tools: 工具列表
            response_format: 响应格式
            tool_choice: 工具选择策略
            keep_response_format: 是否保留响应格式
        """
        # 信号量在流式连接期间持有,generator关闭时finally释放
        lease = await self._acquire_slot("stream")
        try:
            logger.info(f"Calling OpenAI client to send streaming LLM request: {self._model_name}")
            request_start = time.monotonic()
            response = await self._create_stream_response(
                messages, tools, response_format, tool_choice, keep_response_format,
            )

            # 流式首内容token时间(TTFT)与末块usage的采集状态
            first_token_ts: Optional[float] = None
            pending_usage = None
            # 流式首chunk到达观测(TTFT瓶颈定位): 首chunk含keep-alive心跳块,
            # 与下方"首个携带实际内容"的TTFT互补,用于区分"网关慢"与"生成慢"
            first_chunk_seen = False

            async for chunk in response:
                if not first_chunk_seen:
                    first_chunk_seen = True
                    logger.info(
                        f"LLM streaming first chunk arrived: model={self._model_name}, "
                        f"{time.monotonic() - request_start:.1f}s since request start"
                    )
                # 末块携带usage(include_usage): choices为空,先提取再跳过
                if getattr(chunk, "usage", None) is not None:
                    pending_usage = chunk.usage
                if not chunk.choices:
                    continue

                delta_content, delta_reasoning, delta_tool_calls, finish_reason = (
                    self._extract_stream_choice(chunk.choices[0])
                )

                # TTFT: 首个携带实际内容的chunk(排除role-only块与keep-alive块)
                if first_token_ts is None and (delta_content or delta_reasoning or delta_tool_calls):
                    first_token_ts = time.monotonic()

                # 跳过完全空的块（keep-alive 心跳）
                if not delta_content and not delta_reasoning and not delta_tool_calls and not finish_reason:
                    continue

                yield LLMStreamChunk(
                    delta_content=delta_content,
                    delta_reasoning=delta_reasoning,
                    delta_tool_calls=delta_tool_calls,
                    finish_reason=finish_reason,
                )

            # 流正常结束: 上报本次调用usage与TTFT(异常路径不上报,保持降级语义)
            ttft = (first_token_ts - request_start) if first_token_ts is not None else None
            report_llm_usage(with_ttft(extract_usage(pending_usage), ttft))
        except RateLimitError as e:
            logger.warning(f"LLM streaming rate limited (429): {str(e)}")
            observe_llm_rate_limited("stream")
            raise RetryableLLMError(str(e), status_code=429) from e
        except APITimeoutError as e:
            logger.warning(f"LLM streaming request timed out: {str(e)}")
            raise RetryableLLMError(str(e)) from e
        except APIConnectionError as e:
            logger.warning(f"LLM streaming network connection failed: {str(e)}")
            raise RetryableLLMError(str(e)) from e
        except APIStatusError as e:
            status_code = getattr(e, "status_code", None) or (
                getattr(e.response, "status_code", None) if hasattr(e, "response") else None
            )
            if status_code in _RETRYABLE_STATUS_CODES:
                logger.warning(f"LLM streaming returned {status_code} error: {str(e)}")
                raise RetryableLLMError(str(e), status_code=status_code) from e
            logger.error(f"LLM streaming returned non-retryable {status_code} error: {str(e)}")
            raise NonRetryableLLMError(str(e), status_code=status_code) from e
        except APIError as e:
            status_code = getattr(e, "status_code", None)
            if status_code in _RETRYABLE_STATUS_CODES:
                raise RetryableLLMError(str(e), status_code=status_code) from e
            raise NonRetryableLLMError(str(e), status_code=status_code) from e
        except Exception as e:
            logger.error(f"Unknown error while calling OpenAI client in streaming mode: {str(e)}")
            raise ServerRequestsError("流式调用OpenAI客户端出错") from e
        finally:
            # 确保generator正常结束/异常/被关闭时都释放信号量
            await self._release_slot(lease)
