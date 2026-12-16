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

"""Bot 注册表接口模型（U1 只读目录）"""
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class BotItem(BaseModel):
    """Bot 目录项（不包含凭证与完整运行配置）"""

    id: str = Field(..., description="Bot ID")
    slug: str = Field(..., description="稳定标识（入站路径/@提及）")
    name: str = Field(..., description="展示名")
    description: str = Field("", description="简介")
    avatar_url: Optional[str] = Field(None, description="头像")
    owner_user_id: Optional[str] = Field(None, description="归属用户")
    owner_username: Optional[str] = Field(None, description="归属用户名")
    owner_display_name: Optional[str] = Field(None, description="归属用户显示名")
    transport: str = Field(..., description="承载方式(local/remote_a2a)")
    a2a_server_id: Optional[str] = Field(None, description="远端传输绑定")
    visibility: str = Field(..., description="可见性(private/team/public)")
    status: str = Field(..., description="状态(draft/active/disabled/archived)")
    active_version_id: Optional[str] = Field(None, description="当前发布版本")
    capabilities: Dict[str, Any] = Field(default_factory=dict, description="能力声明")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="扩展元数据")
    version_no: Optional[int] = Field(None, description="当前版本号")
    version_status: Optional[str] = Field(None, description="当前版本状态")
    created_at: Optional[datetime] = Field(None, description="创建时间")
    updated_at: Optional[datetime] = Field(None, description="更新时间")
    can_manage: bool = Field(False, description="当前用户是否可管理配置（owner/ACL manage）")
    can_admin_operate: bool = Field(
        False, description="当前用户是否可执行管理员治理动作（停用/归档）",
    )


class BotListResponse(BaseModel):
    """Bot 目录列表响应"""

    bots: List[BotItem] = Field(default_factory=list, description="可见 Bot")
    total: int = Field(0, description="可见 Bot 数量")


class BotSessionResponse(BaseModel):
    """Bot 1v1 会话创建响应（U2）"""

    session_id: str = Field(..., description="会话 ID")
    bot_id: str = Field(..., description="Bot ID")
    bot_version_id: str = Field(..., description="会话固定的 Bot 版本")
    bot_mode: str = Field("single", description="会话模式")


class ShadowDiffItemResponse(BaseModel):
    """影子差异项"""

    a2a_server_id: Optional[str] = Field(None, description="A2A 连接 ID")
    bot_id: Optional[str] = Field(None, description="Bot ID")
    field: str = Field(..., description="差异字段")
    expected: Any = Field(None, description="期望值")
    actual: Any = Field(None, description="实际值")


class ShadowDiffResponse(BaseModel):
    """影子等价性报告"""

    total_a2a_servers: int = Field(0, description="A2A 连接总数")
    total_legacy_bots: int = Field(0, description="已绑定 Bot 数")
    equivalent: bool = Field(True, description="是否完全等价")
    diff_count: int = Field(0, description="差异总数")
    items: List[ShadowDiffItemResponse] = Field(default_factory=list)
    missing_bot_a2a_server_ids: List[str] = Field(
        default_factory=list, description="缺少 Bot 的 A2A 连接",
    )
    orphan_bot_ids: List[str] = Field(
        default_factory=list, description="指向已删除连接的 Bot",
    )


# ==================== U3 管理面 ====================


class BotCreateRequest(BaseModel):
    """创建 Bot（同时生成 v1 草稿版本）"""

    slug: str = Field(..., min_length=1, max_length=64, description="稳定标识")
    name: str = Field(..., min_length=1, max_length=128, description="展示名")
    description: str = Field("", max_length=2000, description="简介")
    avatar_url: Optional[str] = Field(None, description="头像")
    visibility: str = Field("private", description="private/team/public")
    capabilities: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    config: Dict[str, Any] = Field(
        default_factory=dict, description="v1 运行配置（模型/人设/工具/技能/记忆/预算）",
    )


class BotUpdateRequest(BaseModel):
    """编辑 Bot 身份字段（slug/transport/owner 不可变）"""

    name: Optional[str] = Field(None, max_length=128)
    description: Optional[str] = Field(None, max_length=2000)
    avatar_url: Optional[str] = Field(None)
    visibility: Optional[str] = Field(None, description="private/team/public")
    capabilities: Optional[Dict[str, Any]] = Field(None)
    metadata: Optional[Dict[str, Any]] = Field(None)


class BotStatusRequest(BaseModel):
    """启停/归档"""

    status: str = Field(..., description="draft/active/disabled/archived")


