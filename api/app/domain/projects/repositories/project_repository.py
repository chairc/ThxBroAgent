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

"""项目仓储协议定义

风格对齐 domain/repositories/automation_repository.py, 采用 Protocol 定义接口。
"""
from typing import List, Optional, Protocol

from app.domain.projects.models.project import Project


class ProjectRepository(Protocol):
    """项目仓储协议"""

    async def save(self, project: Project) -> None:
        """保存项目

        Args:
            project: 参数
        """
        ...

    async def get_by_id(self, project_id: str, *, for_update: bool = False) -> Optional[Project]:
        """按 ID 查询项目

        Args:
            project_id: 项目 ID
            for_update: 是否持有项目行锁直到事务结束
        """
        ...

    async def get_by_user(self, user_id: str) -> List[Project]:
        """按用户查询项目

        Args:
            user_id: 用户 ID
        """
        ...

    async def delete_by_id(self, project_id: str) -> None:
        """按 ID 删除项目

        Args:
            project_id: 项目 ID
        """
        ...
