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

"""会话 HTTP DTO。

定义会话创建、批量删除、标题/知识库更新、分叉等请求与响应结构。
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.domain.files.models.file import File
from app.domain.sessions.models.session import SessionStatus
from app.interfaces.schemas.sessions.event import AgentSSEEvent


class CreateSessionResponse(BaseModel):
    """创建会话响应结构"""
    session_id: str  # 会话id


class BatchDeleteSessionsRequest(BaseModel):
    """批量删除会话请求结构(按自动化任务id删除关联会话)"""
    automation_task_id: str  # 自动化任务id


class BatchDeleteSessionsResponse(BaseModel):
    """批量删除会话响应结构"""
    deleted_count: int  # 已删除会话数量


class UpdateSessionTitleRequest(BaseModel):
    """修改会话标题请求结构"""
    title: str  # 新标题(前端已做长度与非空校验)


class UpdateSessionKnowledgeRequest(BaseModel):
    """修改会话挂载知识库请求结构(空列表=全部启用库)"""
    kb_ids: List[str] = Field(default_factory=list)


class ForkSessionRequest(BaseModel):
    """会话分叉请求结构(S2轨迹回放与分叉)"""
    # 分叉锚点事件id(该事件之前的前缀被复制,锚点及其后丢弃);
    # 支持语义锚点"@last_user_message"(重跑最后一轮,服务端解析为具体事件id)
    before_event_id: str
    title: Optional[str] = None  # 新会话标题(缺省"分叉自 {源标题摘要}")
    resume_message: Optional[str] = None  # 分叉后立即驱动执行的消息(缺省PENDING等用户输入)


class ForkSessionResponse(BaseModel):
    """会话分叉响应结构"""
    session_id: str  # 新分叉会话id


from app.application.sessions.models import ListSessionItem  # noqa: F401

class ListSessionResponse(BaseModel):
    """获取会话列表基础信息响应结构"""
    sessions: List[ListSessionItem]


class WorkerSessionItem(BaseModel):
    """Worker派生会话条目(S1,会话详情Worker进度面板聚合展示)"""
    session_id: str = ""
    title: str = ""
    status: SessionStatus = SessionStatus.PENDING
    latest_message: str = ""  # 最新消息摘要(执行进度/最终结论)
    latest_message_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class ListWorkerSessionsResponse(BaseModel):
    """Worker派生会话列表响应结构"""
    workers: List[WorkerSessionItem]


class ChatRequest(BaseModel):
    """聊天请求结构"""
    message: Optional[str] = None  # 人类消息
    attachments: Optional[List[str]] = Field(default_factory=list)  # 附件列表(传递的是文件id列表)
    event_id: Optional[str] = None  # 最新事件id
    timestamp: Optional[int] = None  # 当前时间戳
    # 会话级本地节点作用域(W2, 均可选, 缺省=节点面板默认行为):
    # 审批模式(auto/confirm/readonly)仅影响本轮命令审批判定;
    # 工作空间为节点授权目录子集(节点侧取交集只收紧)
    local_approval_mode: Optional[str] = None
    local_workspace_dirs: Optional[List[str]] = None
    # 本轮显式选择的技能(对话输入框 / 选择): 服务端二次校验权限/状态后
    # 仅加载到本轮上下文, 不自动安装、不执行技能脚本
    skill_ids: Optional[List[str]] = Field(default_factory=list)
    # 消息级模型选择: 官方模型或本人模型 ID(None=部署主模型);
    # 模型目录开关关闭时服务端忽略该字段, 行为与改造前一致
    model_id: Optional[str] = None


class GetSessionResponse(BaseModel):
    """获取会话详情响应结构"""
    session_id: str
    title: Optional[str] = None
    status: SessionStatus
    events: List[AgentSSEEvent] = Field(default_factory=list)
    # 会话挂载的知识库id白名单(空=全部启用库), 供前端回填挂载选择器
    kb_ids: List[str] = Field(default_factory=list)
    # 沙箱ID: 非空表示沙箱仍存在(TTL内),前端据此显示VNC远程桌面入口。
    # 会话结束后沙箱不会立即销毁(延迟TTL销毁),用户可通过VNC查看操作结果。
    sandbox_id: Optional[str] = None
    # 会话级本地节点作用域(W2, 最近一轮消息生效值, Redis持久化权威源;
    # None=未设置=节点面板默认): 前端据此回填会话UI——localStorage丢失
    # (换设备/清缓存/重装)后不回退为"全部授权目录"导致执行范围静默扩大
    local_approval_mode: Optional[str] = None
    local_workspace_dirs: Optional[List[str]] = None
    # U2 Bot 绑定: 会话固定的 Bot 与版本(用于前端展示与排查版本漂移)
    bot_id: Optional[str] = None
    bot_version_id: Optional[str] = None
    bot_mode: Optional[str] = None
    origin: str = "user"
    # 会话状态行(首个思考块标题"状态+执行时长")的时间源:
    # 执行时长=created_at→(运行中取前端当前时间/其他取updated_at)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class GetSessionFilesResponse(BaseModel):
    """获取会话文件列表响应结构"""
    files: List[File] = Field(default_factory=list)


class FileReadRequest(BaseModel):
    """需要读取的沙箱文件请求结构"""
    filepath: str


class ShellReadRequest(BaseModel):
    """需要读取的沙箱shell请求结构体"""
    session_id: str  # Shell会话id
