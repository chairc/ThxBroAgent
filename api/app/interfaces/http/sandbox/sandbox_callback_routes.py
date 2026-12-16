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

"""沙箱回调端点(Batch 40 / 方向1: 沙箱异步任务通知)

设计目标:
- 接收沙箱 callback_agent 的 HTTP POST 回调,联动 TaskCallbackManager
- 沙箱任务完成后主动推送,替代 API 层轮询,延迟 < 1s

端点: POST /api/internal/sandbox/callback
载荷: {task_id, success, message, data, exit_code}

安全:
- 仅 Docker 内网可访问(api 容器仅暴露 8000 端口,沙箱在同一 Docker 网络)
- 不需要 JWT 认证(内部端点),但通过 Docker 网络隔离保障安全
"""
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal/sandbox", tags=["内部接口"])


class SandboxCallbackPayload(BaseModel):
    """沙箱回调载荷模型"""
    task_id: str
    success: bool
    message: str = ""
    data: Optional[Any] = None
    exit_code: int = -1


@router.post(
    path="/callback",
    summary="沙箱异步任务完成回调(内部端点)",
    description="接收沙箱 callback_agent 的任务完成通知,联动 TaskCallbackManager 唤醒等待方",
)
async def sandbox_callback(
        payload: SandboxCallbackPayload,
) -> Dict[str, Any]:
    """处理沙箱回调,通知等待中的 task_wait

    流程:
    1. 接收沙箱 callback_agent 的 POST 回调
    2. 调用 TaskCallbackManager.notify(task_id, payload) 唤醒等待方
    3. 返回确认(沙箱侧删除状态文件)

    降级: TaskCallbackManager 未注入或 notify 失败时返回 200(避免沙箱重试),
         等待方通过 task_wait 超时兜底

    Args:
        payload: 载荷数据
    """
    callback_manager = None
    try:
        from app.infrastructure.external.task_callback import RedisStreamTaskCallbackManager
        callback_manager = RedisStreamTaskCallbackManager()
    except Exception as e:
        logger.warning(
            f"Sandbox callback received but TaskCallbackManager creation failed, task_id={payload.task_id}: {e}"
        )
        return {"ok": True, "message": "callback_manager_unavailable"}

    try:
        await callback_manager.notify(
            payload.task_id,
            {
                "success": payload.success,
                "message": payload.message,
                "data": payload.data,
            },
        )
        logger.info(
            f"Sandbox callback processed successfully: task_id={payload.task_id}, "
            f"success={payload.success}, exit_code={payload.exit_code}"
        )
    except Exception as e:
        logger.error(
            f"Sandbox callback notify failed (returning 200 as fallback to avoid sandbox retry): "
            f"task_id={payload.task_id}, error={e}"
        )

    # E3异步工具事件化: 任务完成回流唤醒(跨副本路由,fire-and-forget不阻塞响应)
    # 句柄绑定即开关——async_tool_enabled未开启/未绑定的句柄claim落空即返回,
    # 旧路径零额外行为变化;唤醒异常由服务内部消化
    try:
        from app.application.sessions.wake.service import spawn_wake_task
        from app.bootstrap.wiring.sessions import get_session_wake_service

        wake_service = await get_session_wake_service()
        spawn_wake_task(wake_service.on_async_task_completed(
            payload.task_id,
            {
                "success": payload.success,
                "message": payload.message,
                "data": payload.data,
            },
        ))
    except Exception as e:
        logger.warning(
            f"Sandbox callback reflow wake-up scheduling failed (waiters still have task_wait fallback): "
            f"task_id={payload.task_id}, error={e}"
        )

    return {"ok": True}