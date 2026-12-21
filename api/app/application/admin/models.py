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

"""管理端请求/响应 DTO

集中定义用户管理、资产处置、MCP/A2A 配置、工具包与权限授予等管理接口的数据结构，由 interfaces/schemas 重导出给路由使用。
"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.application.sessions.models import ListSessionItem


# ==================== 用户管理 ====================

class AdminUserItem(BaseModel):
    """管理端用户列表项"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    phone: str = Field(default="", description="手机号")
    role: str = Field(..., description="用户角色(super_admin/admin/user)")
    role_name: Optional[str] = Field(None, description="角色显示名(来自角色表,可改名)")
    is_active: bool = Field(..., description="是否启用")
    display_name: Optional[str] = Field(None, description="显示名称")
    avatar: Optional[str] = Field(None, description="头像URL")
    email: Optional[str] = Field(None, description="邮箱")
    created_at: Optional[str] = Field(None, description="创建时间")
    mcp_count: int = Field(default=0, description="已授权平台MCP数量")
    a2a_count: int = Field(default=0, description="已授权平台A2A数量")
    org_count: int = Field(default=0, description="所属组织数量(组织/RBAC 开启后返回)")
    plan_key: Optional[str] = Field(None, description="生效订阅计划(订阅计划开启后返回)")
    plan_name: Optional[str] = Field(None, description="生效订阅计划名称(无订阅为null)")


class PaginationMeta(BaseModel):
    """分页元数据"""
    page: int = Field(..., description="当前页码(从1开始)")
    page_size: int = Field(..., description="每页数量")
    total: int = Field(..., description="总记录数")
    total_pages: int = Field(..., description="总页数")


class AdminUserListResponse(BaseModel):
    """用户列表响应(含分页元数据)"""
    users: List[AdminUserItem]
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(不分页时为null)")


class UpdateUserRoleRequest(BaseModel):
    """更新用户角色请求"""
    role: str = Field(..., description="新角色(admin/user)")


class UpdateUserStatusRequest(BaseModel):
    """更新用户状态请求"""
    is_active: bool = Field(..., description="是否启用")


class SetUserPasswordRequest(BaseModel):
    """设置/重置用户登录密码请求(手机号+密码登录)"""
    password: str = Field(..., min_length=8, max_length=64, description="新密码(8-64位)")


class UpdateUserProfileRequest(BaseModel):
    """更新用户基本信息请求(支持部分更新,仅传需要修改的字段)

    可编辑字段:
    - display_name: 显示名称
    - phone: 手机号
    - email: 邮箱
    - avatar: 头像URL

    注意: username/role/is_active 不在此接口范围,
    username 涉及SSO主键不可变更, role/status 已有独立端点。
    """
    display_name: Optional[str] = Field(None, max_length=64, description="显示名称")
    phone: Optional[str] = Field(None, max_length=20, description="手机号")
    email: Optional[str] = Field(None, max_length=128, description="邮箱")
    avatar: Optional[str] = Field(None, max_length=512, description="头像URL")


class AdminUserSessionsResponse(BaseModel):
    """用户会话列表响应(超管用户管理页查看)

    条目复用会话列表ListSessionItem(单一事实源,与用户自身列表字段口径一致)。
    """
    user_id: str = Field(..., description="目标用户ID")
    sessions: List[ListSessionItem] = Field(default_factory=list, description="该用户的会话列表(最新在前)")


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
    label: str = Field(..., description="资产类型中文名")
    total: int = Field(0, description="该类资产数量")
    action: str = Field(..., description="处置动作(archive_transfer/disable_transfer/archive/revoke)")
    action_label: str = Field(..., description="处置动作中文说明")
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


# ==================== MCP配置管理 ===

