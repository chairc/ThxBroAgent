#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""系统管理路由 - 用户管理/MCP&A2A配置管理/权限分配

权限分级:
- 超级管理员(require_super_admin): 全局用户管理(角色/状态/资料/删除/会话)、
  系统MCP/A2A配置、用户MCP/A2A授权与密钥。
- 平台管理员(require_admin): 仅其绑定平台MCP(managed_mcp_server)管理域内——
  查看该平台授权用户列表、更新该平台服务个人密钥(授权勾选保持现状)。
"""
import logging
import os
import socket
from typing import Optional, Dict

from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import JSONResponse

from app.application.errors.exceptions import AssetDeletionBlockedError
from app.application.admin.service import AdminService
from app.domain.app_config.models.app_config import (
    MCPServerAuthScheme,
    MCPServerConfig, MCPTransport, A2AServerConfig, A2AAuthScheme,
)
from app.domain.identity.models.user import User, UserRole
from app.interfaces.schemas.admin.admin import (
    AdminUserListResponse, AdminUserItem,
    CreateUserRequest,
    UpdateUserRoleRequest, UpdateUserStatusRequest, UpdateUserProfileRequest,
    SetUserPasswordRequest,
    AdminUserSessionsResponse,
    AdminAssetImpactResponse,
    AdminAssetOverviewResponse,
    AdminArchiveOrphanSkillsResponse,
    AdminOrphanAssetsResponse,
    AdminOwnershipTransferRequest,
    AdminOwnershipTransferResponse,
    AdminUserServiceEnabledResponse,
    AdminMCPServerListResponse,
    AdminMCPServerHealthResponse, AdminMCPServerHealthItem,
    CreateMCPServerRequest, UpdateMCPServerRequest, UpdateEnabledRequest,
    AdminA2AServerListResponse,
    CreateA2AServerRequest, UpdateA2AServerRequest,
    UserMcpPermissionsResponse, UpdateUserMcpPermissionsRequest,
    UserA2aPermissionsResponse, UpdateUserA2aPermissionsRequest,
    AdminToolPackListResponse, AdminToolPackItem, AdminToolPackToolItem,
    AdminToolLoadingStatusResponse,
    PaginationMeta, UserServiceUsageResponse,
)
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.sessions.session import ListSessionItem
from app.bootstrap.wiring.admin import get_admin_service
from app.bootstrap.wiring.agents import _get_user_mcp_api_key
from app.interfaces.http.dependencies import require_admin, require_super_admin
from app.core.i18n import localized

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["系统管理"])


def _parse_a2a_auth_scheme(value: Optional[str]) -> A2AAuthScheme:
    """解析A2A鉴权策略字符串(非法值返回400,避免静默落none)"""
    try:
        return A2AAuthScheme(value or A2AAuthScheme.NONE.value)
    except ValueError:
        allowed = "/".join(scheme.value for scheme in A2AAuthScheme)
        raise HTTPException(
            status_code=400,
            detail=localized("Unsupported A2A auth policy [{value}], allowed values: {allowed}", value=value, allowed=allowed),
        )


# ==================== 用户管理 ====================

@router.post(
    path="/users",
    response_model=Response[AdminUserItem],
    summary="手动创建用户(超级管理员)",
    description="创建普通用户或管理员；密码只用于写入，不会返回",
)
async def create_user(
        request: CreateUserRequest,
        admin_service: AdminService = Depends(get_admin_service),
        _super_admin: User = Depends(require_super_admin),
) -> Response[AdminUserItem]:
    """Create a user with the requested role and a hashed initial password."""
    user = await admin_service.create_user(
        username=request.username,
        password=request.password,
        phone=request.phone,
        email=request.email or "",
        role=request.role,
    )
    return Response.success(msg="User created", data=user)

@router.get(
    path="/users",
    response_model=Response[AdminUserListResponse],
    summary="获取用户列表(分页)",
    description="分页获取用户列表(含角色、状态、MCP/A2A权限摘要),需要管理员权限",
)
async def list_users(
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        mcp_server: Optional[str] = Query(default=None, description="按MCP服务名筛选(仅展示已授权该MCP的用户)"),
        a2a_server: Optional[str] = Query(default=None, description="按A2A服务ID筛选(仅展示已授权该A2A的用户)"),
        role: Optional[str] = Query(default=None, description="按角色筛选(super_admin/admin/user)"),
        search: Optional[str] = Query(default=None, description="按用户名/手机号/显示名模糊搜索"),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminUserListResponse]:
    # 平台管理员管理域收敛: 仅可见其绑定平台MCP下的授权用户(未绑定则空列表)
    """分页查询用户列表

    Args:
        page: 页码，从 1 开始
        page_size: 每页数量，1-100
        mcp_server: 按已授权的 MCP 服务筛选
        a2a_server: 按已授权的 A2A 服务筛选
        role: 按角色筛选：super_admin/admin/user
        search: 按用户名/手机号/显示名模糊搜索
    """
    if current_user.role == UserRole.ADMIN:
        scope = current_user.managed_mcp_server
        if not scope:
            return Response.success(
                msg="平台管理员未绑定管理平台,请联系超级管理员配置",
                data=AdminUserListResponse(
                    users=[],
                    pagination=PaginationMeta(page=page, page_size=page_size, total=0, total_pages=0),
                ),
            )
        mcp_server = scope
        a2a_server = None
    users, pagination = await admin_service.list_users(
        page, page_size, mcp_server, a2a_server, role, search,
    )
    return Response.success(
        msg="获取用户列表成功",
        data=AdminUserListResponse(users=users, pagination=pagination),
    )


@router.put(
    path="/users/{user_id}/role",
    response_model=Response[AdminUserItem],
    summary="更新用户角色",
    description="更新用户角色(admin/user)及平台管理员绑定管理域,超级管理员不可被修改,仅超级管理员可操作",
)
async def update_user_role(
        user_id: str,
        request: UpdateUserRoleRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminUserItem]:
    """更新用户角色

    Args:
        user_id: 用户 ID
    """
    user = await admin_service.update_user_role(
        user_id, request.role, managed_mcp_server=request.managed_mcp_server,
    )
    return Response.success(msg="更新用户角色成功", data=user)


@router.put(
    path="/users/{user_id}/status",
    response_model=Response[AdminUserItem],
    summary="启用/禁用用户",
    description="启用或禁用用户,超级管理员不可被禁用,管理员不可禁用自己,仅超级管理员可操作",
)
async def update_user_status(
        user_id: str,
        request: UpdateUserStatusRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminUserItem]:
    """启用或停用用户

    Args:
        user_id: 用户 ID
    """
    user = await admin_service.update_user_status(user_id, request.is_active, current_user.id)
    return Response.success(msg="更新用户状态成功", data=user)


@router.put(
    path="/users/{user_id}/profile",
    response_model=Response[AdminUserItem],
    summary="更新用户基本信息",
    description="更新用户显示名称/手机号/邮箱/头像(支持部分更新,仅传需要修改的字段),仅超级管理员可操作",
)
async def update_user_profile(
        user_id: str,
        request: UpdateUserProfileRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminUserItem]:
    """更新用户资料

    Args:
        user_id: 用户 ID
    """
    user = await admin_service.update_user_profile(
        user_id,
        display_name=request.display_name,
        phone=request.phone,
        email=request.email,
        avatar=request.avatar,
    )
    return Response.success(msg="更新用户基本信息成功", data=user)


@router.put(
    path="/users/{user_id}/password",
    response_model=Response[Optional[Dict]],
    summary="设置/重置用户登录密码",
    description="设置或重置用户的手机号+密码登录密码(8-64位),仅超级管理员可操作",
)
async def set_user_password(
        user_id: str,
        request: SetUserPasswordRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """设置用户登录密码

    Args:
        user_id: 用户 ID
    """
    await admin_service.set_user_password(user_id, request.password)
    return Response.success(msg="设置登录密码成功")


@router.get(
    path="/users/{user_id}/asset-impact",
    response_model=Response[AdminAssetImpactResponse],
    summary="用户资产影响预检",
    description="盘查用户自建Bot/MCP/A2A/技能/入站凭证/会话影响面(删除前预检,只读);"
                "仅超级管理员可操作",
)
async def get_user_asset_impact(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminAssetImpactResponse]:
    """查询删除用户前的资产影响面

    Args:
        user_id: 用户 ID
    """
    impact = await admin_service.get_user_asset_impact(user_id)
    return Response.success(msg="获取用户资产影响面成功", data=impact)


@router.delete(
    path="/users/{user_id}",
    response_model=Response[Optional[Dict]],
    summary="删除用户",
    description="删除用户(仅超级管理员可操作,超级管理员账户不可删除);"
                "用户存在资产时需显式confirm_user_id,公开Bot/活跃入站凭证需额外放行位",
)
async def delete_user(
        user_id: str,
        confirm_user_id: Optional[str] = Query(
            None, description="显式确认: 必须等于待删除用户ID,否则存在资产时返回409",
        ),
        archive_assets: bool = Query(
            False,
            description="资源级处置: Bot归档并转交、自建MCP/A2A停用并转交、"
                        "个人技能归档、入站凭证吊销(先代码后外键,不删数据)",
        ),
        revoke_inbound: bool = Query(
            False, description="确认用户Bot入站凭证随删除失效(活跃凭证硬阻断放行位)",
        ),
        force_public: bool = Query(
            False, description="确认强制处理公开Bot(公开Bot硬阻断放行位,超管权限)",
        ),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """删除用户并处置其资产

    Args:
        user_id: 用户 ID
        confirm_user_id: 显式确认值，必须等于待删除用户 ID
        archive_assets: 是否归档并转交用户资产
        revoke_inbound: 是否确认吊销 Bot 入站凭证
        force_public: 是否确认强制处理公开 Bot
    """
    try:
        disposed = await admin_service.delete_user(
            user_id,
            confirm_user_id=confirm_user_id,
            archive_assets=archive_assets,
            revoke_inbound=revoke_inbound,
            force_public=force_public,
            operator_id=current_user.id,
        )
    except AssetDeletionBlockedError as exc:
        # 全局异常处理器不转发data, 这里显式返回统一Response以便前端展示影响面
        return JSONResponse(
            status_code=exc.status_code,
            content=Response.fail(
                exc.code,
                exc.msg,
                data={
                    "user_id": user_id,
                    "asset_impact": exc.impact.model_dump(mode="json") if exc.impact else {},
                    "remediation": exc.remediation,
                },
            ).model_dump(mode="json"),
        )
    return Response.success(msg="删除用户成功", data=disposed)


@router.get(
    path="/users/{user_id}/sessions",
    response_model=Response[AdminUserSessionsResponse],
    summary="获取用户会话列表",
    description="查看指定用户的全部任务会话(仅列表信息,不含事件详情);"
                "平台管理员仅可查看其绑定平台授权用户的会话",
)
async def list_user_sessions(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminUserSessionsResponse]:
    # 平台管理员管理域约束: 仅可查看其绑定平台授权用户的会话
    """查询指定用户的会话列表

    Args:
        user_id: 用户 ID
    """
    actor_scope = None
    if current_user.role == UserRole.ADMIN:
        actor_scope = current_user.managed_mcp_server
        if not actor_scope:
            raise HTTPException(
                status_code=403,
                detail="Your platform administrator account is not bound to an admin platform, please contact a super administrator to configure it",
            )
    sessions = await admin_service.list_user_sessions(user_id, actor_scope=actor_scope)
    return Response.success(
        msg="获取用户会话列表成功",
        data=AdminUserSessionsResponse(
            user_id=user_id,
            sessions=[
                ListSessionItem(
                    session_id=s.id,
                    title=s.title,
                    automation_task_id=s.automation_task_id,
                    automation_task_type=s.automation_task_type,
                    latest_message=s.latest_message,
                    latest_message_at=s.latest_message_at,
                    status=s.status,
                    unread_message_count=s.unread_message_count,
                )
                for s in sessions
            ],
        ),
    )


# ==================== MCP配置管理 ====================

@router.get(
    path="/mcp-servers",
    response_model=Response[AdminMCPServerListResponse],
    summary="获取MCP服务列表",
    description="获取MCP服务基础配置列表(不含工具列表,工具通过/mcp-servers/{name}/tools懒加载)",
)
async def list_mcp_servers(
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminMCPServerListResponse]:
    """列出 MCP 服务

    Args:
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    servers = await admin_service.list_mcp_servers()
    return Response.success(
        msg="获取MCP服务列表成功",
        data=AdminMCPServerListResponse(mcp_servers=servers),
    )


