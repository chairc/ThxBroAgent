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

"""项目ORM模型

风格对齐 infrastructure/models/automation.py。
"""
import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, Text, text, PrimaryKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base
from app.domain.projects.models.project import Project


class ProjectModel(Base):
    """项目ORM模型"""
    __tablename__ = "projects"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_projects_id"),
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 项目id
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)  # 归属用户
    name: Mapped[str] = mapped_column(String(255), nullable=False)  # 项目名称
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )  # 项目描述
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        onupdate=datetime.now,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 更新时间

    @classmethod
    def from_domain(cls, project: Project) -> "ProjectModel":
        """从项目领域模型构建ORM模型

        Args:
            project: 项目
        """
        return cls(
            **project.model_dump(
                mode="python",
                exclude={"created_at", "updated_at"},
            )
        )

    def to_domain(self) -> Project:
        """将ORM模型转换为领域模型"""
        return Project.model_validate(self, from_attributes=True)

    def update_from_domain(self, project: Project) -> None:
        """从领域模型更新ORM数据

        Args:
            project: 项目
        """
        data = project.model_dump(
            mode="python",
            exclude={"id", "created_at", "updated_at"},
        )
        for field, value in data.items():
            setattr(self, field, value)