class AdminMCPServerItem(BaseModel):
    """管理端MCP服务列表项

    鉴权字段不在管理面暴露(B模式标准): 生效策略由分类派生——
    platform→user_api_key(管理员在用户分配时配置个人密钥),system→none;
    个人密钥见用户MCP权限接口(api_keys,write-only)。
    """
    server_name: str = Field(..., description="MCP服务名")
    transport: str = Field(..., description="传输协议")
    enabled: bool = Field(..., description="是否启用")
    description: Optional[str] = Field(None, description="服务描述")
    url: Optional[str] = Field(None, description="服务URL")
    category: str = Field(..., description="分类(system/platform/user)")
    owner_user_id: Optional[str] = Field(None, description="所有者ID(None=全局配置,非空=用户自建)")
    platform_name: Optional[str] = Field(None, description="平台名称")
    tools: List[str] = Field(default_factory=list, description="工具列表")
    cacheable_tools: List[str] = Field(default_factory=list, description="可缓存工具白名单(bare tool name)")
    idempotent_tools: List[str] = Field(default_factory=list, description="幂等去重工具白名单(bare tool name)")
    invoke_timeout: Optional[int] = Field(None, description="单次工具调用超时(秒,None=平台默认)")
    max_concurrency: Optional[int] = Field(None, description="单服务并发上限(None=平台默认)")
    authorized_user_count: int = Field(default=0, description="已授权用户数(仅平台MCP)")


class AdminMCPServerListResponse(BaseModel):
    """MCP服务列表响应"""
    mcp_servers: List[AdminMCPServerItem]
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(仅传分页参数时返回)")


class AdminMCPServerHealthItem(BaseModel):
    """MCP服务健康快照(本副本口径)

    排障口径: state为推导状态(熔断>连接不可用>连续失败降级>ok>unknown);
    avg/p95/max为最近窗口调用耗时(排障看尾部),calls_total为进程启动以来累计;
    last_failure_* 指明最近一次失败的类别与摘要(超时/凭证失效/熔断/连接)。
    """
    server_name: str = Field(..., description="MCP服务名")
    state: str = Field(..., description="推导状态(ok/degraded/unreachable/circuit_open/unknown)")
    registered: bool = Field(..., description="本副本是否已加载该服务配置")
    connection_healthy: Optional[bool] = Field(None, description="连接健康(建连成功/断开)")
    connection_changed_at: Optional[float] = Field(None, description="连接状态变化时间戳")
    circuit_state: Optional[str] = Field(None, description="熔断器状态(closed/open/half_open)")
    calls_total: int = Field(0, description="本副本累计调用次数")
    calls_failed: int = Field(0, description="本副本累计失败次数")
    success_rate: Optional[float] = Field(None, description="成功率(0-1,无调用为None)")
    consecutive_failures: int = Field(0, description="连续失败次数")
    status_counts: Dict[str, int] = Field(default_factory=dict, description="按结果状态计数")
    avg_latency_ms: Optional[float] = Field(None, description="窗口平均耗时(毫秒)")
    p95_latency_ms: Optional[float] = Field(None, description="窗口p95耗时(毫秒)")
    max_latency_ms: Optional[float] = Field(None, description="窗口最大耗时(毫秒)")
    sample_count: int = Field(0, description="延迟窗口样本数")
    last_ok_at: Optional[float] = Field(None, description="最近成功时间戳")
    last_failure_at: Optional[float] = Field(None, description="最近失败时间戳")
    last_failure_status: Optional[str] = Field(None, description="最近失败状态")
    last_failure_message: Optional[str] = Field(None, description="最近失败摘要")
    tool_count: Optional[int] = Field(None, description="最近就绪时的工具数")
    max_concurrency: Optional[int] = Field(None, description="单服务并发上限")


class AdminMCPServerHealthResponse(BaseModel):
    """MCP per-server健康与延迟响应"""
    servers: List[AdminMCPServerHealthItem]
    replica: str = Field(..., description="采集副本标识(hostname:pid)")
    scope: str = Field("single-replica", description="统计口径: 单副本进程内;跨副本聚合看Prometheus")


