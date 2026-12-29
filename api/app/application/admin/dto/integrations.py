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

"""管理端 MCP/A2A 服务、用户权限、工具包与用户服务用量 DTO。"""
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.application.admin.dto.pagination import PaginationMeta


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
