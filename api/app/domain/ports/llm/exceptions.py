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