class CreateMCPServerRequest(BaseModel):
    """新增MCP服务请求

    鉴权字段不暴露(B模式标准): 后端按分类派生——platform→user_api_key,
    system→none;个人密钥由管理员在用户MCP分配时统一配置。
    """
    server_name: str = Field(..., description="MCP服务名(唯一标识)")
    transport: str = Field(default="streamable_http", description="传输协议")
    enabled: bool = Field(default=True, description="是否启用")
    description: Optional[str] = Field(None, description="服务描述")
    url: Optional[str] = Field(None, description="服务URL")
    headers: Optional[dict] = Field(None, description="请求头")
    command: Optional[str] = Field(None, description="stdio命令")
    args: Optional[List[str]] = Field(None, description="命令参数")
    env: Optional[dict] = Field(None, description="环境变量")
    category: str = Field(default="system", description="分类(system/platform)")
    platform_name: Optional[str] = Field(None, description="平台名称(category=platform时必填)")
    cacheable_tools: List[str] = Field(default_factory=list, description="可缓存工具白名单(bare tool name)")
    idempotent_tools: List[str] = Field(default_factory=list, description="幂等去重工具白名单(bare tool name)")
    invoke_timeout: Optional[int] = Field(None, ge=1, le=3600, description="单次工具调用超时(秒,None=平台默认)")
    max_concurrency: Optional[int] = Field(None, ge=1, le=64, description="单服务并发上限(None=平台默认)")


class UpdateMCPServerRequest(BaseModel):
    """更新MCP服务请求(全量覆盖,鉴权字段按分类派生不暴露)"""
    transport: Optional[str] = Field(None, description="传输协议")
    enabled: Optional[bool] = Field(None, description="是否启用")
    description: Optional[str] = Field(None, description="服务描述")
    url: Optional[str] = Field(None, description="服务URL")
    headers: Optional[dict] = Field(None, description="请求头")
    command: Optional[str] = Field(None, description="stdio命令")
    args: Optional[List[str]] = Field(None, description="命令参数")
    env: Optional[dict] = Field(None, description="环境变量")
    category: Optional[str] = Field(None, description="分类(system/platform)")
    platform_name: Optional[str] = Field(None, description="平台名称")
    cacheable_tools: Optional[List[str]] = Field(None, description="可缓存工具白名单(bare tool name)")
    idempotent_tools: Optional[List[str]] = Field(None, description="幂等去重工具白名单(bare tool name)")
    invoke_timeout: Optional[int] = Field(None, ge=1, le=3600, description="单次工具调用超时(秒,None=保持平台默认)")
    max_concurrency: Optional[int] = Field(None, ge=1, le=64, description="单服务并发上限(None=保持平台默认)")


class UpdateEnabledRequest(BaseModel):
    """更新启用状态请求"""
    enabled: bool = Field(..., description="是否启用")


# ==================== A2A配置管理 ====================

class AdminA2AServerItem(BaseModel):
    """管理端A2A服务列表项"""
    id: str = Field(..., description="A2A服务ID")
    base_url: str = Field(..., description="服务URL")
    enabled: bool = Field(..., description="是否启用")
    category: str = Field(..., description="分类(system/platform/user)")
    owner_user_id: Optional[str] = Field(None, description="所有者ID(None=全局配置,非空=用户自建)")
    platform_name: Optional[str] = Field(None, description="平台名称")
    name: Optional[str] = Field(None, description="Agent卡片名称")
    description: Optional[str] = Field(None, description="Agent卡片描述")
    authorized_user_count: int = Field(default=0, description="已授权用户数(仅平台A2A)")
    auth_scheme: str = Field(default="none", description="出站鉴权策略")
    auth_configured: bool = Field(default=False, description="鉴权凭证是否已配置(不回显明文)")
    auth_token_header: Optional[str] = Field(None, description="api_key策略的令牌头名")


class AdminA2AServerListResponse(BaseModel):
    """A2A服务列表响应"""
    a2a_servers: List[AdminA2AServerItem]
    pagination: Optional[PaginationMeta] = Field(None, description="分页元数据(仅传分页参数时返回)")


