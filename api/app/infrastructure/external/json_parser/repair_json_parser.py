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

"""修复式 JSON 解析实现。

对 LLM 输出中的畸形 JSON 做容错解析，失败时抛出统一解析异常。
"""
import logging
from typing import Optional, Any, Union, Dict, List

import json_repair

from app.domain.ports.llm.json_parser import JSONParser

logger = logging.getLogger(__name__)


class RepairJSONParser(JSONParser):
    """基于修复逻辑的json解析器"""

    async def invoke(self, text: str, default_value: Optional[Any] = None) -> Union[Dict, List, Any]:
        """传递文本，并使用json修复库进行修复

        空文本处理策略:
        - 若调用方提供 default_value, 返回 default_value
        - 若未提供 default_value, 返回空 dict {} 而非抛出异常
          (防御性默认:避免未捕获异常导致会话中断,
           调用方应自行处理空 dict 的边界情况)

        Args:
            text: 文本内容
            default_value: 默认值
        """
        # 1.记录日志并判断text是否传递
        logger.info(f"Parsing JSON text: {text}")
        if not text or not text.strip():
            logger.warning("JSON text is empty, returning empty dict (defensive default)")
            return default_value if default_value is not None else {}

        # 2.存在数值则使用json_repair库修复并解析
        return json_repair.repair_json(text, ensure_ascii=False, return_objects=True)