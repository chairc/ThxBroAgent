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

"""管理端资产影响面、总览、所有权转移与孤儿资产 DTO。"""
from typing import List, Optional

from pydantic import BaseModel, Field

from app.application.admin.dto.pagination import PaginationMeta


class AdminAssetBotImpact(BaseModel):
    """用户资产影响-自建Bot分布"""
    total: int = Field(0, description="拥有Bot总数")
    private: int = Field(0, description="私有可见Bot数")
    team: int = Field(0, description="团队可见Bot数")
    public: int = Field(0, description="公开可见Bot数")
    acl_shared: int = Field(0, description="通过ACL显式授权给该用户的Bot数(去重)")


class AdminAssetInboundImpact(BaseModel):
    """用户资产影响-A2A入站凭证"""
    total: int = Field(0, description="未吊销入站凭证总数")
    active_last_30d: int = Field(0, description="近30天使用过的入站凭证数")
    last_used_at_max: Optional[str] = Field(None, description="最近使用时间(ISO格式,无记录为null)")


class AdminAssetDispositionItem(BaseModel):
    """删除用户时某一类资产的处置方案(删除前影响面清单)"""
    asset_type: str = Field(..., description="资产类型(bot/mcp/a2a/skill/inbound)")
    label: str = Field(..., description="资产类型名称(按请求语言渲染)")
    total: int = Field(0, description="该类资产数量")
    action: str = Field(..., description="处置动作(archive_transfer/disable_transfer/archive/revoke)")
    action_label: str = Field(..., description="处置动作说明(按请求语言渲染)")
    detail: Optional[str] = Field(None, description="补充说明(可见性分布/活跃凭证数等)")


class AdminAssetImpactResponse(BaseModel):
    """用户资产影响预检响应(删除用户前的影响面盘查)"""
    user_id: str = Field(..., description="目标用户ID")
    exists: bool = Field(..., description="用户是否存在(不存在时接口返回404)")
    bots: AdminAssetBotImpact = Field(default_factory=AdminAssetBotImpact, description="自建Bot影响面")
    mcp_servers: int = Field(0, description="自建MCP服务数")
    a2a_servers: int = Field(0, description="自建A2A服务数")
    skills_personal: int = Field(0, description="个人技能数")
    inbound_clients: AdminAssetInboundImpact = Field(
        default_factory=AdminAssetInboundImpact, description="入站凭证影响面",
    )
    sessions_last_7d: int = Field(0, description="近7天创建的会话数")
    disposition: List[AdminAssetDispositionItem] = Field(
        default_factory=list, description="删号处置方案(按资产类型,确认前可见)",
    )


class AdminAssetTypeSummary(BaseModel):
    """资产总览-按资产类型汇总(全平台口径)"""
    bots_total: int = Field(0, description="Bot总数")
    bots_private: int = Field(0, description="私有Bot数")
    bots_team: int = Field(0, description="团队Bot数")
    bots_public: int = Field(0, description="公开Bot数")
    mcp_servers: int = Field(0, description="用户自建MCP数")
    a2a_servers: int = Field(0, description="用户自建A2A数")
    skills_personal: int = Field(0, description="在用个人技能数")
    inbound_clients: int = Field(0, description="未吊销入站凭证数")
    inbound_clients_active_30d: int = Field(0, description="近30天使用过的入站凭证数")
    total: int = Field(0, description="资产总数")


class AdminAssetOwnerItem(BaseModel):
    """资产总览-按属主(用户)聚类的一行

    只含计数与用户基础信息: 不返回URL、凭证或任何资产明细。
    """
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    role: str = Field(..., description="用户角色(super_admin/admin/user)")
    is_active: bool = Field(True, description="是否启用")
    bots_private: int = Field(0, description="私有Bot数")
    bots_team: int = Field(0, description="团队Bot数")
    bots_public: int = Field(0, description="公开Bot数")
    mcp_servers: int = Field(0, description="自建MCP数")
    a2a_servers: int = Field(0, description="自建A2A数")
    skills_personal: int = Field(0, description="在用个人技能数")
    inbound_clients: int = Field(0, description="未吊销入站凭证数")
    total: int = Field(0, description="该用户资产总数")


class AdminAssetOverviewResponse(BaseModel):
    """资产总览(超管): 类型维度汇总 + 属主维度明细"""
    summary: AdminAssetTypeSummary = Field(default_factory=AdminAssetTypeSummary)
    items: List[AdminAssetOwnerItem] = Field(default_factory=list)
    pagination: PaginationMeta


class AdminOwnershipTransferRequest(BaseModel):
    """所有权转移请求(仅超管)"""
    to_user_id: str = Field(..., min_length=1, description="接收人用户ID(必须存在且启用)")


class AdminOwnershipTransferResponse(BaseModel):
    """所有权转移结果"""
    kind: str = Field(..., description="资产类型(bot/mcp/a2a)")
    id: str = Field(..., description="资产标识(Bot ID / MCP服务名 / A2A服务ID)")
    name: str = Field(..., description="资产展示名")
    previous_owner_user_id: Optional[str] = Field(None, description="转移前属主")
    owner_user_id: str = Field(..., description="转移后属主")


class AdminOrphanAssetGroup(BaseModel):
    """一类孤儿资产: 总量 + 样例"""
    total: int = Field(0, description="属主已不存在的资产总数")
    sample: List[str] = Field(default_factory=list, description="样例(最多20条, 仅用于定位)")


class AdminOrphanAssetsResponse(BaseModel):
    """孤儿资产报告(只读, 不自动删数据)"""
    skills: AdminOrphanAssetGroup = Field(default_factory=AdminOrphanAssetGroup)
    bots: AdminOrphanAssetGroup = Field(default_factory=AdminOrphanAssetGroup)
    mcp_servers: AdminOrphanAssetGroup = Field(default_factory=AdminOrphanAssetGroup)
    a2a_servers: AdminOrphanAssetGroup = Field(default_factory=AdminOrphanAssetGroup)
    session_bot_bindings: AdminOrphanAssetGroup = Field(default_factory=AdminOrphanAssetGroup)


class AdminArchiveOrphanSkillsResponse(BaseModel):
    """孤儿技能归档结果"""
    archived: int = Field(0, description="本次归档的技能数")
