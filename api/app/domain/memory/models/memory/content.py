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

"""记忆内容解析：多模态内容文本提取与数据解包。"""
import json
from typing import Any, Optional


class MemoryContentMixin:
    """记忆内容解析：多模态内容文本提取与数据解包。"""

    @staticmethod
    def _extract_text_from_content(content: Any) -> str:
        """从消息content中统一提取文本，兼容str和list两种格式

        工具结果在Memory中有两种存储格式：
        - str: 纯文本内容（多数工具）
        - list: 多模态格式 [{"type":"text","text":"..."},{"type":"image_url",...}]
                （browser_view等带截图的工具）

        本方法统一提取文本部分，避免isinstance(content,str)检查跳过list格式，
        导致多模态工具结果不被截断/摘要（session_summary始终为空的根因）。
        """
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            # 拼接所有text类型块的text字段，跳过image_url等非文本块
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text = item.get("text", "")
                    if text:
                        parts.append(text)
            return "\n".join(parts)
        return ""

    @staticmethod
    def _unpack_content_data(content: str) -> Optional[dict]:
        """解析工具返回的 content JSON，自动解包 data 子对象

        工具返回统一格式 {"success":bool,"message":str,"data":{...}}，
        此方法解析后返回 data 子对象（如果存在且为 dict），否则返回整个 dict。
        解析失败或 content 非 JSON 时返回 None。
        """
        try:
            data = json.loads(content)
            if isinstance(data, dict):
                inner = data.get("data")
                if isinstance(inner, dict):
                    return inner
                return data
        except (json.JSONDecodeError, TypeError):
            pass
        return None
