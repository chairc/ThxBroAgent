#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""基于OpenAI SDK的LLM调用实现，适配DeepSeek V4思考模式

DeepSeek V4思考模式参数说明：
- extra_body.thinking.type: "enabled"开启思考 / "disabled"关闭思考
- reasoning_effort: 思考强度，仅thinking=enabled时生效，取值low/medium/high/max/xhigh
- 思考模式下assistant响应携带reasoning_content字段，工具调用场景必须回传该字段

tenacity 包装网络层重试（429/5xx），语义错误仍由 BaseAgent 处理。
批次50增强: max_retries可配置 + 503/502专属退避策略(更长等待给服务端恢复时间)。
"""
import logging

from tenacity import (
    wait_exponential,
    RetryCallState,
)


logger = logging.getLogger(__name__)

# 可重试的 HTTP 状态码：限流与服务端瞬时错误
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

_REASONING_EFFORT_REJECT_MARKERS = ("1210", "reasoning_effort")

_TOOL_CHOICE_REJECT_MARKERS = ("tool_choice",)

_IMAGE_SIZE_REJECT_MARKERS = (
    "invalid base64", "too large", "max allowed size", "image size",
    "request too large", "payload too large",
)

_IMAGE_CAPABILITY_REJECT_MARKERS = (
    "image_url", "image data", "image input",
    "not support image", "images are not supported", "multimodal",
)

_IMAGE_DOWNSCALE_MAX_BYTES = 256 * 1024

_IMAGE_DOWNSCALE_MAX_WIDTH = 640

_SERVICE_UNAVAILABLE_CODES = {502, 503}

_SERVICE_UNAVAILABLE_BACKOFF = dict(multiplier=2, min=2, max=30)

_DEFAULT_BACKOFF = dict(multiplier=1, min=1, max=10)

_WATCHDOG_TIMEOUT_MARGIN_SECONDS = 60

def _select_wait_strategy(retry_state: RetryCallState) -> float:
    """根据异常状态码选择退避等待时间

    502/503(服务不可用): 指数退避 2s→4s→8s→16s→30s,给服务端充分恢复时间。
    其他可重试错误(429/500/504/超时): 指数退避 1s→2s→4s→8s→10s,快速重试。

    批次50根因: 会话f5c52cb2因503服务过载,原3次重试(max=8s)总等待~7s不足以等待服务恢复。
    """
    outcome = retry_state.outcome
    if outcome and outcome.failed:
        exc = outcome.exception()
        status_code = getattr(exc, "status_code", None)
        if status_code in _SERVICE_UNAVAILABLE_CODES:
            return wait_exponential(**_SERVICE_UNAVAILABLE_BACKOFF)(retry_state)
    return wait_exponential(**_DEFAULT_BACKOFF)(retry_state)


__all__ = [name for name in globals() if name.startswith("_")]
