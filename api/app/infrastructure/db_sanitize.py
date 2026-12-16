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

"""PostgreSQL JSONB 数据清洗工具

PostgreSQL 的 JSONB/TEXT 列不支持 Unicode NULL 字符 (\u0000)，
当外部数据（如网页搜索结果、LLM 输出）含 \u0000 时会导致
asyncpg.UntranslatableCharacterError。

本模块提供递归清洗函数，在数据持久化前移除 \u0000 字符。
"""
from typing import Any

# PostgreSQL JSONB 不支持的字符：仅 \u0000 (NULL)
_NULL_CHAR = "\u0000"


def sanitize_for_postgres(data: Any) -> Any:
    """
    递归清洗数据，移除 PostgreSQL JSONB 不支持的 \u0000 字符

    :param data: 任意可序列化数据（dict/list/str/int/float/bool/None）
    :return: 清洗后的数据（不修改原始对象）

    Args:
        data: 数据
    """
    if isinstance(data, str):
        return data.replace(_NULL_CHAR, "")
    if isinstance(data, dict):
        return {key: sanitize_for_postgres(value) for key, value in data.items()}
    if isinstance(data, list):
        return [sanitize_for_postgres(item) for item in data]
    return data