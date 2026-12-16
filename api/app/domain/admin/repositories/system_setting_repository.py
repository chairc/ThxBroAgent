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

"""系统设置仓储协议"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class ISystemSettingRepository(ABC):
    """系统设置仓储接口"""

    @abstractmethod
    async def get_all(self) -> Dict[str, Any]:
        """查询全部系统设置
        """
        ...

    @abstractmethod
    async def upsert_many(self, values: Dict[str, Any], updated_by: str | None = None) -> None:
        """批量新增或更新记录

        Args:
            values: 字段键值对
            updated_by: 参数
        """
        ...

    @abstractmethod
    async def delete_many(self, keys: List[str]) -> int:
        """批量删除系统设置

        Args:
            keys: 参数
        """
        ...
