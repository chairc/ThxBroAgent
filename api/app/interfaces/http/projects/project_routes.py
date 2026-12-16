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

"""项目路由 - 项目CRUD + 会话归属调整(把对话移入/移出项目)

路由前缀: /projects, tags=["项目模块"]
鉴权: 全部端点 Depends(get_current_user_id), 服务层带归属校验
"""
import logging

from fastapi import APIRouter, Depends

from app.application.projects.service import ProjectService
from app.core.security import get_current_user_id
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.projects.project import (
    ProjectCreateRequest,
    ProjectRenameRequest,
    ProjectItem,
    ListProjectResponse,
    CreateProjectResponse,
    AssignSessionRequest,
)
from app.bootstrap.wiring.projects import get_project_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/projects", tags=["项目模块"])


def _to_project_item(project) -> ProjectItem:
    """项目领域模型→Schema

    时间字段统一经 as_utc 补UTC标识(详见 as_utc 文档)。
    """
    return ProjectItem(
        project_id=project.id,
        name=project.name,
        description=project.description,
        created_at=as_utc(project.created_at),
        updated_at=as_utc(project.updated_at),
    )


@router.post(
    path="",
    response_model=Response[CreateProjectResponse],
    summary="创建项目",
    description="创建一个新项目, 用于归类管理对话(会话)。",
)
async def create_project(
        request: ProjectCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: ProjectService = Depends(get_project_service),
) -> Response[CreateProjectResponse]:
    """创建项目

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    project = await service.create_project(
        user_id=current_user_id,
        name=request.name,
        description=request.description,
    )
    return Response.success(
        msg="创建项目成功",
        data=CreateProjectResponse(project_id=project.id),
    )


@router.get(
    path="",
    response_model=Response[ListProjectResponse],
    summary="我的项目列表",
)
async def list_projects(
        current_user_id: str = Depends(get_current_user_id),
        service: ProjectService = Depends(get_project_service),
) -> Response[ListProjectResponse]:
    """列出项目

    Args:
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    projects = await service.list_projects(current_user_id)
    return Response.success(
        data=ListProjectResponse(projects=[_to_project_item(p) for p in projects])
    )


@router.post(
    path="/assign-session",
    response_model=Response,
    summary="调整会话归属(移入/移出项目)",
    description="把指定对话移入目标项目; project_id传null表示移出项目(回到未分组)。",
)
async def assign_session(
        request: AssignSessionRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: ProjectService = Depends(get_project_service),
) -> Response:
    """分配会话

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.assign_session(
        user_id=current_user_id,
        session_id=request.session_id,
        project_id=request.project_id,
    )
    msg = "已移入项目" if request.project_id else "已移出项目"
    return Response.success(msg=msg)


@router.post(
    path="/{project_id}/rename",
    response_model=Response[ProjectItem],
    summary="重命名项目",
)
async def rename_project(
        project_id: str,
        request: ProjectRenameRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: ProjectService = Depends(get_project_service),
) -> Response[ProjectItem]:
    """重命名项目

    Args:
        project_id: 项目 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    project = await service.rename_project(current_user_id, project_id, request.name)
    return Response.success(msg="重命名项目成功", data=_to_project_item(project))


@router.post(
    path="/{project_id}/delete",
    response_model=Response,
    summary="删除项目",
    description="删除项目仅解绑归属, 不影响已生成的对话(会话)。",
)
async def delete_project(
        project_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: ProjectService = Depends(get_project_service),
) -> Response:
    """删除项目

    Args:
        project_id: 项目 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_project(current_user_id, project_id)
    return Response.success(msg="删除项目成功")