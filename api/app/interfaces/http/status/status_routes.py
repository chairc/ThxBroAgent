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

"""状态与存活探针路由。

提供需认证的状态详情与免认证的存活探针。
"""
import logging
from typing import List

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.application.status.service import StatusService
from app.core.i18n import localize_message
from app.domain.status.models.health_status import HealthStatus
from app.interfaces.http.dependencies import get_request_locale
from app.interfaces.schemas import Response
from app.bootstrap.wiring.status import get_status_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/status", tags=["状态模块"])


@router.get(
    path="",
    response_model=Response[List[HealthStatus]],
    summary="系统健康检查",
    description="检查系统的postgres、redis、fastapi等组件的状态信息。"
)
async def get_status(
        status_service: StatusService = Depends(get_status_service),
        locale: str = Depends(get_request_locale),
) -> Response:
    """系统健康检查，检查postgres/redis/fastapi/cos等服务

    Args:
        status_service: 状态服务
        locale: 请求语言
    """
    statues = await status_service.check_all()

    if any(item.status == "error" for item in statues):
        return Response.fail(503, localize_message("System service error", locale), statues)

    return Response.success(msg="系统健康检查成功", data=statues)


@router.get(
    path="/live",
    summary="存活探针(无认证,Docker/K8s健康检查专用)",
    description=(
        "供容器健康检查调用: 依赖(postgres/redis/cos等)正常返回HTTP 200,"
        "异常返回HTTP 503。响应不携带任何组件详情(区别于需认证的/api/status),"
        "无信息泄露,可安全免认证放行。"
    ),
)
async def liveness_probe(
        status_service: StatusService = Depends(get_status_service),
) -> JSONResponse:
    """无认证存活探针: 以真实HTTP状态码报告整体健康与否,不泄露组件清单与细节

    注意: 不能用Response.fail(503,...)——那只是响应体业务码,HTTP状态码仍为200,
    curl -f探针检测不到故障。必须直接返回HTTP 503。

    Args:
        status_service: 状态服务
    """
    statues = await status_service.check_all()

    if any(item.status == "error" for item in statues):
        # 刻意不返回组件数据: 异常细节走日志与需认证的/api/status查看
        logger.warning("Liveness probe: dependent component unhealthy (see logs or /api/status)")
        return JSONResponse(
            status_code=503,
            content={"code": 503, "msg": "unhealthy", "data": None},
        )

    return JSONResponse(
        status_code=200,
        content={"code": 200, "msg": "healthy", "data": None},
    )