class CreateA2AServerRequest(BaseModel):
    """新增A2A服务请求"""
    base_url: str = Field(..., description="服务URL")
    enabled: bool = Field(default=True, description="是否启用")
    category: str = Field(default="system", description="分类(system/platform)")
    platform_name: Optional[str] = Field(None, description="平台名称")
    auth_scheme: str = Field(default="none", description="出站鉴权策略(none/static_headers/bearer_token/api_key)")
    auth_token_header: Optional[str] = Field(None, description="api_key策略的令牌头名(默认X-API-Key)")
    auth_config: Optional[Dict] = Field(None, description="策略凭证(static_headers→headers/bearer_token→token/api_key→api_key)")


class UpdateA2AServerRequest(BaseModel):
    """更新A2A服务请求"""
    base_url: Optional[str] = Field(None, description="服务URL")
    enabled: Optional[bool] = Field(None, description="是否启用")
    category: Optional[str] = Field(None, description="分类(system/platform)")
    platform_name: Optional[str] = Field(None, description="平台名称")
    auth_scheme: Optional[str] = Field(None, description="出站鉴权策略(不传则保持原值)")
    auth_token_header: Optional[str] = Field(None, description="api_key策略的令牌头名(不传则保持原值)")
    auth_config: Optional[Dict] = Field(None, description="策略凭证(不传则保持原值,避免误清空)")


# ==================== 权限管理 ====================

class UserMcpPermissionsResponse(BaseModel):
    """用户MCP权限列表响应"""
    user_id: str
    mcp_server_names: List[str] = Field(default_factory=list, description="已授权的平台MCP服务名列表")
    api_keys_configured: Dict[str, bool] = Field(
        default_factory=dict,
        description="各服务个人密钥配置状态(仅是否已配置,不回显明文)",
    )


class UpdateUserMcpPermissionsRequest(BaseModel):
    """更新用户MCP权限请求"""
    mcp_server_names: List[str] = Field(default_factory=list, description="平台MCP服务名列表(全量覆盖)")
    api_keys: Optional[Dict[str, str]] = Field(
        None,
        description=(
            "个人MCP API Key增量更新(B模式,write-only不回显): "
            "键为服务名,非空值=设置/更新,空串=清除,未出现的键保持不变"
        ),
    )


class UserA2aPermissionsResponse(BaseModel):
    """用户A2A权限列表响应"""
    user_id: str
    a2a_server_ids: List[str] = Field(default_factory=list, description="已授权的平台A2A服务ID列表")


class UpdateUserA2aPermissionsRequest(BaseModel):
    """更新用户A2A权限请求"""
    a2a_server_ids: List[str] = Field(default_factory=list, description="平台A2A服务ID列表(全量覆盖)")

# ==================== 工具包描述符(S3插件化,注册层元数据) ====================


class AdminToolPackToolItem(BaseModel):
    """工具包内单个工具条目(名称/描述/审批分级)"""
    name: str = Field(description="工具函数名(LLM调用名)")
    description: str = Field(description="工具职责描述")
    effect: str = Field(description="审批分级(read/write/dangerous,审批拦截权威值)")


class AdminToolPackItem(BaseModel):
    """工具包描述符条目(管理端可视化)"""
    name: str = Field(description="包名(注册键)")
    display_name: str = Field(description="展示名")
    description: str = Field(description="包职责描述")
    version: str = Field(description="包版本")
    environment: str = Field(description="适用环境(local/cloud/both)")
    declared_effect: str = Field(description="包级效果声明(主等级)")
    optional: bool = Field(description="是否按需注入(条件注册)")
    dynamic_manifest: bool = Field(description="工具清单是否运行时发现(MCP)")
    tools: List[AdminToolPackToolItem] = Field(default_factory=list, description="包内工具清单")
    effect_warnings: List[str] = Field(
        default_factory=list,
        description="效果声明联动警示: 实际分级高于包声明的工具名(声明滞后提示)",
    )


class AdminToolPackListResponse(BaseModel):
    """工具包列表响应"""
    packs: List[AdminToolPackItem] = Field(default_factory=list, description="全部工具包描述符")


