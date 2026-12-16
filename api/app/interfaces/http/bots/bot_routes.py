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

"""Bot 注册表路由（U1 只读目录 / U2 1v1 会话 / U3 管理面）

开关语义：
- `BOT_REGISTRY_MODE=off`：所有接口 404（与 U1 一致，不暴露半成品能力）；
- `BOT_REGISTRY_MODE=shadow`：读接口可用，写接口 403（影子模式不落库）；
- `BOT_REGISTRY_MODE=on`：读写均可用。
管理面不受 `BOT_RUNTIME_MODE` 控制（配置管理与执行开关解耦）。
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.application.a2a.service import A2AInboundService
from app.application.app_config.service import AppConfigService
from app.application.bots.group.service import BotGroupService
from app.application.bots.management.service import BotManagementService
from app.application.bots.registry.service import BotRegistryService
from app.application.bots.runtime.service import BotRuntimeService
from app.core.features import (
    get_bot_registry_mode,
    is_bot_registry_enabled,
    is_bot_runtime_enabled,
)
from app.domain.a2a.models.a2a_inbound import A2AInboundScheme
from app.domain.identity.models.user import User
from app.interfaces.schemas.base import Response, as_utc
from app.interfaces.schemas.bots.bot import (
    BotAclGrantItem,
    BotAclGrantRequest,
    BotAclListResponse,
    BotActiveVersionRequest,
    BotCreateRequest,
    BotGroupCreateRequest,
    BotGroupMemberAddRequest,
    BotGroupMemberItem,
    BotGroupSessionResponse,
    BotInboundClientCreateRequest,
    BotInboundClientIssuedResponse,
    BotInboundClientItem,
    BotInboundClientListResponse,
    BotItem,
    BotListResponse,
    BotRuntimeDefaultsResponse,
    BotSessionResponse,
    BotStatusRequest,
    BotUpdateRequest,
    BotVersionCreateRequest,
    BotVersionItem,
    BotVersionListResponse,
    BotVersionUpdateRequest,
    ShadowDiffItemResponse,
    ShadowDiffResponse,
)
from app.bootstrap.wiring.a2a import get_a2a_inbound_service
from app.bootstrap.wiring.bots import get_bot_group_service, get_bot_management_service, get_bot_registry_service, get_bot_runtime_service
from app.bootstrap.wiring.config import get_app_config_service
from app.interfaces.http.dependencies import get_current_user
from app.core.config import get_settings

router = APIRouter(prefix="/bots", tags=["Bot注册表"])

BotScope = Literal["usable", "mine", "public", "managed", "all"]


def require_bot_registry_enabled() -> None:
    """功能开关守卫：关闭时按不存在处理，避免暴露半成品接口"""
    if not is_bot_registry_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The Bot registry is not enabled",
        )


def require_bot_registry_writable() -> None:
    """写操作守卫：off=404（接口不存在），shadow=403（影子模式禁止写）"""
    mode = get_bot_registry_mode()
    if mode.value == "off":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The Bot registry is not enabled",
        )
    if mode.value != "on":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The Bot registry is in shadow mode, write operations are not allowed",
        )


def require_bot_runtime_enabled() -> None:
    """U2 运行时开关守卫：关闭时 Bot 会话接口按不存在处理"""
    if not is_bot_runtime_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The Bot runtime is not enabled",
        )


@router.get(
    path="/config/runtime-defaults",
    response_model=Response[BotRuntimeDefaultsResponse],
    summary="获取 Bot 版本配置的全局默认值",
    description=(
        "版本编辑页继承回显的数据源：Bot 版本未覆盖的 budget/approval 键"
        "继承此处部署级默认值（budget=Settings，approval=AgentConfig）"
    ),
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def get_bot_runtime_defaults(
        current_user: User = Depends(get_current_user),
        app_config_service: AppConfigService = Depends(get_app_config_service),
) -> Response[BotRuntimeDefaultsResponse]:
    """获取机器人运行时默认值

    Args:
        current_user: 当前用户
        app_config_service: app 配置服务
    """
    settings = get_settings()
    agent_config = await app_config_service.get_agent_config()
    budget = {
        "enabled": bool(settings.bot_budget_enabled),
        "mode": str(settings.bot_budget_mode),
        "canary_percent": int(settings.bot_budget_enforce_ratio),
        "soft_ratio": float(settings.bot_budget_soft_ratio),
        "per_turn": {
            "tokens": int(settings.bot_budget_turn_tokens),
            "cost": float(settings.bot_budget_turn_cost),
        },
        "session": {
            "tokens": int(settings.bot_budget_session_tokens),
            "cost": float(settings.bot_budget_session_cost),
        },
        "input_price_per_1k": float(settings.bot_budget_input_price_per_1k),
        "output_price_per_1k": float(settings.bot_budget_output_price_per_1k),
    }
    approval = {
        "mode": agent_config.tool_approval_mode,
        "canary_percent": int(agent_config.tool_approval_enforce_ratio),
        "enforce_tools": list(agent_config.tool_approval_enforce_tools),
    }
    return Response.success(
        msg="获取 Bot 配置全局默认值成功",
        data=BotRuntimeDefaultsResponse(budget=budget, approval=approval),
    )


@router.get(
    path="/shadow-diff",
    response_model=Response[ShadowDiffResponse],
    summary="legacy Bot 影子差异报告",
    description="管理员对比 legacy 回填结果与现有 A2A 配置的等价性",
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def get_shadow_diff(
        service: BotRegistryService = Depends(get_bot_registry_service),
) -> Response[ShadowDiffResponse]:
    """获取影子差异

    Args:
        service: 服务对象
    """
    report = await service.shadow_diff()
    data = ShadowDiffResponse(
        total_a2a_servers=report.total_a2a_servers,
        total_legacy_bots=report.total_legacy_bots,
        equivalent=report.equivalent,
        diff_count=report.diff_count,
        items=[
            ShadowDiffItemResponse(
                a2a_server_id=item.a2a_server_id,
                bot_id=item.bot_id,
                field=item.field,
                expected=item.expected,
                actual=item.actual,
            )
            for item in report.items
        ],
        missing_bot_a2a_server_ids=report.missing_bot_a2a_server_ids,
        orphan_bot_ids=report.orphan_bot_ids,
    )
    return Response.success(msg="影子差异报告生成成功", data=data)


@router.get(
    path="",
    response_model=Response[BotListResponse],
    summary="获取 Bot 目录",
    description="按 owner/ACL/公开可见性过滤；scope=all 仅管理员可用",
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def list_bots(
        scope: BotScope = "usable",
        include_archived: bool = False,
        current_user: User = Depends(get_current_user),
        service: BotRegistryService = Depends(get_bot_registry_service),
) -> Response[BotListResponse]:
    """列出机器人

    Args:
        scope: 范围
        include_archived: 是否包含已归档
        current_user: 当前用户
        service: 服务对象
    """
    bots = await service.list_bots(
        current_user, scope=scope, include_archived=include_archived,
    )
    items = [BotItem.model_validate(bot.model_dump()) for bot in bots]
    return Response.success(
        msg="获取 Bot 目录成功",
        data=BotListResponse(bots=items, total=len(items)),
    )


@router.get(
    path="/{bot_id}",
    response_model=Response[BotItem],
    summary="获取 Bot 详情",
    description="不可见返回 403，不存在返回 404",
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def get_bot(
        bot_id: str,
        current_user: User = Depends(get_current_user),
        service: BotRegistryService = Depends(get_bot_registry_service),
) -> Response[BotItem]:
    """获取机器人

    Args:
        bot_id: 机器人 ID
        current_user: 当前用户
        service: 服务对象
    """
    bot = await service.get_bot(current_user, bot_id)
    return Response.success(
        msg="获取 Bot 详情成功",
        data=BotItem.model_validate(bot.model_dump()),
    )


@router.post(
    path="/{bot_id}/sessions",
    response_model=Response[BotSessionResponse],
    summary="创建 Bot 1v1 会话",
    description="在创建瞬间固定 Bot 版本；需要 BOT_RUNTIME_MODE=on",
    dependencies=[Depends(require_bot_runtime_enabled)],
)
async def create_bot_session(
        bot_id: str,
        current_user: User = Depends(get_current_user),
        service: BotRuntimeService = Depends(get_bot_runtime_service),
) -> Response[BotSessionResponse]:
    """创建机器人会话

    Args:
        bot_id: 机器人 ID
        current_user: 当前用户
        service: 服务对象
    """
    session = await service.create_single_session(current_user, bot_id)
    return Response.success(
        msg="创建 Bot 会话成功",
        data=BotSessionResponse(
            session_id=session.id,
            bot_id=session.bot_id or "",
            bot_version_id=session.bot_version_id or "",
            bot_mode=session.bot_mode or "single",
        ),
    )


# ==================== U4 群聊 ====================


def _to_group_member(member) -> BotGroupMemberItem:
    """群成员视图 -> 接口模型"""
    return BotGroupMemberItem(
        bot_id=member.bot_id,
        slug=member.slug,
        name=member.name,
        avatar_url=member.avatar_url,
        bot_version_id=member.bot_version_id,
        role=member.role,
        member_status=member.member_status,
        bot_status=member.bot_status,
    )


def _to_group_response(session, members) -> BotGroupSessionResponse:
    """群会话 + 成员 -> 接口模型"""
    coordinator = next(
        (member.bot_id for member in members if member.role == "coordinator"),
        session.bot_id or "",
    )
    return BotGroupSessionResponse(
        session_id=session.id,
        title=session.title or "",
        bot_mode=session.bot_mode or "group",
        coordinator_bot_id=coordinator,
        members=[_to_group_member(member) for member in members],
    )


@router.post(
    path="/groups",
    response_model=Response[BotGroupSessionResponse],
    summary="创建群聊会话",
    description="至少 2 个本地 Bot；版本在创建瞬间固定；需要 BOT_RUNTIME_MODE=on",
    dependencies=[Depends(require_bot_runtime_enabled)],
)
async def create_bot_group(
        payload: BotGroupCreateRequest,
        current_user: User = Depends(get_current_user),
        service: BotGroupService = Depends(get_bot_group_service),
) -> Response[BotGroupSessionResponse]:
    """创建机器人群组

    Args:
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    session = await service.create_group(
        current_user,
        member_bot_ids=payload.member_bot_ids,
        coordinator_bot_id=payload.coordinator_bot_id,
        title=payload.title,
    )
    _, members = await service.get_group(current_user, session.id)
    return Response.success(
        msg="创建群聊成功", data=_to_group_response(session, members),
    )


