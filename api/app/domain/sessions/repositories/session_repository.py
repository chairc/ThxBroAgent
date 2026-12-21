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

"""会话仓储端口。

抽象会话与事件的持久化、列表查询与状态更新。
"""
from datetime import datetime
from typing import Protocol, Any, Dict, List, Optional, Tuple

from app.domain.sessions.models.event import BaseEvent
from app.domain.files.models.file import File
from app.domain.memory.models.memory import Memory
from app.domain.sessions.models.session import Session, SessionStatus


class SessionRepository(Protocol):
    """会话仓库协议定义"""

    async def save(self, session: Session) -> None:
        """保存会话

        Args:
            session: 参数
        """
        ...

    async def flush(self) -> None:
        """将当前事务内待写入的会话行刷入数据库(U2 成员行外键依赖)"""
        ...

    async def get_all(self) -> List[Session]:
        """查询全部会话
        """
        ...

    async def get_all_by_user(self, user_id: str) -> List[Session]:
        """查询用户的全部会话

        Args:
            user_id: 用户 ID
        """
        ...

    async def get_ledger_rows(self, user_id: str, limit: int = 60) -> List[Dict[str, Any]]:
        """查询任务账本的轻量投影

        Args:
            user_id: 用户 ID
            limit: 仅限制历史记录，活跃会话独立返回
        """
        ...

    async def get_files_for_sessions(self, session_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
        """批量读取会话文件记录

        Args:
            session_ids: 会话 ID 列表
        """
        ...

    async def get_worker_ledger_rows(
            self, user_id: str, parent_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """查询 Worker 任务账本投影

        Args:
            user_id: 用户 ID
            parent_ids: 父会话 ID 列表
        """
        ...

    async def count_active_by_user(self, user_id: str) -> int:
        """统计用户的活跃会话数

        Args:
            user_id: 用户 ID
        """
        ...

    async def count_created_since_for_user(self, user_id: str, since: datetime) -> int:
        """统计用户在指定时间之后创建的会话数

        Args:
            user_id: 用户 ID
            since: 统计起始时间
        """
        ...

    async def count_orphan_bot_bindings(self) -> int:
        """统计绑定了已不存在 Bot 的会话数(孤儿资产报告)"""
        ...

    async def list_orphan_bot_binding_sample(
        self, limit: int = 20,
    ) -> List[Tuple[str, str]]:
        """抽样查询无归属 Bot 绑定的会话

        Args:
            limit: 返回数量上限
        """
        ...

    async def get_by_id(self, session_id: str) -> Optional[Session]:
        """按 ID 查询会话

        Args:
            session_id: 会话 ID
        """
        ...

    async def get_workers_by_parent(self, parent_session_id: str) -> List[Session]:
        """查询父会话派生的 Worker 会话

        Args:
            parent_session_id: 父会话 ID
        """
        ...

    async def get_branch_session_ids(
            self, session_id: str, user_id: Optional[str] = None,
    ) -> List[str]:
        """查询会话所属分支家族的全部会话 ID（含自身）

        分支家族按派生关系（分叉 ``forked_from_session_id`` 与 Worker 派生
        ``parent_session_id``）的无向连通分量计算，同一家族内任意会话的
        跨会话召回必须整体隔离。

        Args:
            session_id: 会话 ID
            user_id: 会话属主 ID（可选，用于收敛遍历范围）

        Returns:
            分支家族内全部会话 ID（含自身，去重排序）；session_id 为空时返回空列表
        """
        ...

    async def exists_by_sandbox_id(self, sandbox_id: str) -> bool:
        """判断沙箱是否已绑定会话

        Args:
            sandbox_id: 沙箱 ID
        """
        ...

    async def list_sandbox_bindings(self, limit: int = 500) -> List[Tuple[str, str]]:
        """列出沙箱与会话的绑定关系

        Args:
            limit: 返回数量上限
        """
        ...

    async def get_recent_dialog_messages(
        self, session_id: str, limit: int = 200,
    ) -> List[Dict[str, Any]]:
        """读取最近的对话消息

        Args:
            session_id: 会话 ID
            limit: 返回数量上限
        """
        ...

    async def get_events_after(
        self, session_id: str, last_event_id: str, limit: int, fallback_limit: int,
    ) -> Optional[Tuple[List[BaseEvent], bool]]:
        """查询 last_event_id 之后的事件,用于SSE断连补发(流式读取优化)

        只查询events JSONB列并按需切片反序列化,避免加载完整Session
        (含可能巨大的memories/files)造成内存与反序列化开销。

        Returns:
            None: 会话不存在
            (events, found): found=True表示last_event_id命中,
                events为其后limit条; found=False表示未命中,
                events为最近fallback_limit条(可能为空列表)
        """
        ...

    async def delete_by_id(self, session_id: str) -> None:
        """按 ID 删除会话

        Args:
            session_id: 会话 ID
        """
        ...

    async def search_events(
            self,
            user_id: str,
            query_tsquery: str,
            top_k: int = 5,
            exclude_session_id: Optional[str] = None,
            exclude_session_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """检索会话事件

        Args:
            user_id: 用户 ID
            query_tsquery: 参数
            top_k: 参数
            exclude_session_id: 需排除的单个会话 ID
            exclude_session_ids: 需批量排除的会话 ID 列表（分支家族隔离）
        """
        ...

    async def delete_empty_sessions(self, user_id: str, older_than_seconds: int = 120) -> int:
        """删除空会话

        Args:
            user_id: 用户 ID
            older_than_seconds: 早于该秒数的记录才处理
        """
        ...

    async def get_by_automation_task_id(self, automation_task_id: str) -> List[Session]:
        """按自动化任务 ID 查询会话

        Args:
            automation_task_id: 自动化任务 ID
        """
        ...

    async def delete_by_automation_task_id(self, automation_task_id: str) -> int:
        """按自动化任务 ID 删除会话

        Args:
            automation_task_id: 自动化任务 ID
        """
        ...

    async def update_title(self, session_id: str, title: str) -> None:
        """更新会话标题

        Args:
            session_id: 会话 ID
            title: 新标题
        """
        ...

    async def update_kb_ids(self, session_id: str, kb_ids: List[str]) -> None:
        """更新会话关联的知识库

        Args:
            session_id: 会话 ID
            kb_ids: 知识库 ID 列表
        """
        ...

    async def update_project_id(self, session_id: str, project_id: Optional[str]) -> None:
        """更新会话所属项目

        Args:
            session_id: 会话 ID
            project_id: 项目 ID
        """
        ...

    async def remove_project_from_sessions(self, project_id: str) -> int:
        """解除项目与会话的关联

        Args:
            project_id: 项目 ID
        """
        ...

    async def update_latest_message(self, session_id: str, message: str, timestamp: datetime) -> None:
        """更新会话的最新消息与时间

        Args:
            session_id: 会话 ID
            message: 最新消息文本
            timestamp: 消息时间
        """
        ...

    async def update_unread_message_count(self, session_id: str, count: int) -> None:
        """设置会话未读消息数

        Args:
            session_id: 会话 ID
            count: 未读消息数
        """
        ...

    async def increment_unread_message_count(self, session_id: str) -> None:
        """递增会话未读消息数

        Args:
            session_id: 会话 ID
        """
        ...

    async def decrement_unread_message_count(self, session_id: str) -> None:
        """递减会话未读消息数

        Args:
            session_id: 会话 ID
        """
        ...

    async def update_status(self, session_id: str, status: SessionStatus) -> None:
        """更新会话状态

        Args:
            session_id: 会话 ID
            status: 目标状态
        """
        ...

    async def get_stale_sessions(
        self, statuses: List[SessionStatus], older_than_seconds: int
    ) -> List[Session]:
        """查询超时未更新的会话

        Args:
            statuses: 目标状态列表
            older_than_seconds: 早于该秒数的记录才处理
        """
        ...

    async def add_event(self, session_id: str, event: BaseEvent) -> None:
        """追加一条会话事件

        Args:
            session_id: 会话 ID
            event: 事件对象
        """
        ...

    async def fork_session(self, session: Session) -> None:
        """创建分叉会话

        Args:
            session: 会话领域对象
        """
        ...

    async def add_file(self, session_id: str, file: File) -> None:
        """登记会话文件

        Args:
            session_id: 会话 ID
            file: 文件对象
        """
        ...

    async def remove_file(self, session_id: str, file_id: str) -> None:
        """移除会话文件

        Args:
            session_id: 会话 ID
            file_id: 文件 ID
        """
        ...

    async def remove_files_by_path(self, session_id: str, filepath: str) -> int:
        """按路径移除会话文件

        Args:
            session_id: 会话 ID
            filepath: 文件路径
        """
        ...

    async def upsert_file(self, session_id: str, file: File) -> None:
        """新增或更新会话文件

        Args:
            session_id: 会话 ID
            file: 文件对象
        """
        ...

    async def get_file_by_path(self, session_id: str, filepath: str) -> Optional[File]:
        """按路径查询会话文件

        Args:
            session_id: 会话 ID
            filepath: 文件路径
        """
        ...

    async def get_file_by_key(self, session_id: str, key: str) -> Optional[File]:
        """按键查询会话文件

        Args:
            session_id: 会话 ID
            key: 文件键
        """
        ...

    async def list_sessions_with_unfinished_files(self) -> List[Dict[str, Any]]:
        """查询存在未完结同步文件(SYNCING/PENDING)的会话(文件同步对账专用)

        仅返回会话id/沙箱id/未完结文件,避免加载events等大字段。
        旧数据无sync_status字段视为已同步,不会被扫描。

        Returns:
            [{"session_id": str, "sandbox_id": str, "files": [dict, ...]}]
        """
        ...

    async def save_memory(self, session_id: str, agent_name: str, memory: Memory) -> None:
        """保存会话记忆

        Args:
            session_id: 会话 ID
            agent_name: Agent 名称
            memory: 记忆内容
        """
        ...

    async def get_memory(self, session_id: str, agent_name: str) -> Memory:
        """读取会话记忆

        Args:
            session_id: 会话 ID
            agent_name: Agent 名称
        """
        ...