class AdminToolLoadingStatusResponse(BaseModel):
    """U7 工具加载状态(只读可观测: 当前模式/各组工具数/总工具数/降级原因)"""
    mode: str = Field(description="生效加载模式(full/group)")
    requested_groups: List[str] = Field(default_factory=list, description="按组模式请求的包名")
    loaded_packs: Dict[str, int] = Field(default_factory=dict, description="包名→装载工具数")
    total_tools: int = Field(description="装载工具总数")
    degraded_reason: Optional[str] = Field(None, description="降级/配置异常原因(None=正常)")
    source: str = Field(description="数据来源: runtime=最近一次真实装配; config=按配置静态推导")


# ==================== 用户自建服务使用情况(管理端) ====================

class UserServiceUsageItem(BaseModel):
    """用户自建服务使用情况条目

    调用/失败数据复用MCP连接注册表本副本口径;A2A暂无per-server指标,对应字段为null。
    """
    kind: str = Field(..., description="服务类型(mcp/a2a)")
    resource_id: str = Field(..., description="资源标识(MCP服务名/A2A服务ID)")
    display_name: Optional[str] = Field(None, description="可读名称")
    base_url: Optional[str] = Field(None, description="服务URL")
    owner_user_id: str = Field(..., description="所有者用户ID")
    owner_username: str = Field("", description="所有者用户名")
    owner_display_name: Optional[str] = Field(None, description="所有者显示名")
    enabled: bool = Field(True, description="启用状态")
    auth_scheme: str = Field("none", description="鉴权策略")
    auth_configured: bool = Field(False, description="鉴权凭证是否已配置")
    invoke_timeout: Optional[int] = Field(None, description="单次调用超时(秒,MCP)")
    max_concurrency: Optional[int] = Field(None, description="单服务并发上限(MCP)")
    health_state: Optional[str] = Field(None, description="健康状态(MCP本副本口径)")
    calls_total: Optional[int] = Field(None, description="调用总数(本副本)")
    calls_failed: Optional[int] = Field(None, description="失败调用数(本副本)")
    success_rate: Optional[float] = Field(None, description="成功率(本副本)")
    last_ok_at: Optional[float] = Field(None, description="最近成功时间戳(秒)")
    last_failure_at: Optional[float] = Field(None, description="最近失败时间戳(秒)")
    last_failure_message: Optional[str] = Field(None, description="最近失败原因")


class UserServiceUsageResponse(BaseModel):
    """用户自建服务使用情况响应(分页)"""
    kind: str = Field(..., description="服务类型(mcp/a2a)")
    items: List[UserServiceUsageItem] = Field(default_factory=list)
    pagination: PaginationMeta = Field(..., description="分页元数据")


class AdminUserServiceEnabledResponse(BaseModel):
    """管理员启停用户自建服务响应

    仅回显标识/名称/启停状态/所有者,不包含任何凭证字段。
    """
    id: str = Field(..., description="资源标识(MCP服务名/A2A服务ID)")
    name: Optional[str] = Field(None, description="可读名称")
    enabled: bool = Field(..., description="启停状态")
    owner_user_id: str = Field(..., description="所有者用户ID")


# ==================== 组织 / 角色 / 权限 / 计划 ====================


class AdminOrganizationItem(BaseModel):
    """管理端组织列表项"""
    org_id: str = Field(..., description="组织ID")
    slug: str = Field(..., description="组织唯一标识")
    name: str = Field(..., description="组织名称")
    description: str = Field("", description="组织描述")
    owner_user_id: str = Field(..., description="属主用户ID")
    owner_username: Optional[str] = Field(None, description="属主用户名")
    status: str = Field(..., description="组织状态(active/archived)")
    member_count: int = Field(0, description="成员数")
    plan_key: Optional[str] = Field(None, description="组织订阅计划(无订阅为null)")
    plan_name: Optional[str] = Field(None, description="组织订阅计划名称(无订阅为null)")
    created_at: Optional[str] = Field(None, description="创建时间")


class AdminOrganizationListResponse(BaseModel):
    """组织列表响应(分页)"""
    organizations: List[AdminOrganizationItem] = Field(default_factory=list)
    pagination: PaginationMeta


class AdminOrganizationRoleBrief(BaseModel):
    """组织内角色摘要"""
    role_id: str = Field(..., description="角色ID")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")


