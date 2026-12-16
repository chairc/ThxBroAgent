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

"""任务账本路由(只读): 跨会话聚合进行中任务、最近完成与工作产物

开关: TASK_LEDGER_ENABLED=on 时可用; 关闭时接口 404(与 Bot 注册表开关语义一致,
不暴露半成品能力), 页面入口同步隐藏。
鉴权: 需登录, 服务层按 user_id 硬过滤, 只返回本人数据。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.application.sessions.ledger.service import TaskLedgerService
from app.core.features import (
    is_ledger_signals_enabled,
    is_ledger_worker_view_enabled,
    is_session_origin_labels_enabled,
    is_task_ledger_enabled,
)
from app.core.security import get_current_user_id
from app.interfaces.schemas.base import Response, as_utc
from app.interfaces.schemas.sessions.task_ledger import (
    TaskArtifactItem,
    TaskLedgerCounts,
    TaskLedgerItem,
    TaskLedgerResponse,
    TaskWorkerItem,
    TaskWorkerView,
)
from app.bootstrap.wiring.sessions import get_task_ledger_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tasks", tags=["任务账本"])


def require_task_ledger_enabled() -> None:
    """任务账本开关守卫: 关闭时按接口不存在处理"""
    if not is_task_ledger_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The task ledger is not enabled",
        )


def _to_worker_view(raw: dict) -> TaskWorkerView:
    """子任务视图投影 → Schema(时间统一补 UTC 标识)"""
    return TaskWorkerView(
        total=raw.get("total", 0),
        running=raw.get("running", 0),
        waiting=raw.get("waiting", 0),
        pending=raw.get("pending", 0),
        completed=raw.get("completed", 0),
        state=raw.get("state", "pending"),
        items=[
            TaskWorkerItem(
                session_id=item["session_id"],
                title=item.get("title", ""),
                status=item.get("status", "pending"),
                latest_message=item.get("latest_message", ""),
                latest_message_at=as_utc(item.get("latest_message_at")),
            )
            for item in raw.get("items", [])
        ],
    )


def _to_item(
        raw: dict,
        include_signals: bool = False,
        include_origin: bool = False,
) -> TaskLedgerItem:
    """投影行 → Schema(时间统一补 UTC 标识)

    子任务视图仅在开关开启且该父任务确有子任务时下发; 未下发时字段保持
    "未设置", 配合 response_model_exclude_unset 让关闭态的响应与改动前逐项一致。
    等待原因/失败摘要同样按开关收口(此处再兜一层, 服务层未裁剪也不会外泄)。
    """
    kwargs = {
        "session_id": raw["session_id"],
        "title": raw["title"],
        "status": raw["status"],
        "latest_message": raw["latest_message"],
        "latest_message_at": as_utc(raw.get("latest_message_at")),
        "updated_at": as_utc(raw.get("updated_at")),
        "project_id": raw.get("project_id"),
        "project_name": raw.get("project_name"),
        "bot_id": raw.get("bot_id"),
        "automation_task_id": raw.get("automation_task_id"),
        "unread_message_count": raw.get("unread_message_count", 0),
        "file_count": raw.get("file_count", 0),
    }
    if raw.get("workers") is not None:
        kwargs["workers"] = _to_worker_view(raw["workers"])
    if include_signals and raw.get("wait_reason"):
        kwargs["wait_reason"] = raw["wait_reason"]
    if include_signals and raw.get("failure_summary"):
        kwargs["failure_summary"] = raw["failure_summary"]
    # P1-2 来源标签: 关闭态不入键, 响应与改动前逐项一致
    if include_origin and raw.get("origin"):
        kwargs["origin"] = raw["origin"]
        kwargs["origin_label"] = raw.get("origin_label")
        if raw.get("origin_from_session_id"):
            kwargs["origin_from_session_id"] = raw["origin_from_session_id"]
    return TaskLedgerItem(**kwargs)


def _to_artifact(raw: dict) -> TaskArtifactItem:
    """产物投影 → Schema(不暴露内部路径与直链)"""
    return TaskArtifactItem(
        file_id=raw["file_id"],
        filename=raw["filename"],
        extension=raw.get("extension", ""),
        mime_type=raw.get("mime_type", ""),
        size=raw.get("size", 0),
        sync_status=raw.get("sync_status", "SYNCED"),
        session_id=raw["session_id"],
        session_title=raw.get("session_title", ""),
        session_time=as_utc(raw.get("session_time")),
    )


@router.get(
    path="/ledger",
    response_model=Response[TaskLedgerResponse],
    response_model_exclude_unset=True,
    summary="任务账本(进行中/最近完成/工作产物)",
    description=(
        "跨会话只读聚合: 进行中(running/waiting/pending)、最近完成、工作产物。"
        "仅返回当前登录用户本人数据; TASK_LEDGER_ENABLED 关闭时接口 404。"
        "TASK_LEDGER_WORKER_VIEW_ENABLED 开启时, 每条任务附带其 Worker 子任务收敛视图。"
    ),
)
async def get_task_ledger(
        recent: int = Query(12, ge=1, le=50, description="最近完成任务条数"),
        artifacts: int = Query(20, ge=1, le=100, description="工作产物条数"),
        current_user_id: str = Depends(get_current_user_id),
        service: TaskLedgerService = Depends(get_task_ledger_service),
) -> Response[TaskLedgerResponse]:
    """获取任务账本

    Args:
        recent: 最近
        artifacts: 产物列表
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    require_task_ledger_enabled()
    include_signals = is_ledger_signals_enabled()
    include_origin = is_session_origin_labels_enabled()
    ledger = await service.get_ledger(
        user_id=current_user_id,
        recent_limit=recent,
        artifact_limit=artifacts,
        include_workers=is_ledger_worker_view_enabled(),
        include_signals=include_signals,
        include_origin=include_origin,
    )
    return Response.success(data=TaskLedgerResponse(
        running=[_to_item(item, include_signals, include_origin) for item in ledger["running"]],
        recent=[_to_item(item, include_signals, include_origin) for item in ledger["recent"]],
        artifacts=[_to_artifact(item) for item in ledger["artifacts"]],
        counts=TaskLedgerCounts(**ledger["counts"]),
    ))