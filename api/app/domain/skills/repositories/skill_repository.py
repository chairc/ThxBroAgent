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

"""Skills仓库接口 - 定义技能持久化的抽象协议"""
from abc import ABC, abstractmethod
from typing import Optional, List

from app.domain.skills.models.skill import Skill


class ISkillRepository(ABC):
    """技能仓储
    """
    @abstractmethod
    async def get_all(self) -> List[Skill]:
        """查询全部技能
        """
        ...

    @abstractmethod
    async def get_all_paged(
            self, page: int = 1, page_size: int = 20, q: str = "",
    ) -> tuple:
        """分页查询技能

        Args:
            page: 页码
            page_size: 每页数量
            q: 搜索关键词
        """
        ...

    @abstractmethod
    async def get_by_name(self, name: str) -> Optional[Skill]:
        """按名称查询技能

        Args:
            name: 名称
        """
        ...

    @abstractmethod
    def stat_fingerprint(self) -> str:
        """当前持久层stat指纹(同步): 供同步上下文(如提示词缓存)做新鲜度检查"""
        ...

    @abstractmethod
    async def refresh(self) -> None:
        """刷新记录状态
        """
        ...

    @abstractmethod
    async def write_enabled(self, name: str, enabled: bool) -> bool:
        """写入启用状态

        Args:
            name: 名称
            enabled: 是否启用
        """
        ...

    @abstractmethod
    async def write_content(self, name: str, content: str) -> bool:
        """写入内容

        Args:
            name: 名称
            content: 内容
        """
        ...

    async def read_asset(self, name: str, relative_path: str) -> Optional[bytes]:
        """读取资产内容

        Args:
            name: 名称
            relative_path: 参数
        """
        return None