#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LLM 调用异常类型

定义已下沉到 `app.domain.ports.llm.exceptions`，本模块保留导入路径兼容。
"""
from app.domain.ports.llm.exceptions import NonRetryableLLMError, RetryableLLMError

__all__ = ["RetryableLLMError", "NonRetryableLLMError"]