@router.get(
    path="/groups/{session_id}",
    response_model=Response[BotGroupSessionResponse],
    summary="获取群聊详情与成员",
    dependencies=[Depends(require_bot_runtime_enabled)],
)
async def get_bot_group(
        session_id: str,
        current_user: User = Depends(get_current_user),
        service: BotGroupService = Depends(get_bot_group_service),
) -> Response[BotGroupSessionResponse]:
    """获取机器人群组

    Args:
        session_id: 会话 ID
        current_user: 当前用户
        service: 服务对象
    """
    session, members = await service.get_group(current_user, session_id)
    return Response.success(
        msg="获取群聊成功", data=_to_group_response(session, members),
    )


@router.post(
    path="/groups/{session_id}/members",
    response_model=Response[BotGroupSessionResponse],
    summary="新增群成员",
    description="幂等；Bot 需为已启用的本地 Bot 且有 use 权限",
    dependencies=[Depends(require_bot_runtime_enabled)],
)
async def add_bot_group_member(
        session_id: str,
        payload: BotGroupMemberAddRequest,
        current_user: User = Depends(get_current_user),
        service: BotGroupService = Depends(get_bot_group_service),
) -> Response[BotGroupSessionResponse]:
    """添加机器人群组成员

    Args:
        session_id: 会话 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    await service.add_member(current_user, session_id, payload.bot_id)
    session, members = await service.get_group(current_user, session_id)
    return Response.success(
        msg="新增群成员成功", data=_to_group_response(session, members),
    )


@router.delete(
    path="/groups/{session_id}/members/{bot_id}",
    response_model=Response[BotGroupSessionResponse],
    summary="移除群成员",
    description="协调者不可移除；至少保留 1 个成员",
    dependencies=[Depends(require_bot_runtime_enabled)],
)
async def remove_bot_group_member(
        session_id: str,
        bot_id: str,
        current_user: User = Depends(get_current_user),
        service: BotGroupService = Depends(get_bot_group_service),
) -> Response[BotGroupSessionResponse]:
    """移除机器人群组成员

    Args:
        session_id: 会话 ID
        bot_id: 机器人 ID
        current_user: 当前用户
        service: 服务对象
    """
    await service.remove_member(current_user, session_id, bot_id)
    session, members = await service.get_group(current_user, session_id)
    return Response.success(
        msg="移除群成员成功", data=_to_group_response(session, members),
    )


# ==================== U5 入站凭证 ====================


def _to_inbound_client_item(client) -> BotInboundClientItem:
    """凭证视图（永不包含明文/哈希）"""
    return BotInboundClientItem(
        id=client.id,
        bot_id=client.bot_id,
        name=client.name,
        scheme=client.scheme.value,
        key_id=client.key_id,
        status=client.status.value,
        created_by=client.created_by,
        created_at=as_utc(client.created_at),
        revoked_at=as_utc(client.revoked_at),
        last_used_at=as_utc(client.last_used_at),
    )


@router.post(
    path="/{bot_id}/inbound-clients",
    response_model=Response[BotInboundClientIssuedResponse],
    summary="下发入站凭证",
    description="三选一：bearer/api_key/hmac；仅存哈希，明文只在本次响应返回",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def issue_inbound_client(
        bot_id: str,
        payload: BotInboundClientCreateRequest,
        current_user: User = Depends(get_current_user),
        service: "A2AInboundService" = Depends(get_a2a_inbound_service),
) -> Response[BotInboundClientIssuedResponse]:
    """签发入站客户端

    Args:
        bot_id: 机器人 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    client, secret = await service.issue_client(
        current_user, bot_id, payload.name, A2AInboundScheme(payload.scheme),
    )
    item = _to_inbound_client_item(client)
    return Response.success(
        msg="下发入站凭证成功",
        data=BotInboundClientIssuedResponse(**item.model_dump(), secret=secret),
    )