class AdminOrgMemberItem(BaseModel):
    """组织成员列表项"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    email: Optional[str] = Field(None, description="邮箱")
    platform_role: str = Field(..., description="平台身份(super_admin/admin/user)")
    member_status: str = Field(..., description="成员状态(active/suspended)")
    role_ids: List[str] = Field(default_factory=list, description="组织内角色ID列表")
    roles: List[AdminOrganizationRoleBrief] = Field(
        default_factory=list, description="组织内角色摘要",
    )
    joined_at: Optional[str] = Field(None, description="加入时间")


class AdminOrgMemberListResponse(BaseModel):
    """组织成员列表响应"""
    org_id: str = Field(..., description="组织ID")
    members: List[AdminOrgMemberItem] = Field(default_factory=list)


class AdminRoleItem(BaseModel):
    """角色列表项"""
    role_id: str = Field(..., description="角色ID")
    org_id: Optional[str] = Field(None, description="所属组织(NULL=系统内置)")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")
    description: str = Field("", description="角色描述")
    is_system: bool = Field(False, description="是否系统内置(只读)")
    scope: str = Field("organization", description="作用域(platform/organization)")
    permission_codes: List[str] = Field(default_factory=list, description="权限码列表")
    assignment_count: int = Field(0, description="被授予次数")


class AdminRoleListResponse(BaseModel):
    """角色列表响应"""
    roles: List[AdminRoleItem] = Field(default_factory=list)


class AdminPermissionItem(BaseModel):
    """权限码目录项"""
    code: str = Field(..., description="权限码")
    resource: str = Field(..., description="资源")
    action: str = Field(..., description="动作")
    category: str = Field(..., description="分类")
    surface: str = Field("", description="作用面：admin / organization / business")
    name: str = Field("", description="名称")
    description: str = Field("", description="说明")
    is_builtin: bool = Field(True, description="是否内置")


class AdminPermissionListResponse(BaseModel):
    """权限码目录响应(按分类分组)"""
    permissions: List[AdminPermissionItem] = Field(default_factory=list)
    categories: Dict[str, List[AdminPermissionItem]] = Field(
        default_factory=dict, description="分类 → 权限码",
    )


class AdminEffectiveRoleItem(BaseModel):
    """有效访问预览中的角色项"""
    role_id: str = Field(..., description="角色ID")
    key: str = Field(..., description="角色标识")
    name: str = Field(..., description="角色名称")
    org_id: Optional[str] = Field(None, description="授予作用域(NULL=平台级)")


class AdminEffectiveEntitlements(BaseModel):
    """有效权益(与权限分区返回)"""
    plan_key: Optional[str] = Field(None, description="生效计划标识")
    plan_name: Optional[str] = Field(None, description="生效计划名称")
    source: str = Field("none", description="生效来源(org/user/default/none)")
    values: Dict[str, Any] = Field(default_factory=dict, description="权益键值表")
    exempt: bool = Field(False, description="是否豁免套餐约束(超管/平台管理员)")


class AdminEffectiveAccessResponse(BaseModel):
    """有效访问预览(只读,不参与鉴权)"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    platform_role: str = Field(..., description="平台身份")
    org_id: Optional[str] = Field(None, description="预览作用域组织ID")
    roles: List[AdminEffectiveRoleItem] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list, description="有效权限码")
    entitlements: AdminEffectiveEntitlements = Field(
        default_factory=AdminEffectiveEntitlements,
    )


class AdminPlanItem(BaseModel):
    """订阅计划项"""
    key: str = Field(..., description="计划标识")
    name: str = Field(..., description="计划名称")
    rank: int = Field(0, description="档位排序")
    description: str = Field("", description="计划描述")
    is_default: bool = Field(False, description="是否默认计划")
    is_public: bool = Field(True, description="是否对外可见")
    status: str = Field("active", description="计划状态")
    scope: str = Field("both", description="计划类别(personal/organization/both)")
    entitlements: Dict[str, Any] = Field(default_factory=dict, description="权益键值表")


