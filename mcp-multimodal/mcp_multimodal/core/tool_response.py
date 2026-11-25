#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""工具层统一响应构造。"""
import json


def error_response(message: str) -> str:
    """构造工具错误响应 JSON 字符串。

    Args:
        message: 面向调用方的错误文案

    Returns:
        ``{"error": message}`` 的 JSON 字符串（中文不转义）
    """
    return json.dumps({"error": message}, ensure_ascii=False)
