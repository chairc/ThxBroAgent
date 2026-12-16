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

"""基于 OpenAI SDK 的 OpenAI 兼容协议调用实现（DeepSeek/GLM/Qwen/Kimi 等通用）。

思考类参数说明（按模型配置透传，仅部分厂商支持）：
- extra_body.thinking.type: "enabled" 开启思考 / "disabled" 关闭思考
- reasoning_effort: 思考强度，仅思考开启时生效，取值 low/medium/high/max/xhigh
- 思考模式下 assistant 响应可能携带 reasoning_content，工具调用场景需按厂商要求回传

tenacity 仅重试网络层错误（429/5xx/超时），语义错误仍由 BaseAgent 处理。
批次50增强：max_retries 可配置 + 503/502 专属退避策略（更长等待给服务端恢复时间）。
"""
import logging
from typing import List, Dict, Any, Optional

from openai import APIError, APIStatusError, APITimeoutError, APIConnectionError, RateLimitError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
)

from app.domain.errors import ServerRequestsError
from app.domain.ports.llm.dsml_parser import parse_dsml_to_tool_calls, strip_dsml_artifacts
from app.infrastructure.external.llm.exceptions import RetryableLLMError, NonRetryableLLMError
from app.domain.ports.llm.usage import (
    extract_usage,
    report_llm_usage,
)
from app.core.metrics import observe_llm_rate_limited

logger = logging.getLogger(__name__)

# 可重试的 HTTP 状态码：限流与服务端瞬时错误
from app.infrastructure.external.llm.http_retry import (
    _RETRYABLE_STATUS_CODES,
    _select_wait_strategy,
)


