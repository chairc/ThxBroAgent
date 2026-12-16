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

"""自动化webhook路由 - Q4事件触发入口(AuthMiddleware白名单放行, HMAC签名鉴权)

安全模型:
- 无JWT(外部系统调用),鉴权完全依赖任务级HMAC-SHA256签名+时间窗(±300s防重放);
- 不存在/类型不符统一404(防任务枚举),验签失败/超窗/停用返回422
  (ValidationError统一映射,与项目其余校验错误一致);
- 请求结果计量automation_webhook_requests_total{result}(Grafana观测触发健康度)。
"""
import logging

from fastapi import APIRouter, Depends, Request

from app.application.automation.service import AutomationService
from app.interfaces.schemas import Response
from app.bootstrap.wiring.automation import get_automation_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/automation/webhook", tags=["自动化Webhook模块"])


@router.post(
    path="/{task_id}",
    response_model=Response[dict],
    summary="webhook触发自动化任务(外部事件入口,HMAC签名鉴权)",
)
async def trigger_task_by_webhook(
        task_id: str,
        request: Request,
        service: AutomationService = Depends(get_automation_service),
) -> Response[dict]:
    """验签并触发webhook类型自动化任务

    请求头约定:
    - X-Webhook-Signature: hex(HMAC-SHA256(raw_body, 任务密钥))
    - X-Webhook-Timestamp: unix秒(±300s窗口)
    响应: {"execution_id", "session_id", "status"}(status=skipped表示被语义过滤
    或重叠保护跳过未建会话;前端/调用方可跳转会话页观察执行)

    Args:
        task_id: 任务 ID
        request: 请求对象
        service: 服务对象
    """
    raw_body = await request.body()
    execution = await service.trigger_webhook(
        task_id=task_id,
        raw_body=raw_body,
        signature=request.headers.get("X-Webhook-Signature", ""),
        timestamp=request.headers.get("X-Webhook-Timestamp", ""),
        # 来源白名单校验所需(反向代理场景由部署层保证X-Forwarded-For可信)
        source_ip=request.client.host if request.client else None,
    )
    # status透出: running(已触发)/skipped(语义过滤或重叠保护跳过,未建会话)
    return Response(data={
        "execution_id": execution.id,
        "session_id": execution.session_id,
        "status": execution.status.value,
    })