@router.get(
    path="/{bot_id}/inbound-clients",
    response_model=Response[BotInboundClientListResponse],
    summary="列出入站凭证",
    description="只返回公开 key_id 与状态，不返回哈希/明文",
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def list_inbound_clients(
        bot_id: str,
        current_user: User = Depends(get_current_user),
        service: "A2AInboundService" = Depends(get_a2a_inbound_service),
) -> Response[BotInboundClientListResponse]:
    """列出入站客户端

    Args:
        bot_id: 机器人 ID
        current_user: 当前用户
        service: 服务对象
    """
    clients = await service.list_clients(current_user, bot_id)
    items = [_to_inbound_client_item(client) for client in clients]
    return Response.success(
        msg="获取入站凭证列表成功",
        data=BotInboundClientListResponse(clients=items, total=len(items)),
    )


@router.delete(
    path="/{bot_id}/inbound-clients/{client_id}",
    response_model=Response[dict],
    summary="吊销入站凭证",
    description="吊销后该凭证的入站请求立即被拒绝",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def revoke_inbound_client(
        bot_id: str,
        client_id: str,
        current_user: User = Depends(get_current_user),
        service: "A2AInboundService" = Depends(get_a2a_inbound_service),
) -> Response[dict]:
    """吊销入站客户端

    Args:
        bot_id: 机器人 ID
        client_id: 客户端 ID
        current_user: 当前用户
        service: 服务对象
    """
    await service.revoke_client(current_user, bot_id, client_id)
    return Response.success(msg="吊销入站凭证成功", data={"revoked": True})


# ==================== U3 管理面 ====================


def _to_version_item(version) -> BotVersionItem:
    """版本快照 -> 接口模型"""
    return BotVersionItem(
        id=version.id,
        bot_id=version.bot_id,
        version_no=version.version_no,
        status=version.status,
        config=version.config,
        card_json=version.card_json,
        rollout_percent=version.rollout_percent,
        created_by=version.created_by,
        published_by=version.published_by,
        published_at=version.published_at,
        created_at=version.created_at,
    )


@router.post(
    path="",
    response_model=Response[BotItem],
    summary="创建 Bot",
    description="创建本地 Bot 并生成 v1 草稿版本；需要 BOT_REGISTRY_MODE=on",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def create_bot(
        payload: BotCreateRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotItem]:
    """创建机器人

    Args:
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    bot = await service.create_bot(
        current_user,
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        avatar_url=payload.avatar_url,
        visibility=payload.visibility,
        capabilities=payload.capabilities,
        metadata=payload.metadata,
        config=payload.config,
    )
    return Response.success(
        msg="创建 Bot 成功", data=BotItem.model_validate(bot.model_dump()),
    )


@router.put(
    path="/{bot_id}",
    response_model=Response[BotItem],
    summary="编辑 Bot",
    description="仅 owner / ACL manage / 管理员可操作",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def update_bot(
        bot_id: str,
        payload: BotUpdateRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotItem]:
    """更新机器人

    Args:
        bot_id: 机器人 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    bot = await service.update_bot(
        current_user,
        bot_id,
        name=payload.name,
        description=payload.description,
        avatar_url=payload.avatar_url,
        visibility=payload.visibility,
        capabilities=payload.capabilities,
        metadata=payload.metadata,
    )
    return Response.success(
        msg="更新 Bot 成功", data=BotItem.model_validate(bot.model_dump()),
    )


@router.put(
    path="/{bot_id}/status",
    response_model=Response[BotItem],
    summary="启停/归档 Bot",
    description="启用前要求存在已发布版本",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def set_bot_status(
        bot_id: str,
        payload: BotStatusRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotItem]:
    """设置机器人状态

    Args:
        bot_id: 机器人 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    bot = await service.set_status(current_user, bot_id, payload.status)
    return Response.success(
        msg="更新 Bot 状态成功", data=BotItem.model_validate(bot.model_dump()),
    )


@router.get(
    path="/{bot_id}/versions",
    response_model=Response[BotVersionListResponse],
    summary="获取 Bot 版本列表",
    description="版本号倒序；需要可见权限",
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def list_bot_versions(
        bot_id: str,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotVersionListResponse]:
    """列出机器人版本

    Args:
        bot_id: 机器人 ID
        current_user: 当前用户
        service: 服务对象
    """
    versions = await service.list_versions(current_user, bot_id)
    items = [_to_version_item(version) for version in versions]
    return Response.success(
        msg="获取 Bot 版本列表成功",
        data=BotVersionListResponse(versions=items, total=len(items)),
    )


@router.post(
    path="/{bot_id}/versions",
    response_model=Response[BotVersionItem],
    summary="创建草稿版本",
    description="version_no 由服务端行锁分配，不重复",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def create_bot_version(
        bot_id: str,
        payload: BotVersionCreateRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotVersionItem]:
    """创建机器人版本

    Args:
        bot_id: 机器人 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    version = await service.create_version(
        current_user, bot_id,
        config=payload.config, card_json=payload.card_json,
    )
    return Response.success(
        msg="创建草稿版本成功", data=_to_version_item(version),
    )


@router.put(
    path="/{bot_id}/versions/{version_id}",
    response_model=Response[BotVersionItem],
    summary="修改草稿版本",
    description="已发布版本不可修改（显式 400）",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def update_bot_version(
        bot_id: str,
        version_id: str,
        payload: BotVersionUpdateRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotVersionItem]:
    """更新机器人版本

    Args:
        bot_id: 机器人 ID
        version_id: 版本 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    version = await service.update_version(
        current_user, bot_id, version_id,
        config=payload.config, card_json=payload.card_json,
    )
    return Response.success(
        msg="更新草稿版本成功", data=_to_version_item(version),
    )


@router.post(
    path="/{bot_id}/versions/{version_id}/publish",
    response_model=Response[BotVersionItem],
    summary="发布版本",
    description="发布后版本不可变，并设为 active",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def publish_bot_version(
        bot_id: str,
        version_id: str,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotVersionItem]:
    """发布机器人版本

    Args:
        bot_id: 机器人 ID
        version_id: 版本 ID
        current_user: 当前用户
        service: 服务对象
    """
    version = await service.publish_version(current_user, bot_id, version_id)
    return Response.success(
        msg="发布 Bot 版本成功", data=_to_version_item(version),
    )


@router.post(
    path="/{bot_id}/active-version",
    response_model=Response[BotItem],
    summary="切换 active 版本",
    description="只能切换到已发布版本",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def switch_active_version(
        bot_id: str,
        payload: BotActiveVersionRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotItem]:
    """切换活跃版本

    Args:
        bot_id: 机器人 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    bot = await service.switch_active_version(
        current_user, bot_id, payload.version_id,
    )
    return Response.success(
        msg="切换 active 版本成功", data=BotItem.model_validate(bot.model_dump()),
    )


@router.get(
    path="/{bot_id}/acl",
    response_model=Response[BotAclListResponse],
    summary="获取 ACL 授权列表",
    description="需要管理权限",
    dependencies=[Depends(require_bot_registry_enabled)],
)
async def list_bot_acl(
        bot_id: str,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotAclListResponse]:
    """列出机器人访问控制

    Args:
        bot_id: 机器人 ID
        current_user: 当前用户
        service: 服务对象
    """
    grants = await service.list_grants(current_user, bot_id)
    items = [BotAclGrantItem(**grant) for grant in grants]
    return Response.success(
        msg="获取 ACL 授权成功",
        data=BotAclListResponse(grants=items, total=len(items)),
    )


@router.post(
    path="/{bot_id}/acl",
    response_model=Response[BotAclListResponse],
    summary="新增 ACL 授权",
    description="幂等；permission 支持 view/use/manage，manage 不含 use",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def grant_bot_acl(
        bot_id: str,
        payload: BotAclGrantRequest,
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotAclListResponse]:
    """授予机器人访问控制

    Args:
        bot_id: 机器人 ID
        payload: 载荷数据
        current_user: 当前用户
        service: 服务对象
    """
    await service.grant(
        current_user, bot_id,
        subject_type=payload.subject_type,
        subject_id=payload.subject_id,
        permission=payload.permission,
    )
    grants = await service.list_grants(current_user, bot_id)
    items = [BotAclGrantItem(**grant) for grant in grants]
    return Response.success(
        msg="授权成功",
        data=BotAclListResponse(grants=items, total=len(items)),
    )


@router.delete(
    path="/{bot_id}/acl",
    response_model=Response[BotAclListResponse],
    summary="撤销 ACL 授权",
    description="按 (subject_type, subject_id, permission) 精确撤销",
    dependencies=[Depends(require_bot_registry_writable)],
)
async def revoke_bot_acl(
        bot_id: str,
        subject_type: str = Query(..., description="user/role"),
        subject_id: str = Query(..., description="用户 ID 或角色名"),
        permission: str = Query(..., description="view/use/manage"),
        current_user: User = Depends(get_current_user),
        service: BotManagementService = Depends(get_bot_management_service),
) -> Response[BotAclListResponse]:
    """吊销机器人访问控制

    Args:
        bot_id: 机器人 ID
        subject_type: 主体类型
        subject_id: 主体 ID
        permission: 权限
        current_user: 当前用户
        service: 服务对象
    """
    await service.revoke(
        current_user, bot_id,
        subject_type=subject_type,
        subject_id=subject_id,
        permission=permission,
    )
    grants = await service.list_grants(current_user, bot_id)
    items = [BotAclGrantItem(**grant) for grant in grants]
    return Response.success(
        msg="撤销授权成功",
        data=BotAclListResponse(grants=items, total=len(items)),
    )