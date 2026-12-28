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

"""管理端工具包与工具加载状态只读路由。

路由前缀: /admin, tags=["系统管理"]；权限按 `admin.tools.read` 判定。
"""
from fastapi import APIRouter

from app.interfaces.schemas.admin.admin import (
    AdminToolLoadingStatusResponse,
    AdminToolPackItem,
    AdminToolPackListResponse,
    AdminToolPackToolItem,
)
from app.interfaces.schemas.base import Response

router = APIRouter(prefix="/admin", tags=["系统管理"])


# ==================== 工具包描述符(S3插件化) ====================

@router.get(
    path="/tool-packs",
    response_model=Response[AdminToolPackListResponse],
    summary="工具包描述符列表",
    description=(
        "S3插件化: 内置工具包注册层元数据(名称/版本/适用环境/效果声明/工具清单)"
        "——工具协议与执行器零改动,清单经类级@tool自省静态派生零漂移;"
        "effect_warnings为效果声明联动警示(实际分级高于包声明,审批拦截不受影响)"
    ),
)
async def list_tool_packs() -> Response[AdminToolPackListResponse]:
    """列出可用工具包及工具"""
    from app.domain.agents.tools.pack_registry import TOOL_PACKS

    packs = [
        AdminToolPackItem(
            name=p.name,
            display_name=p.display_name,
            description=p.description,
            version=p.version,
            environment=p.environment.value,
            declared_effect=p.declared_effect.value,
            optional=p.optional,
            dynamic_manifest=p.dynamic_manifest,
            tools=[
                AdminToolPackToolItem(
                    name=t.name, description=t.description, effect=t.effect.value,
                )
                for t in p.tool_manifest()
            ],
            effect_warnings=p.effect_warnings(),
        )
        for p in TOOL_PACKS
    ]
    return Response.success(data=AdminToolPackListResponse(packs=packs))


@router.get(
    path="/tool-loading",
    response_model=Response[AdminToolLoadingStatusResponse],
    summary="工具加载状态(只读)",
    description=(
        "U7: 当前工具加载模式(full/group)、按组装载后的各组工具数与总数、降级原因。"
        "优先返回本副本最近一次真实装配快照;未运行过任务时按配置静态推导。"
        "切换方式: config.yaml 的 tool_loading.mode/groups 或环境变量 "
        "TOOL_LOADING_MODE/TOOL_LOADING_GROUPS(默认 full,需重启生效)。"
    ),
)
async def get_tool_loading_status() -> Response[AdminToolLoadingStatusResponse]:
    """查询当前工具加载状态快照"""
    from app.domain.agents.tools.pack_registry import (
        describe_tool_loading,
        get_latest_tool_loading_snapshot,
    )

    snapshot = get_latest_tool_loading_snapshot()
    source = "runtime"
    if snapshot is None:
        snapshot = describe_tool_loading()
        source = "config"

    return Response.success(data=AdminToolLoadingStatusResponse(
        mode=snapshot.mode,
        requested_groups=list(snapshot.requested_groups),
        loaded_packs=dict(snapshot.loaded_packs),
        total_tools=snapshot.total_tools,
        degraded_reason=snapshot.degraded_reason,
        source=source,
    ))