@router.get(
    path="/mcp-servers/health",
    response_model=Response[AdminMCPServerHealthResponse],
    summary="获取MCP服务健康与延迟快照",
    description=(
        "per-server健康状态/成功率/延迟分位/最近失败原因(排障口径)。"
        "计数为本副本进程内口径(api多副本各自统计),跨副本聚合请用Prometheus指标"
        "mcp_invoke_total / mcp_invoke_duration_seconds / mcp_pool_health"
    ),
)
async def get_mcp_servers_health(
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminMCPServerHealthResponse]:
    """获取 MCP 服务健康状态列表

    Args:
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    from app.domain.agents.tools.mcp_registry import get_mcp_connection_registry

    servers = await admin_service.list_mcp_servers()
    snapshots = get_mcp_connection_registry().health_snapshot(
        [server.server_name for server in servers]
    )
    return Response.success(
        msg="获取MCP健康快照成功",
        data=AdminMCPServerHealthResponse(
            servers=[AdminMCPServerHealthItem(**item) for item in snapshots],
            replica=f"{socket.gethostname()}:{os.getpid()}",
        ),
    )


@router.get(
    path="/mcp-servers/{server_name}/tools",
    response_model=Response[Optional[Dict]],
    summary="获取MCP服务工具列表",
    description="懒加载: 连接指定MCP服务获取工具名列表(超时10s,user_api_key服务需当前管理员已配置个人密钥)",
)
async def get_mcp_server_tools(
        server_name: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    # 获取当前管理员的个人MCP密钥(供user_api_key策略服务探测鉴权)
    """探测并列出 MCP 服务可用工具

    Args:
        server_name: MCP 服务名
    """
    user_api_key = await _get_user_mcp_api_key(current_user.id, server_name)
    result = await admin_service.get_mcp_server_tools(server_name, user_api_key=user_api_key)
    return Response.success(msg="获取工具列表成功", data=result)


@router.post(
    path="/mcp-servers",
    response_model=Response[Optional[Dict]],
    summary="新增MCP服务配置",
    description="新增MCP服务配置(系统/平台),需要超级管理员权限",
)
async def create_mcp_server(
        request: CreateMCPServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    # B模式标准: 鉴权字段不在管理面暴露,按分类派生——
    # platform(业务系统)→user_api_key(管理员在用户分配时配置个人密钥),
    # system(公共服务)→none(静态headers原样透传)
    """新增 MCP 服务配置

    Args:
        request: 请求体
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    is_platform = request.category == "platform"
    config = MCPServerConfig(
        transport=MCPTransport(request.transport),
        enabled=request.enabled,
        description=request.description,
        env=request.env,
        requires_auth=is_platform,
        auth_scheme=MCPServerAuthScheme.USER_API_KEY if is_platform else MCPServerAuthScheme.NONE,
        command=request.command,
        args=request.args,
        url=request.url,
        headers=request.headers,
        category=request.category,
        platform_name=request.platform_name,
        cacheable_tools=request.cacheable_tools,
        idempotent_tools=request.idempotent_tools,
        invoke_timeout=request.invoke_timeout,
        max_concurrency=request.max_concurrency,
    )
    await admin_service.create_mcp_server(config, request.server_name)
    return Response.success(msg="新增MCP服务配置成功")