class AdminPlanListResponse(BaseModel):
    """订阅计划列表响应"""
    plans: List[AdminPlanItem] = Field(default_factory=list)


class AdminSubscriptionItem(BaseModel):
    """订阅项"""
    subject_type: str = Field(..., description="主体类型(user/org)")
    subject_id: str = Field(..., description="主体ID")
    plan_key: str = Field(..., description="计划标识")
    status: str = Field(..., description="订阅状态")
    started_at: Optional[str] = Field(None, description="开始时间")
    current_period_end: Optional[str] = Field(None, description="当前周期结束时间")


class AdminCancelSubscriptionResult(BaseModel):
    """取消用户订阅结果"""
    subject_type: str = Field(..., description="主体类型")
    subject_id: str = Field(..., description="主体ID")
    plan_key: str = Field(..., description="被取消的计划标识")
    plan_name: Optional[str] = Field(None, description="被取消的计划名称")
    status: str = Field(..., description="取消后的订阅状态")
    canceled_at: Optional[str] = Field(None, description="取消时间")
    expired_grants: int = Field(0, description="作废的周期额度条数")


class CreateOrganizationRequest(BaseModel):
    """新建组织请求"""
    slug: str = Field(..., min_length=2, max_length=64, description="组织唯一标识")
    name: str = Field(..., min_length=1, max_length=128, description="组织名称")
    description: str = Field("", max_length=1000, description="组织描述")
    owner_user_id: str = Field(..., min_length=1, description="属主用户ID")
    plan_key: Optional[str] = Field(None, description="初始订阅计划(可空)")


class UpdateOrganizationRequest(BaseModel):
    """更新组织请求(部分更新)"""
    slug: Optional[str] = Field(None, min_length=2, max_length=64, description="组织唯一标识")
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = Field(None, max_length=1000)
    status: Optional[str] = Field(None, description="组织状态(active/archived)")
    owner_user_id: Optional[str] = Field(None, description="新属主用户ID")


class AddOrganizationMemberRequest(BaseModel):
    """添加组织成员请求"""
    user_id: str = Field(..., min_length=1, description="用户ID")
    role_ids: List[str] = Field(default_factory=list, description="组织内角色ID列表")


class UpdateOrganizationMemberRolesRequest(BaseModel):
    """覆盖组织成员角色请求"""
    role_ids: List[str] = Field(default_factory=list, description="组织内角色ID列表")


class AdminOrgUserCandidate(BaseModel):
    """可加入组织的普通用户候选"""
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    email: Optional[str] = Field(None, description="邮箱")


class AdminOrgUserCandidateListResponse(BaseModel):
    """可加入组织的普通用户候选列表"""
    users: List[AdminOrgUserCandidate] = Field(default_factory=list)
    pagination: PaginationMeta


class UpdateUserRolesRequest(BaseModel):
    """全量覆盖用户角色授予请求"""
    org_id: Optional[str] = Field(None, description="组织ID(NULL=平台级)")
    role_ids: List[str] = Field(default_factory=list, description="角色ID列表")


class CreateRoleRequest(BaseModel):
    """新建角色请求（org_id 为空表示平台级角色）"""
    org_id: Optional[str] = Field(None, description="所属组织ID(NULL=平台级角色)")
    key: str = Field(..., min_length=2, max_length=64, description="角色标识")
    name: str = Field(..., min_length=1, max_length=128, description="角色名称")
    description: str = Field("", max_length=1000)
    permission_codes: List[str] = Field(default_factory=list, description="权限码列表")


class UpdateRoleRequest(BaseModel):
    """更新角色请求(部分更新)"""
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = Field(None, max_length=1000)
    permission_codes: Optional[List[str]] = Field(
        None, description="权限码列表(全量覆盖,None=保持不变)",
    )