class BotVersionItem(BaseModel):
    """版本快照（管理面展示；已发布版本不可变）"""

    id: str
    bot_id: str
    version_no: int
    status: str
    config: Dict[str, Any] = Field(default_factory=dict)
    card_json: Dict[str, Any] = Field(default_factory=dict)
    rollout_percent: int = 0
    created_by: str = ""
    published_by: Optional[str] = None
    published_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class BotVersionListResponse(BaseModel):
    """版本列表响应"""

    versions: List[BotVersionItem] = Field(default_factory=list)
    total: int = 0


class BotVersionCreateRequest(BaseModel):
    """创建草稿版本"""

    config: Dict[str, Any] = Field(
        default_factory=dict, description="运行配置（非法配置将被拒绝）",
    )
    card_json: Dict[str, Any] = Field(default_factory=dict)


class BotVersionUpdateRequest(BaseModel):
    """修改草稿版本配置；已发布版本会被拒绝"""

    config: Dict[str, Any] = Field(..., description="完整运行配置")
    card_json: Optional[Dict[str, Any]] = Field(None)


class BotActiveVersionRequest(BaseModel):
    """切换 active 版本"""

    version_id: str = Field(..., description="已发布版本 ID")


class BotRuntimeDefaultsResponse(BaseModel):
    """Bot 版本配置的全局默认值（U8：版本编辑页“继承自全局”回显数据源）

    - budget: 来自部署级 Settings（`bot_budget_*`），Bot 未覆盖的键继承此处；
    - approval: 来自 AgentConfig（`tool_approval_*`），Bot 审批灰度比例未显式
      配置时继承此处比例。
    """

    budget: Dict[str, Any] = Field(
        default_factory=dict, description="预算全局默认（per_turn/session/单价/模式/灰度）",
    )
    approval: Dict[str, Any] = Field(
        default_factory=dict, description="审批全局默认（模式/灰度比例/工具白名单）",
    )


class BotAclGrantItem(BaseModel):
    """ACL 授权项"""

    subject_type: str = Field(..., description="user/role")
    subject_id: str = Field(..., description="用户 ID 或角色名")
    permission: str = Field(..., description="view/use/manage")


class BotAclListResponse(BaseModel):
    """ACL 授权列表"""

    grants: List[BotAclGrantItem] = Field(default_factory=list)
    total: int = 0


class BotAclGrantRequest(BaseModel):
    """新增授权（幂等）"""

    subject_type: str = Field(..., description="user/role")
    subject_id: str = Field(..., min_length=1, max_length=255)
    permission: str = Field(..., description="view/use/manage")


# ==================== U4 群聊 ====================


class BotGroupCreateRequest(BaseModel):
    """创建群聊会话（≥2 个本地 Bot，首个/显式指定为协调者）"""

    member_bot_ids: List[str] = Field(
        ..., min_length=2, max_length=16, description="成员 Bot ID 列表",
    )
    coordinator_bot_id: Optional[str] = Field(
        None, description="协调者 Bot ID（缺省取成员列表首个）",
    )
    title: Optional[str] = Field(None, max_length=128, description="群聊标题")


class BotGroupMemberItem(BaseModel):
    """群成员视图（不含运行配置）"""

    bot_id: str
    slug: str
    name: str
    avatar_url: Optional[str] = None
    bot_version_id: Optional[str] = None
    role: str = Field(..., description="coordinator/member")
    member_status: str = Field("active", description="成员状态")
    bot_status: str = Field(..., description="Bot 状态（missing=已被删除）")


class BotGroupSessionResponse(BaseModel):
    """群聊会话与成员快照"""

    session_id: str
    title: str = ""
    bot_mode: str = "group"
    coordinator_bot_id: str
    members: List[BotGroupMemberItem] = Field(default_factory=list)


class BotGroupMemberAddRequest(BaseModel):
    """新增群成员"""

    bot_id: str = Field(..., min_length=1, max_length=36)


# ==================== U5 入站凭证 ====================


class BotInboundClientCreateRequest(BaseModel):
    """下发入站凭证（三选一：bearer/api_key/hmac）"""

    name: str = Field("", max_length=128, description="凭证名称（便于区分调用方）")
    scheme: Literal["bearer", "api_key", "hmac"] = Field(
        "bearer", description="鉴权方式",
    )


class BotInboundClientItem(BaseModel):
    """入站凭证视图（永不返回明文/哈希）"""

    id: str
    bot_id: str
    name: str = ""
    scheme: str
    key_id: str
    status: str
    created_by: str = ""
    created_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


class BotInboundClientListResponse(BaseModel):
    """凭证列表"""

    clients: List[BotInboundClientItem] = Field(default_factory=list)
    total: int = 0


class BotInboundClientIssuedResponse(BotInboundClientItem):
    """下发结果：`secret` 只在本次响应出现一次"""

    secret: str = Field(..., description="完整凭证（key_id.secret），仅下发时返回")


