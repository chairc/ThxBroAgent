#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LLM 调用异常类型，供重试策略区分可重试与不可重试错误"""


class RetryableLLMError(Exception):
    """可重试的LLM错误

    触发场景：429(限流)、500/502/503/504(服务端错误)、网络瞬时故障。
    重试策略会按指数退避重试此类异常。
    """

    def __init__(self, message: str, status_code: int = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class NonRetryableLLMError(Exception):
    """不可重试的LLM错误

    触发场景：4xx(非429，请求格式错误、鉴权失败等)、参数非法。
    重试策略不会重试此类异常，直接抛出。
    """

    def __init__(self, message: str, status_code: int = None) -> None:
        super().__init__(message)
        self.status_code = status_code
