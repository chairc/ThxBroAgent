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