class OpenaiLlmInvocationMixin:
    """OpenAI LLM 适配器的invocation职责。"""

    async def _invoke_once(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """执行单次LLM调用(不含重试逻辑)

        并发限流: 信号量仅在API调用期间持有,tenacity重试等待期间释放,
        避免重试等待占用并发槽位导致吞吐下降。

        将SDK异常转换为RetryableLLMError/NonRetryableLLMError,
        供 invoke() 的 AsyncRetrying 按异常类型决定是否重试。

        - RetryableLLMError: 429/500/502/503/504/超时/网络故障 → tenacity重试
        - NonRetryableLLMError: 4xx(非429) → 不重试,直接抛出
        - ServerRequestsError: 未知异常 → 不重试,直接抛出
        """
        # 信号量包裹实际API调用,重试等待期间释放(acquire在try外,release在finally)
        lease = await self._acquire_slot("invoke")
        try:
            return await self._invoke_once_inner(
                messages, tools, response_format, tool_choice
            )
        finally:
            await self._release_slot(lease)

    async def _invoke_once_inner(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """执行单次LLM API调用(信号量由_invoke_once管理)"""
        try:
            create_kwargs = self._build_create_kwargs(
                messages, tools, response_format, tool_choice
            )
            response = await self._client.chat.completions.create(**create_kwargs)
            logger.debug(f"OpenAI client response: {response.model_dump()}")
            # 可观测性: 上报供应商侧真实usage(含前缀缓存命中token,Phase 0)
            report_llm_usage(extract_usage(getattr(response, "usage", None)))
            message = response.choices[0].message.model_dump()
            return self._normalize_dsml_response(message, tools)
        except RetryableLLMError:
            raise
        except NonRetryableLLMError:
            raise
        except RateLimitError as e:
            logger.warning(f"LLM rate limited (429), tenacity will retry automatically: {str(e)}")
            observe_llm_rate_limited("invoke")
            raise RetryableLLMError(str(e), status_code=429) from e
        except APITimeoutError as e:
            logger.warning(f"LLM request timed out, tenacity will retry automatically: {str(e)}")
            raise RetryableLLMError(str(e)) from e
        except APIConnectionError as e:
            logger.warning(f"LLM network connection failed, tenacity will retry automatically: {str(e)}")
            raise RetryableLLMError(str(e)) from e
        except APIStatusError as e:
            status_code = getattr(e, "status_code", None) or (
                getattr(e.response, "status_code", None) if hasattr(e, "response") else None
            )
            if status_code in _RETRYABLE_STATUS_CODES:
                logger.warning(f"LLM returned {status_code} error, tenacity will retry automatically: {str(e)}")
                raise RetryableLLMError(str(e), status_code=status_code) from e
            # 运行时参数自愈: reasoning_effort取值被网关拒绝(供应商差异,GLM code 1210
            # 仅支持low/high/max等)→降级去掉该参数转可重试,tenacity重发即自愈;
            # 会话c1254fc9根因(400 code 1210)的运行时兜底,与配置层正确取值双保险
            if (self._thinking_enabled
                    and not getattr(self, "_reasoning_effort_rejected", False)
                    and self._is_reasoning_effort_rejection(str(e))):
                self._reasoning_effort_rejected = True
                logger.warning(
                    f"reasoning_effort={self._reasoning_effort!r} rejected by gateway "
                    f"(model {self._model_name}), degraded to omitting the parameter and retrying: {str(e)}"
                )
                raise RetryableLLMError(str(e), status_code=status_code) from e
            # 运行时参数自愈: tool_choice="required"被网关拒绝→置位后tenacity重发,
            # _build_create_kwargs不再发送tool_choice并恢复思考(回退兼容模式);
            # 与_reasoning_effort_rejected同模式,防供应商不支持required时持续400
            if (status_code == 400
                    and tool_choice == "required"
                    and not getattr(self, "_tool_choice_rejected", False)
                    and self._is_tool_choice_rejection(str(e))):
                self._tool_choice_rejected = True
                logger.warning(
                    f"tool_choice='required' rejected by gateway (model {self._model_name}), "
                    f"degraded to omitting the parameter and retrying: {str(e)}"
                )
                raise RetryableLLMError(str(e), status_code=status_code) from e
            # 运行时图片自愈(cbfaf8d7, 对齐hermes两档语义): 体积类拒图先降档
            # 重压缩重试一次(保多模态能力); 能力类/降档后仍拒才持久剥离。
            # 防死循环门: 请求无image_url块时不触发(纯文本请求原样重放无意义)
            if (status_code == 400
                    and self._supports_image_input
                    and not getattr(self, "_images_rejected", False)
                    and self._contains_image_url(messages)
                    and (kind := self._classify_image_rejection(str(e)))):
                if kind == "capability" or getattr(self, "_image_downscale_done", False):
                    self._images_rejected = True
                    logger.warning(
                        f"image_url content rejected by gateway (model {self._model_name}, kind={kind}), "
                        f"degraded to stripping images and retrying (subsequent requests in this session will omit images): {str(e)}"
                    )
                else:
                    self._image_downscale_done = True
                    logger.warning(
                        f"Image size rejected by gateway (model {self._model_name}), "
                        f"downscaled (half budget/half width) and recompressed before retry to preserve multimodal capability: {str(e)}"
                    )
                raise RetryableLLMError(str(e), status_code=status_code) from e
            logger.error(f"LLM returned non-retryable {status_code} error: {str(e)}")
            raise NonRetryableLLMError(str(e), status_code=status_code) from e
        except APIError as e:
            # 通用API错误，按状态码区分（部分SDK不抛APIStatusError）
            status_code = getattr(e, "status_code", None)
            if status_code in _RETRYABLE_STATUS_CODES:
                logger.warning(f"LLM returned {status_code} error (APIError), tenacity will retry automatically: {str(e)}")
                raise RetryableLLMError(str(e), status_code=status_code) from e
            logger.error(f"LLM returned non-retryable API error: {str(e)}")
            raise NonRetryableLLMError(str(e), status_code=status_code) from e
        except Exception as e:
            logger.error(f"Unknown error while calling OpenAI client: {str(e)}")
            raise ServerRequestsError("调用OpenAI客户端向LLM发起请求出错") from e

    async def invoke(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """调用LLM并返回assistant消息字典

        自动注入思考模式参数(extra_body/reasoning_effort)，
        工具调用场景下parallel_tool_calls强制为False防止多工具并发。
        网络层错误（429/5xx）由 tenacity 自动重试，4xx 不重试。

        批次50增强:
        - max_retries 从 LLMConfig 读取(默认5次,原硬编码3次)
        - 502/503 服务不可用使用更长退避(max=30s),给服务端恢复时间
        - 其他可重试错误使用较短退避(max=10s),快速重试

        Args:
            messages: 消息列表
            tools: 工具列表
            response_format: 响应格式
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
                result = await self._invoke_once(
                    messages, tools, response_format, tool_choice
                )
        return result

    @staticmethod
    def _normalize_dsml_response(
            message: Dict[str, Any], tools: List[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """检测并转换 DeepSeek DSML 标记为标准 tool_calls,并清理残余标记（其他厂商不会产生）

        两层处理确保DSML标记不会泄漏到用户输出:
        1. 工具调用场景(tools非空且无标准tool_calls): 解析DSML为标准tool_calls
        2. 所有场景(含summarize等无tools场景): 清理content中残余DSML标记

        根因: summarize调用LLM时tools_enabled=False,导致tools=None。
        若LLM异常输出DSML工具调用标记,旧逻辑因`not tools`提前返回,
        DSML标记直接泄漏到最终MessageEvent(is_final=True)。
        """
        content = message.get("content")
        if not content:
            return message

        # 1.工具调用场景: 尝试将DSML解析为标准tool_calls
        if tools and not message.get("tool_calls"):
            cleaned_content, dsml_tool_calls = parse_dsml_to_tool_calls(content)
            if dsml_tool_calls:
                message["tool_calls"] = dsml_tool_calls
                message["content"] = cleaned_content if cleaned_content else None
                return message
            # DSML解析未提取到工具调用,继续执行清理逻辑

        # 2.所有场景: 清理content中残余的DSML标记,防止泄漏到用户输出
        # 覆盖summarize等无tools场景,以及DSML解析失败但有残余标记的场景
        if "DSML" in content:
            cleaned = strip_dsml_artifacts(content)
            if cleaned != content:
                message["content"] = cleaned

        return message

