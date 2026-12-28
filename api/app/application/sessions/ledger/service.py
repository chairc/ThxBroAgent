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

"""任务账本应用服务(对标 TRAE 宝的"进度与成果统一汇总")

职责:
- 把当前用户的会话投影为三类视图: 进行中 / 最近完成 / 工作产物
- 只读聚合, 不新增任务实体、不双写状态、不改执行链路
- 会话即任务(session-as-task): 后续若引入独立 Task 实体, 此处投影可平滑替换

分层约定:
- 只依赖 UoW 仓储的轻量查询, 不直接访问 ORM
- 状态分组与产物筛选为纯函数, 便于单测
"""
import logging
from typing import Any, Callable, Dict, List, Optional

from app.domain.sessions.models.session import ACTIVE_SESSION_STATUSES as RUNNING_STATUSES, SessionStatus
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.sessions.projections.session_origin import build_origin_fields

logger = logging.getLogger(__name__)

# 进行中排序权重: 真正在执行的排前面, 等待人类响应的次之, 准备中的最后
_RUNNING_ORDER = {
    SessionStatus.RUNNING.value: 0,
    SessionStatus.WAITING.value: 1,
    SessionStatus.PENDING.value: 2,
}

# 同步失败/丢失的产物不进入"工作产物"列表(仍保留在会话内可排查)
_ARTIFACT_EXCLUDED_SYNC = frozenset({"FAILED", "LOST"})

# 历史窗口上限，活跃会话单独返回，不占历史名额
_MAX_SCAN_SESSIONS = 60

# 单个父任务在账本中最多附带展示的子任务条数(计数仍按全量, 列表只截断展示)
_WORKER_ITEM_LIMIT = 10

# 子任务计数覆盖的会话状态(未知状态按 pending 计入, 保证 total 与分项之和一致)
_WORKER_STATUSES = (
    SessionStatus.PENDING.value,
    SessionStatus.RUNNING.value,
    SessionStatus.WAITING.value,
    SessionStatus.COMPLETED.value,
)


def build_worker_view(
        worker_rows: List[Dict[str, Any]],
        item_limit: int = _WORKER_ITEM_LIMIT,
) -> Dict[str, Any]:
    """父任务下的子任务视图(纯函数, 单测入口)

    state 取最需要用户关注的一档: 有等待 > 有运行/准备 > 全部结束。
    子任务失败信号不落库(Worker 失败经工具结果回流父会话), 因此这里只按
    会话状态收敛, 不臆造失败计数; 失败原因保留在子任务最新消息中可见。

    Args:
        worker_rows: Worker 行数据
        item_limit: 条目上限
    """
    rows = [row for row in worker_rows if row.get("session_id")]
    counts = {status: 0 for status in _WORKER_STATUSES}
    for row in rows:
        status = row.get("status") or SessionStatus.PENDING.value
        counts[status if status in counts else SessionStatus.PENDING.value] += 1

    if counts[SessionStatus.WAITING.value]:
        state = SessionStatus.WAITING.value
    elif counts[SessionStatus.RUNNING.value] or counts[SessionStatus.PENDING.value]:
        state = SessionStatus.RUNNING.value
    else:
        state = SessionStatus.COMPLETED.value

    return {
        "total": len(rows),
        "running": counts[SessionStatus.RUNNING.value],
        "waiting": counts[SessionStatus.WAITING.value],
        "pending": counts[SessionStatus.PENDING.value],
        "completed": counts[SessionStatus.COMPLETED.value],
        "state": state,
        "items": [
            {
                "session_id": row["session_id"],
                "title": row.get("title") or "未命名子任务",
                "status": row.get("status") or SessionStatus.PENDING.value,
                "latest_message": row.get("latest_message") or "",
                "latest_message_at": row.get("latest_message_at"),
            }
            for row in rows[:max(0, item_limit)]
        ],
    }


