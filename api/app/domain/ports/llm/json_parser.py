#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""JSON 解析端口。

抽象对 LLM 返回的畸形 JSON 进行修复解析的能力。
"""
from typing import Protocol, Optional, Any, Union, Dict, List


class JSONParser(Protocol):
    """JSON解析器，用于解析json字符串并修复"""

    async def invoke(self, text: str, default_value: Optional[Any] = None) -> Union[Dict, List, Any]:
        """解析文本为 JSON，失败时尝试修复

        Args:
            text: 待解析文本
            default_value: 无法解析时返回的默认值

        Returns:
            dict | list | Any: 解析结果
        """
        ...