class UpdatePlanRequest(BaseModel):
    """更新计划请求(部分更新)"""
    name: Optional[str] = Field(None, min_length=1, max_length=64)
    description: Optional[str] = Field(None, max_length=1000)
    rank: Optional[int] = Field(None, description="档位排序")
    is_public: Optional[bool] = None
    scope: Optional[str] = Field(None, description="计划类别(personal/organization/both)")
    status: Optional[str] = Field(None, description="计划状态(active/disabled)")
    entitlements: Optional[Dict[str, Any]] = Field(
        None, description="权益键值表(全量覆盖,None=保持不变)",
    )


class CreatePlanRequest(BaseModel):
    """新建计划请求（类别仅允许 personal / organization；标识由后端生成）"""
    name: str = Field(..., min_length=1, max_length=64, description="计划名称")
    description: str = Field("", max_length=1000, description="计划描述")
    rank: int = Field(0, description="档位排序")
    scope: str = Field(..., description="计划类别(personal/organization)")
    is_public: bool = Field(True, description="是否对外可见")
    is_default: bool = Field(False, description="是否默认计划")
    entitlements: Dict[str, Any] = Field(default_factory=dict, description="权益键值表")


class GrantCreditsRequest(BaseModel):
    """管理员发放额度请求"""
    owner_type: str = Field(..., description="归属主体类型(user/org)")
    owner_id: str = Field(..., min_length=1, description="归属主体ID")
    amount: float = Field(..., gt=0, description="发放额度(支持两位小数)")
    reason: str = Field("", max_length=64, description="发放原因")
    plan_key: Optional[str] = Field(None, description="关联计划标识(可空)")
    period_start: Optional[str] = Field(None, description="生效开始时间(ISO8601,可空)")
    period_end: Optional[str] = Field(None, description="生效结束时间(ISO8601,可空)")
    source_ref: Optional[str] = Field(None, max_length=128, description="幂等外部引用")


class AdjustCreditsRequest(BaseModel):
    """管理员调整额度请求（正数发放，负数回收）"""
    owner_type: str = Field(..., description="归属主体类型(user/org)")
    owner_id: str = Field(..., min_length=1, description="归属主体ID")
    amount: float = Field(..., description="调整数量(正=发放,负=回收，支持两位小数)")
    reason: str = Field("", max_length=64, description="调整原因")
    source_ref: Optional[str] = Field(None, max_length=128, description="幂等外部引用")


class CreditGrantItem(BaseModel):
    """额度授予项"""
    grant_id: str
    owner_type: str
    owner_id: str
    source: str
    plan_key: Optional[str] = None
    amount: float
    consumed: float
    remaining: float
    status: str
    period_start: Optional[str] = None
    period_end: Optional[str] = None


class CreditGrantResult(BaseModel):
    """额度发放/调整结果"""
    grant_id: Optional[str] = None
    granted: float = 0.0
    adjusted: float = 0.0
    remaining: float = 0.0
    balance_after: float = 0.0
    period_start: Optional[str] = None
    period_end: Optional[str] = None


class CreditGrantListResponse(BaseModel):
    """额度授予列表响应"""
    grants: List[CreditGrantItem] = Field(default_factory=list)
    total_granted: float = 0.0
    total_consumed: float = 0.0
    total_remaining: float = 0.0


class CreditPricingRequest(BaseModel):
    """积分定价配置请求"""
    default_token_rate: int = Field(1000, description="全局默认换算率(每多少 token 记 1 积分)")
    model_multipliers: Dict[str, float] = Field(default_factory=dict, description="模型倍率")
    feature_multipliers: Dict[str, float] = Field(default_factory=dict, description="功能倍率")
    cached_token_weight: float = Field(1.0, description="缓存命中 token 权重[0,1]")


class CreditPricingResponse(BaseModel):
    """积分定价配置响应"""
    default_token_rate: int = 1000
    model_multipliers: Dict[str, float] = Field(default_factory=dict)
    feature_multipliers: Dict[str, float] = Field(default_factory=dict)
    cached_token_weight: float = 1.0


class AssignSubscriptionRequest(BaseModel):
    """分配/变更订阅请求"""
    plan_key: str = Field(..., min_length=1, description="计划标识")
    current_period_end: Optional[str] = Field(
        None, description="当前周期结束时间(ISO8601,可空)",
    )