@router.put(
    path="/mcp-servers/{server_name}",
    response_model=Response[Optional[Dict]],
    summary="更新MCP服务配置",
    description="更新MCP服务配置(含分类、平台名),需要超级管理员权限",
)
async def update_mcp_server(
        server_name: str,
        request: UpdateMCPServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    # 先获取现有配置,再用请求中的非空字段覆盖(全量覆盖语义)
    # B模式标准: 鉴权字段按分类派生(同新增),编辑后与分类保持一致
    """更新 MCP 服务配置

    Args:
        server_name: MCP 服务名
    """
    effective_category = request.category if request.category else "system"
    is_platform = effective_category == "platform"
    config = MCPServerConfig(
        transport=MCPTransport(request.transport) if request.transport else MCPTransport.STREAMABLE_HTTP,
        enabled=request.enabled if request.enabled is not None else True,
        description=request.description,
        env=request.env,
        requires_auth=is_platform,
        auth_scheme=MCPServerAuthScheme.USER_API_KEY if is_platform else MCPServerAuthScheme.NONE,
        command=request.command,
        args=request.args,
        url=request.url,
        headers=request.headers,
        category=effective_category,
        platform_name=request.platform_name,
        cacheable_tools=request.cacheable_tools or [],
        idempotent_tools=request.idempotent_tools or [],
        invoke_timeout=request.invoke_timeout,
        max_concurrency=request.max_concurrency,
    )
    await admin_service.update_mcp_server(server_name, config)
    return Response.success(msg="更新MCP服务配置成功")


@router.delete(
    path="/mcp-servers/{server_name}",
    response_model=Response[Optional[Dict]],
    summary="删除MCP服务配置",
    description="删除MCP服务配置,需要超级管理员权限",
)
async def delete_mcp_server(
        server_name: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """删除 MCP 服务配置

    Args:
        server_name: MCP 服务名
    """
    await admin_service.delete_mcp_server(server_name)
    return Response.success(msg="删除MCP服务配置成功")


@router.put(
    path="/mcp-servers/{server_name}/enabled",
    response_model=Response[Optional[Dict]],
    summary="启用/禁用MCP服务",
    description="更新MCP服务的启用状态",
)
async def set_mcp_server_enabled(
        server_name: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """启用或停用 MCP 服务

    Args:
        server_name: MCP 服务名
    """
    await admin_service.set_mcp_server_enabled(server_name, request.enabled)
    return Response.success(msg="更新MCP服务启用状态成功")


# ==================== A2A配置管理 ====================

@router.get(
    path="/a2a-servers",
    response_model=Response[AdminA2AServerListResponse],
    summary="获取A2A服务列表",
    description="获取A2A服务列表(含分类、平台名、授权用户数)",
)
async def list_a2a_servers(
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminA2AServerListResponse]:
    """列出 A2A 服务

    Args:
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    servers = await admin_service.list_a2a_servers()
    return Response.success(
        msg="获取A2A服务列表成功",
        data=AdminA2AServerListResponse(a2a_servers=servers),
    )


@router.post(
    path="/a2a-servers",
    response_model=Response[Optional[Dict]],
    summary="新增A2A服务配置",
    description="新增A2A服务配置,需要超级管理员权限",
)
async def create_a2a_server(
        request: CreateA2AServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """新增 A2A 服务配置

    Args:
        request: 请求体
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    config = A2AServerConfig(
        base_url=request.base_url,
        enabled=request.enabled,
        category=request.category,
        platform_name=request.platform_name,
        auth_scheme=_parse_a2a_auth_scheme(request.auth_scheme),
        auth_token_header=request.auth_token_header,
        auth_config=request.auth_config or {},
    )
    await admin_service.create_a2a_server(config)
    return Response.success(msg="新增A2A服务配置成功")


@router.put(
    path="/a2a-servers/{a2a_id}",
    response_model=Response[Optional[Dict]],
    summary="更新A2A服务配置",
    description="更新A2A服务配置,需要超级管理员权限",
)
async def update_a2a_server(
        a2a_id: str,
        request: UpdateA2AServerRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """更新 A2A 服务配置

    Args:
        a2a_id: A2A 服务 ID
    """
    config = A2AServerConfig(
        id=a2a_id,
        base_url=request.base_url or "",
        enabled=request.enabled if request.enabled is not None else True,
        category=request.category if request.category else "system",
        platform_name=request.platform_name,
        auth_scheme=_parse_a2a_auth_scheme(request.auth_scheme) if request.auth_scheme else A2AAuthScheme.NONE,
        auth_token_header=request.auth_token_header,
        auth_config=request.auth_config or {},
    )
    # 鉴权字段未随请求提交时保持库中原值,避免部分更新误清空凭证导致委派被拦截
    auth_provided = bool(
        {"auth_scheme", "auth_token_header", "auth_config"} & request.model_fields_set
    )
    await admin_service.update_a2a_server(a2a_id, config, auth_provided=auth_provided)
    return Response.success(msg="更新A2A服务配置成功")


@router.delete(
    path="/a2a-servers/{a2a_id}",
    response_model=Response[Optional[Dict]],
    summary="删除A2A服务配置",
    description="删除A2A服务配置,需要超级管理员权限",
)
async def delete_a2a_server(
        a2a_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """删除 A2A 服务配置

    Args:
        a2a_id: A2A 服务 ID
    """
    await admin_service.delete_a2a_server(a2a_id)
    return Response.success(msg="删除A2A服务配置成功")


@router.put(
    path="/a2a-servers/{a2a_id}/enabled",
    response_model=Response[Optional[Dict]],
    summary="启用/禁用A2A服务",
    description="更新A2A服务的启用状态",
)
async def set_a2a_server_enabled(
        a2a_id: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """启用或停用 A2A 服务

    Args:
        a2a_id: A2A 服务 ID
    """
    await admin_service.set_a2a_server_enabled(a2a_id, request.enabled)
    return Response.success(msg="更新A2A服务启用状态成功")


# ==================== 权限管理 ====================

@router.get(
    path="/users/{user_id}/mcp-permissions",
    response_model=Response[UserMcpPermissionsResponse],
    summary="获取用户MCP权限列表",
    description="获取用户已授权的平台MCP服务名列表与个人密钥配置状态",
)
async def get_user_mcp_permissions(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[UserMcpPermissionsResponse]:
    """查询用户的 MCP 服务权限

    Args:
        user_id: 用户 ID
    """
    permissions = await admin_service.get_user_mcp_permissions(user_id)
    return Response.success(
        msg="获取用户MCP权限列表成功",
        data=UserMcpPermissionsResponse(
            user_id=user_id,
            mcp_server_names=permissions["mcp_server_names"],
            api_keys_configured=permissions["api_keys_configured"],
        ),
    )


@router.put(
    path="/users/{user_id}/mcp-permissions",
    response_model=Response[Optional[Dict]],
    summary="设置用户MCP权限",
    description="批量设置用户平台MCP权限(全量覆盖),可同时增量更新各服务个人密钥(非空=设置,空串=清除);"
                "平台管理员仅可更新其绑定平台服务的密钥(授权勾选保持现状)",
)
async def set_user_mcp_permissions(
        user_id: str,
        request: UpdateUserMcpPermissionsRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    # 平台管理员管理域约束: 仅能更新其绑定平台服务的密钥
    """更新用户的 MCP 服务权限

    Args:
        user_id: 用户 ID
    """
    actor_scope = None
    if current_user.role == UserRole.ADMIN:
        actor_scope = current_user.managed_mcp_server
        if not actor_scope:
            raise HTTPException(
                status_code=403,
                detail="Your platform administrator account is not bound to an admin platform, please contact a super administrator to configure it",
            )
    await admin_service.set_user_mcp_permissions(
        user_id, request.mcp_server_names,
        api_keys=request.api_keys, actor_scope=actor_scope,
    )
    return Response.success(msg="设置用户MCP权限成功")


@router.get(
    path="/users/{user_id}/a2a-permissions",
    response_model=Response[UserA2aPermissionsResponse],
    summary="获取用户A2A权限列表",
    description="获取用户已授权的平台A2A服务ID列表,仅超级管理员可操作",
)
async def get_user_a2a_permissions(
        user_id: str,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[UserA2aPermissionsResponse]:
    """查询用户的 A2A 服务权限

    Args:
        user_id: 用户 ID
    """
    permissions = await admin_service.get_user_a2a_permissions(user_id)
    return Response.success(
        msg="获取用户A2A权限列表成功",
        data=UserA2aPermissionsResponse(user_id=user_id, a2a_server_ids=permissions),
    )


@router.put(
    path="/users/{user_id}/a2a-permissions",
    response_model=Response[Optional[Dict]],
    summary="设置用户A2A权限",
    description="批量设置用户平台A2A权限(全量覆盖),仅超级管理员可操作",
)
async def set_user_a2a_permissions(
        user_id: str,
        request: UpdateUserA2aPermissionsRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[Optional[Dict]]:
    """更新用户的 A2A 服务权限

    Args:
        user_id: 用户 ID
    """
    await admin_service.set_user_a2a_permissions(user_id, request.a2a_server_ids)
    return Response.success(msg="设置用户A2A权限成功")


# ==================== 工具包描述符(S3插件化) ====================

@router.get(
    path="/tool-packs",
    response_model=Response[AdminToolPackListResponse],
    summary="工具包描述符列表",
    description=(
        "S3插件化: 内置工具包注册层元数据(名称/版本/适用环境/效果声明/工具清单)"
        "——工具协议与执行器零改动,清单经类级@tool自省静态派生零漂移;"
        "effect_warnings为效果声明联动警示(实际分级高于包声明,审批拦截不受影响)"
    ),
)
async def list_tool_packs(
        current_user: User = Depends(require_admin),
) -> Response[AdminToolPackListResponse]:
    """列出可用工具包及工具

    Args:
        current_user: 当前登录用户（依赖注入）
    """
    from app.domain.agents.tools.pack_registry import TOOL_PACKS

    packs = [
        AdminToolPackItem(
            name=p.name,
            display_name=p.display_name,
            description=p.description,
            version=p.version,
            environment=p.environment.value,
            declared_effect=p.declared_effect.value,
            optional=p.optional,
            dynamic_manifest=p.dynamic_manifest,
            tools=[
                AdminToolPackToolItem(
                    name=t.name, description=t.description, effect=t.effect.value,
                )
                for t in p.tool_manifest()
            ],
            effect_warnings=p.effect_warnings(),
        )
        for p in TOOL_PACKS
    ]
    return Response.success(data=AdminToolPackListResponse(packs=packs))


@router.get(
    path="/tool-loading",
    response_model=Response[AdminToolLoadingStatusResponse],
    summary="工具加载状态(只读)",
    description=(
        "U7: 当前工具加载模式(full/group)、按组装载后的各组工具数与总数、降级原因。"
        "优先返回本副本最近一次真实装配快照;未运行过任务时按配置静态推导。"
        "切换方式: config.yaml 的 tool_loading.mode/groups 或环境变量 "
        "TOOL_LOADING_MODE/TOOL_LOADING_GROUPS(默认 full,需重启生效)。"
    ),
)
async def get_tool_loading_status(
        current_user: User = Depends(require_admin),
) -> Response[AdminToolLoadingStatusResponse]:
    """查询当前工具加载状态快照

    Args:
        current_user: 当前登录用户（依赖注入）
    """
    from app.domain.agents.tools.pack_registry import (
        describe_tool_loading,
        get_latest_tool_loading_snapshot,
    )

    snapshot = get_latest_tool_loading_snapshot()
    source = "runtime"
    if snapshot is None:
        snapshot = describe_tool_loading()
        source = "config"

    return Response.success(data=AdminToolLoadingStatusResponse(
        mode=snapshot.mode,
        requested_groups=list(snapshot.requested_groups),
        loaded_packs=dict(snapshot.loaded_packs),
        total_tools=snapshot.total_tools,
        degraded_reason=snapshot.degraded_reason,
        source=source,
    ))


# ==================== 用户自建服务使用情况 ====================

@router.get(
    path="/user-services/usage",
    response_model=Response[UserServiceUsageResponse],
    summary="用户服务使用情况",
    description=(
        "分页查看用户自建MCP/A2A服务(谁配置了哪些服务、启用状态、最近调用与失败)。"
        "platform管理员仅可见其绑定平台授权用户的数据;MCP调用指标为本副本口径。"
    ),
)
async def list_user_service_usage(
        kind: str = Query(default="mcp", description="服务类型(mcp/a2a)"),
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="按服务标识/用户名/显示名/手机号模糊搜索"),
        owner_user_id: Optional[str] = Query(default=None, description="按所有者用户ID精确过滤"),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[UserServiceUsageResponse]:
    # 平台管理员管理域收敛: 仅可见其绑定平台授权用户的自建服务
    """分页查询用户服务用量

    Args:
        kind: 服务类型
        page: 页码
        page_size: 每页数量
        search: 模糊搜索
        owner_user_id: 按归属用户筛选
    """
    owner_scope_mcp = None
    if current_user.role == UserRole.ADMIN:
        owner_scope_mcp = current_user.managed_mcp_server
        if not owner_scope_mcp:
            raise HTTPException(
                status_code=403,
                detail="Your platform administrator account is not bound to an admin platform, please contact a super administrator to configure it",
            )
    items, pagination = await admin_service.list_user_service_usage(
        kind=kind,
        page=page,
        page_size=page_size,
        search=search,
        owner_user_id=owner_user_id,
        owner_scope_mcp=owner_scope_mcp,
    )
    return Response.success(
        msg="获取用户服务使用情况成功",
        data=UserServiceUsageResponse(kind=kind, items=items, pagination=pagination),
    )


@router.post(
    path="/user-services/mcp-servers/{server_id}/enabled",
    response_model=Response[AdminUserServiceEnabledResponse],
    summary="启停用户自建MCP服务",
    description="管理员启用/禁用用户自建MCP服务(仅owner_user_id非空);"
                "平台服务请使用原管理接口;响应不包含任何凭证字段",
)
async def set_user_mcp_server_enabled(
        server_id: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminUserServiceEnabledResponse]:
    """启用或停用用户自建 MCP 服务

    Args:
        server_id: 用户自建服务 ID
    """
    result = await admin_service.set_user_mcp_server_enabled(
        server_id, request.enabled, operator_id=current_user.id,
    )
    return Response.success(msg="更新MCP服务启停状态成功", data=result)


@router.post(
    path="/user-services/a2a-servers/{server_id}/enabled",
    response_model=Response[AdminUserServiceEnabledResponse],
    summary="启停用户自建A2A服务",
    description="管理员启用/禁用用户自建A2A服务(仅owner_user_id非空);"
                "平台服务请使用原管理接口;响应不包含任何凭证字段",
)
async def set_user_a2a_server_enabled(
        server_id: str,
        request: UpdateEnabledRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_admin),
) -> Response[AdminUserServiceEnabledResponse]:
    """启用或停用用户自建 A2A 服务

    Args:
        server_id: 用户自建服务 ID
    """
    result = await admin_service.set_user_a2a_server_enabled(
        server_id, request.enabled, operator_id=current_user.id,
    )
    return Response.success(msg="更新A2A服务启停状态成功", data=result)


# ==================== 所有权转移(仅超管) ====================

@router.post(
    path="/bots/{bot_id}/transfer",
    response_model=Response[AdminOwnershipTransferResponse],
    summary="转移Bot所有权",
    description="将他人自建Bot转移给指定接收人(仅改属主,配置/版本/ACL/入站凭证不变);仅超级管理员可操作",
)
async def transfer_bot(
        bot_id: str,
        request: AdminOwnershipTransferRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminOwnershipTransferResponse]:
    """转移 Bot 归属

    Args:
        bot_id: Bot ID
    """
    result = await admin_service.transfer_bot(
        bot_id, request.to_user_id, operator_id=current_user.id,
    )
    return Response.success(msg="转移Bot所有权成功", data=result)


@router.post(
    path="/user-services/mcp-servers/{server_name}/transfer",
    response_model=Response[AdminOwnershipTransferResponse],
    summary="转移自建MCP所有权",
    description="将用户自建MCP转移给指定接收人(仅改属主,配置与密钥不变);仅超级管理员可操作",
)
async def transfer_user_mcp_server(
        server_name: str,
        request: AdminOwnershipTransferRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminOwnershipTransferResponse]:
    """转移用户自建 MCP 服务归属

    Args:
        server_name: MCP 服务名
    """
    result = await admin_service.transfer_user_mcp_server(
        server_name, request.to_user_id, operator_id=current_user.id,
    )
    return Response.success(msg="转移自建MCP所有权成功", data=result)


@router.post(
    path="/user-services/a2a-servers/{server_id}/transfer",
    response_model=Response[AdminOwnershipTransferResponse],
    summary="转移自建A2A所有权",
    description="将用户自建A2A转移给指定接收人(仅改属主,凭证不变);仅超级管理员可操作",
)
async def transfer_user_a2a_server(
        server_id: str,
        request: AdminOwnershipTransferRequest,
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminOwnershipTransferResponse]:
    """转移用户自建 A2A 服务归属

    Args:
        server_id: 用户自建服务 ID
    """
    result = await admin_service.transfer_user_a2a_server(
        server_id, request.to_user_id, operator_id=current_user.id,
    )
    return Response.success(msg="转移自建A2A所有权成功", data=result)


# ==================== 资产总览(仅超管) ====================

@router.get(
    path="/assets/overview",
    response_model=Response[AdminAssetOverviewResponse],
    summary="资产总览",
    description=(
        "按资产类型汇总 + 按属主分页明细(Bot/MCP/A2A/个人技能/入站凭证)。"
        "固定聚合查询,无N+1;只返回计数与用户基础信息,不返回URL/凭证/资产明细。"
        "仅超级管理员可访问。"
    ),
)
async def get_asset_overview(
        page: int = Query(default=1, ge=1, description="页码(从1开始)"),
        page_size: int = Query(default=20, ge=1, le=100, description="每页数量(1-100)"),
        search: Optional[str] = Query(default=None, description="按用户名/显示名/手机号模糊搜索"),
        role: Optional[str] = Query(default=None, description="按角色过滤(super_admin/admin/user)"),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminAssetOverviewResponse]:
    """查询资产总览

    Args:
        page: 页码
        page_size: 每页数量
        search: 模糊搜索
        role: 按角色筛选
    """
    result = await admin_service.get_asset_overview(
        page=page, page_size=page_size, search=search, role=role,
    )
    return Response.success(msg="获取资产总览成功", data=result)


# ==================== 孤儿资产(仅超管) ====================

@router.get(
    path="/assets/orphans",
    response_model=Response[AdminOrphanAssetsResponse],
    summary="孤儿资产报告",
    description="盘点属主已不存在的技能/Bot/MCP/A2A及绑定已删Bot的会话(只读,不删数据);仅超级管理员可操作",
)
async def list_orphan_assets(
        sample_limit: int = Query(default=20, ge=1, le=100, description="每类样例条数"),
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminOrphanAssetsResponse]:
    """列出无归属的孤儿资产

    Args:
        sample_limit: 每个分组返回的样例数量
    """
    result = await admin_service.get_orphan_assets(sample_limit)
    return Response.success(msg="获取孤儿资产报告成功", data=result)


@router.post(
    path="/assets/orphans/skills/archive",
    response_model=Response[AdminArchiveOrphanSkillsResponse],
    summary="归档孤儿技能",
    description="批量归档属主已不存在的个人技能(不删数据,可恢复);仅超级管理员可操作",
)
async def archive_orphan_skills(
        admin_service: AdminService = Depends(get_admin_service),
        current_user: User = Depends(require_super_admin),
) -> Response[AdminArchiveOrphanSkillsResponse]:
    """归档无归属的孤儿技能

    Args:
        admin_service: 管理端应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    result = await admin_service.archive_orphan_skills(operator_id=current_user.id)
    return Response.success(msg="归档孤儿技能完成", data=result)