def _group_worker_rows(
        worker_rows: List[Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    """按父会话分组子任务投影行(保持仓储返回顺序)"""
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in worker_rows:
        parent_id = row.get("parent_session_id")
        if parent_id:
            grouped.setdefault(parent_id, []).append(row)
    return grouped


def _to_item(
        row: Dict[str, Any],
        project_names: Dict[str, str],
        include_signals: bool = False,
        include_origin: bool = False,
) -> Dict[str, Any]:
    """会话投影行 → 账本条目(纯函数)

    include_signals 关闭时不放入原因字段, 保证响应与改动前逐项一致;
    空值同样不放, 展示层据"字段缺失"保持空态(不推断原因)。
    include_origin 关闭时不放入来源字段, 关闭态响应不出现新键。
    """
    project_id = row.get("project_id")
    item = {
        "session_id": row["session_id"],
        "title": row.get("title") or "未命名任务",
        "status": row.get("status") or SessionStatus.PENDING.value,
        "latest_message": row.get("latest_message") or "",
        "latest_message_at": row.get("latest_message_at"),
        "updated_at": row.get("updated_at"),
        "project_id": project_id,
        "project_name": project_names.get(project_id) if project_id else None,
        "bot_id": row.get("bot_id"),
        "automation_task_id": row.get("automation_task_id"),
        "unread_message_count": int(row.get("unread_message_count") or 0),
        "file_count": int(row.get("file_count") or 0),
    }
    if include_signals:
        if row.get("wait_reason"):
            item["wait_reason"] = row["wait_reason"]
        if row.get("failure_summary"):
            item["failure_summary"] = row["failure_summary"]
    if include_origin:
        item.update(build_origin_fields(row))
    return item


def _ledger_item(
        row: Dict[str, Any],
        project_names: Dict[str, str],
        grouped: Optional[Dict[str, List[Dict[str, Any]]]],
        include_signals: bool,
        include_origin: bool,
        worker_item_limit: int,
) -> Dict[str, Any]:
    """单条会话投影为账本条目并按需附带子任务视图"""
    item = _to_item(row, project_names, include_signals, include_origin)
    children = grouped.get(item["session_id"]) if grouped is not None else None
    if children:
        item["workers"] = build_worker_view(children, worker_item_limit)
    return item


def _collect_running_items(
        rows: List[Dict[str, Any]],
        project_names: Dict[str, str],
        grouped: Optional[Dict[str, List[Dict[str, Any]]]],
        include_signals: bool,
        include_origin: bool,
        worker_item_limit: int,
) -> List[Dict[str, Any]]:
    """筛选进行中条目并按状态权重与最近消息时间排序"""
    running = [
        _ledger_item(
            row, project_names, grouped,
            include_signals, include_origin, worker_item_limit,
        )
        for row in rows
        if (row.get("status") or "") in RUNNING_STATUSES
    ]
    running.sort(
        key=lambda item: (
            _RUNNING_ORDER.get(item["status"], 9),
            -(item["latest_message_at"].timestamp() if item["latest_message_at"] else 0),
        )
    )
    return running


def _collect_recent_items(
        rows: List[Dict[str, Any]],
        project_names: Dict[str, str],
        grouped: Optional[Dict[str, List[Dict[str, Any]]]],
        include_signals: bool,
        include_origin: bool,
        worker_item_limit: int,
        recent_limit: int,
) -> List[Dict[str, Any]]:
    """筛选非进行中条目并截取最近完成窗口"""
    return [
        _ledger_item(
            row, project_names, grouped,
            include_signals, include_origin, worker_item_limit,
        )
        for row in rows
        if (row.get("status") or "") not in RUNNING_STATUSES
    ][:max(0, recent_limit)]


def _build_artifact(raw: Dict[str, Any], item: Dict[str, Any]) -> Dict[str, Any]:
    """文件字典 → 产物条目"""
    return {
        "file_id": raw.get("id") or "",
        "filename": raw.get("filename") or "",
        "extension": raw.get("extension") or "",
        "mime_type": raw.get("mime_type") or "",
        "size": int(raw.get("size") or 0),
        "sync_status": raw.get("sync_status") or "SYNCED",
        "session_id": item["session_id"],
        "session_title": item["title"],
        "session_time": item["latest_message_at"],
    }


def _collect_artifacts(
        items: List[Dict[str, Any]],
        files: Dict[str, List[Dict[str, Any]]],
        artifact_limit: int,
) -> List[Dict[str, Any]]:
    """从进行中 + 最近完成会话聚合产物并截断上限"""
    # 产物只从"进行中 + 最近完成"的会话里聚合, 避免扫描全量历史
    artifact_items: List[Dict[str, Any]] = []
    limit = max(0, artifact_limit)
    for item in items:
        for raw in files.get(item["session_id"], []):
            if not isinstance(raw, dict):
                continue
            if raw.get("is_final") is False:
                continue
            if (raw.get("sync_status") or "SYNCED") in _ARTIFACT_EXCLUDED_SYNC:
                continue
            artifact_items.append(_build_artifact(raw, item))
            if len(artifact_items) >= limit:
                break
        if len(artifact_items) >= limit:
            break
    return artifact_items


def _build_counts(
        running: List[Dict[str, Any]],
        recent: List[Dict[str, Any]],
        artifact_items: List[Dict[str, Any]],
        rows: List[Dict[str, Any]],
) -> Dict[str, int]:
    """构建账本互斥计数与扫描规模统计"""
    return {
        # 互斥计数: running/waiting/pending 相加等于 active, 避免"1 个任务显示成 2 个"
        "active": len(running),
        "running": sum(1 for item in running if item["status"] == SessionStatus.RUNNING.value),
        "waiting": sum(1 for item in running if item["status"] == SessionStatus.WAITING.value),
        "pending": sum(1 for item in running if item["status"] == SessionStatus.PENDING.value),
        "recent": len(recent),
        "artifacts": len(artifact_items),
        # 实际参与投影的会话行数(含超出 recent_limit 的历史行), 用于观测扫描规模
        "sessions_scanned": len(rows),
    }


def build_ledger(
        rows: List[Dict[str, Any]],
        project_names: Optional[Dict[str, str]] = None,
        files_map: Optional[Dict[str, List[Dict[str, Any]]]] = None,
        recent_limit: int = 12,
        artifact_limit: int = 20,
        worker_rows: Optional[List[Dict[str, Any]]] = None,
        worker_item_limit: int = _WORKER_ITEM_LIMIT,
        include_signals: bool = False,
        include_origin: bool = False,
) -> Dict[str, Any]:
    """把会话投影行组装为账本视图(纯函数, 单测入口)

    Args:
        rows: 仓储 get_ledger_rows 结果(已按时间倒序)
        project_names: project_id → 项目名
        files_map: session_id → 文件字典列表
        recent_limit: 最近完成条数上限
        artifact_limit: 产物条数上限
        worker_rows: Worker 子会话投影行; None=不启用父子视图(条目不带 workers 字段),
            空列表=已启用但无子任务(条目同样不带该字段)

    Returns:
        {"running": [...], "recent": [...], "artifacts": [...], "counts": {...}}
    """
    names = project_names or {}
    files = files_map or {}
    grouped = _group_worker_rows(worker_rows) if worker_rows is not None else None
    running = _collect_running_items(
        rows, names, grouped,
        include_signals, include_origin, worker_item_limit,
    )
    recent = _collect_recent_items(
        rows, names, grouped,
        include_signals, include_origin, worker_item_limit, recent_limit,
    )
    artifact_items = _collect_artifacts(running + recent, files, artifact_limit)
    return {
        "running": running,
        "recent": recent,
        "artifacts": artifact_items,
        "counts": _build_counts(running, recent, artifact_items, rows),
    }


class TaskLedgerService:
    """任务账本服务(只读)"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    async def get_ledger(
            self,
            user_id: str,
            recent_limit: int = 12,
            artifact_limit: int = 20,
            include_workers: bool = False,
            include_signals: bool = False,
            include_origin: bool = False,
    ) -> Dict[str, Any]:
        """获取当前用户的任务账本

        查询顺序: 会话投影 → 项目名映射 → 产物明细(仅候选会话) → 子任务投影
        (仅 include_workers)。任何一步失败都向上抛出, 由接口层统一错误响应;
        不做静默降级, 避免用户看到"空账本"而误判没有任务。

        Args:
            user_id: 用户 ID
            recent_limit: 最近条目上限
            artifact_limit: 产物上限
            include_workers: 是否包含 Worker
            include_signals: 是否包含信号
            include_origin: 是否包含来源信息
        """
        scan_limit = max(
            _MAX_SCAN_SESSIONS // 2,
            min(_MAX_SCAN_SESSIONS, recent_limit + 20),
        )
        async with self._uow_factory() as uow:
            rows = await uow.session.get_ledger_rows(user_id=user_id, limit=scan_limit)
            projects = await uow.project.get_by_user(user_id)
            project_names = {project.id: project.name for project in projects}

            running_ids = [
                row["session_id"] for row in rows
                if (row.get("status") or "") in RUNNING_STATUSES
            ]
            recent_ids = [
                row["session_id"] for row in rows
                if (row.get("status") or "") not in RUNNING_STATUSES
            ][:max(0, recent_limit)]
            candidate_ids = running_ids + recent_ids
            files_map = await uow.session.get_files_for_sessions(candidate_ids)
            # 子任务只查候选会话(与产物同口径), 关闭时完全不发起该查询
            worker_rows = (
                await uow.session.get_worker_ledger_rows(user_id, candidate_ids)
                if include_workers and candidate_ids else None
            )

        return build_ledger(
            rows=rows,
            project_names=project_names,
            files_map=files_map,
            recent_limit=recent_limit,
            artifact_limit=artifact_limit,
            worker_rows=worker_rows,
            include_signals=include_signals,
            include_origin=include_origin,
        )