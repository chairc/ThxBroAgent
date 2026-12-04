#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""应用配置管理路由。

提供 LLM/Agent/Auth/MCP/A2A 配置的查询、更新与连通性测试接口。
"""
import logging
from typing import Optional, Dict

from fastapi import APIRouter, Depends, Body

from app.application.app_config.service import AppConfigService
from app.core.features import (
    CompletionGateMode,
    get_completion_gate_mode,
    is_background_completion_notify_enabled,
    is_delivery_evidence_enabled,
    is_delivery_evidence_pointer_enabled,
    is_discovery_guide_enabled,
    is_failure_approach_presets_enabled,
    is_failure_card_enabled,
    is_group_collab_visibility_enabled,
    is_ledger_signals_enabled,
    is_ledger_worker_view_enabled,
    is_parallel_dispatch_enabled,
    is_project_memory_enabled,
    is_queued_execution_enabled,
    is_quick_start_enabled,
    is_session_origin_labels_enabled,
    is_session_draft_enabled,
    is_session_input_trigger_enabled,
    is_task_ledger_enabled,
    is_task_notes_enabled,
    is_wait_reason_enabled,
)
from app.domain.app_config.models.app_config import LLMConfig, AgentConfig, MCPConfig, AuthConfig, LLMConnectionTestResult
from app.domain.identity.models.user import User
from app.application.errors.exceptions import BadRequestError
from app.application.admin.settings.email_service import EmailConfigurationService
from app.interfaces.http.dependencies import get_current_user, require_admin, require_super_admin
from app.interfaces.schemas.admin.app_config import (
    ListMCPServerResponse,
    ListA2AServerResponse,
    DerivedLLMConfigsResponse,
    DerivedLLMConfigUpdateRequest,
)
from app.interfaces.schemas.base import Response
from app.bootstrap.wiring.config import get_app_config_service, get_email_configuration_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/app-config", tags=["设置模块"])


@router.get(
    path="/llm",
    response_model=Response[LLMConfig],
    summary="获取LLM配置信息",
    description="包含LLM提供商的base_url、temperature、model_name、max_tokens"
)
async def get_llm_config(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[LLMConfig]:
    """读取主 LLM 配置

    Args:
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    llm_config = await app_config_service.get_llm_config()
    return Response.success(data=llm_config.model_dump(exclude={"api_key"}))


@router.post(
    path="/llm",
    response_model=Response[LLMConfig],
    summary="更新LLM配置信息",
    description="更新LLM配置信息，当api_key为空的时候表示不更新该字段"
)
async def update_llm_config(
        new_llm_config: LLMConfig,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[LLMConfig]:
    """更新主 LLM 配置

    Args:
        new_llm_config: LLM 配置更新请求
    """
    updated_llm_config = await app_config_service.update_llm_config(new_llm_config)
    return Response.success(
        msg="更新LLM信息配置成功",
        data=updated_llm_config.model_dump(exclude={"api_key"})
    )


@router.get(
    path="/llm/derived",
    response_model=Response[DerivedLLMConfigsResponse],
    summary="获取派生LLM配置(规划/视觉兜底/轻量快档)",
    description=(
        "planner/multimodal/fast为None时表示未配置: 规划回退主LLM,视觉兜底按主LLM能力自动派生,"
        "轻量快档回退planner→主LLM(分级路由退化,启动期有告警)"
    )
)
async def get_derived_llm_configs(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[DerivedLLMConfigsResponse]:
    """读取派生 LLM 档位配置

    Args:
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    derived = await app_config_service.get_derived_llm_configs()

    def _dump(cfg: Optional[LLMConfig]) -> Optional[Dict]:
        return cfg.model_dump(exclude={"api_key"}) if cfg else None

    return Response.success(data={
        "planner": _dump(derived["planner"]),
        "multimodal": _dump(derived["multimodal"]),
        "fast": _dump(derived["fast"]),
    })


@router.post(
    path="/llm/derived",
    response_model=Response[Optional[LLMConfig]],
    summary="更新派生LLM配置(规划/视觉兜底)",
    description="config传null表示清除该派生配置回退主LLM;api_key为空时沿用既有密钥或继承主LLM密钥"
)
async def update_derived_llm_config(
        request: DerivedLLMConfigUpdateRequest,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[LLMConfig]]:
    """更新派生 LLM 档位配置

    Args:
        request: 请求体
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    updated = await app_config_service.update_derived_llm_config(request.kind, request.config)
    return Response.success(
        msg="更新派生LLM配置成功",
        data=updated.model_dump(exclude={"api_key"}) if updated else None,
    )


@router.post(
    path="/llm/test",
    response_model=Response[LLMConnectionTestResult],
    summary="测试LLM配置连通性",
    description="使用传入配置发起最小探活调用,验证API Key/Base URL/模型可用性;api_key为空时自动使用已保存密钥,不写库"
)
async def test_llm_connection(
        llm_config: LLMConfig,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[LLMConnectionTestResult]:
    """测试 LLM 连接可用性

    Args:
        llm_config: 待测试的 LLM 配置
    """
    result = await app_config_service.test_llm_connection(llm_config)
    return Response.success(data=result)


@router.get(
    path="/agent",
    response_model=Response[AgentConfig],
    summary="获取Agent通用配置信息",
    description="包含最大迭代次数、最大重试次数、最大搜索结果数"
)
async def get_agent_config(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[AgentConfig]:
    """读取 Agent 通用配置

    Args:
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    agent_config = await app_config_service.get_agent_config()
    return Response.success(data=agent_config.model_dump())


@router.post(
    path="/agent",
    response_model=Response[AgentConfig],
    summary="更新Agent通用配置信息",
    description="更新Agent通用配置信息"
)
async def update_agent_config(
        new_agent_config: AgentConfig,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[AgentConfig]:
    """更新 Agent 通用配置

    Args:
        new_agent_config: Agent 配置更新请求
    """
    updated_agent_config = await app_config_service.update_agent_config(new_agent_config)
    return Response.success(
        msg="更新Agent信息配置成功",
        data=updated_agent_config.model_dump()
    )


@router.get(
    path="/auth",
    response_model=Response[AuthConfig],
    summary="获取登录方式配置",
    description="返回统一身份认证(SSO)与手机号密码登录的启用状态",
)
async def get_auth_config(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[AuthConfig]:
    """读取认证配置

    Args:
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    auth_config = await app_config_service.get_auth_config()
    return Response.success(data=auth_config.model_dump())


@router.post(
    path="/auth",
    response_model=Response[AuthConfig],
    summary="更新登录方式配置",
    description="超级管理员启用/关闭某种登录方式,至少需保留一种",
)
async def update_auth_config(
        new_auth_config: AuthConfig,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        email_config_service: EmailConfigurationService = Depends(get_email_configuration_service),
        _super_admin: User = Depends(require_super_admin),
) -> Response[AuthConfig]:
    """更新认证配置

    Args:
        new_auth_config: 认证配置更新请求
    """
    if new_auth_config.registration_enabled:
        if new_auth_config.phone_registration_enabled:
            raise BadRequestError("Phone registration is unavailable until an SMS provider is configured")
        if new_auth_config.email_registration_enabled:
            email_settings = await email_config_service.get_config()
            if not email_settings.get("has_password"):
                raise BadRequestError("Email registration is unavailable until SMTP is configured")
        if (
            new_auth_config.third_party_registration_enabled
            and new_auth_config.third_party_contact_requirement != "none"
        ):
            raise BadRequestError(
                "Third-party contact verification is unavailable until registration verification is configured"
            )
    updated = await app_config_service.update_auth_config(new_auth_config)
    return Response.success(msg="更新登录方式配置成功", data=updated.model_dump())


@router.get(
    path="/mcp-servers",
    response_model=Response[ListMCPServerResponse],
    summary="获取MCP服务器工具列表",
    description="获取当前系统的MCP服务器列表，包含MCP服务名字、工具列表、启用状态等",
)
async def get_mcp_servers(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[ListMCPServerResponse]:
    """读取 MCP 服务配置

    Args:
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    mcp_servers = await app_config_service.get_mcp_servers()
    return Response.success(
        msg="获取mcp服务器列表成功",
        data=ListMCPServerResponse(mcp_servers=mcp_servers)
    )


@router.post(
    path="/mcp-servers",
    response_model=Response[Optional[Dict]],
    summary="新增MCP服务配置，支持传递一个或者多个配置",
    description="传递MCP配置信息为系统新增MCP工具",
)
async def create_mcp_servers(
        mcp_config: MCPConfig,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """新增 MCP 服务配置

    Args:
        mcp_config: MCP 配置
    """
    await app_config_service.update_and_create_mcp_servers(mcp_config)
    return Response.success(msg="新增MCP服务配置成功")


@router.post(
    path="/mcp-servers/{server_name}/delete",
    response_model=Response[Optional[Dict]],
    summary="删除MCP服务配置",
    description="根据传递的MCP服务名字删除指定的MCP服务",
)
async def delete_mcp_server(
        server_name: str,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """删除 MCP 服务配置

    Args:
        server_name: MCP 服务名
    """
    await app_config_service.delete_mcp_server(server_name)
    return Response.success(msg="删除MCP服务配置成功")


@router.post(
    path="/mcp-servers/{server_name}/enabled",
    response_model=Response[Optional[Dict]],
    summary="更新MCP服务的启用状态",
    description="根据传递的server_name+enabled更新指定MCP服务的启用状态",
)
async def set_mcp_server_enabled(
        server_name: str,
        enabled: bool = Body(..., embed=True),
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """启用或停用 MCP 服务

    Args:
        server_name: MCP 服务名
        enabled: 是否启用
    """
    await app_config_service.set_mcp_server_enabled(server_name, enabled)
    return Response.success(msg="更新MCP服务启用状态成功")


@router.get(
    path="/a2a-servers",
    response_model=Response[ListA2AServerResponse],
    summary="获取a2a服务器列表",
    description="获取系统已配置的a2a服务列表",
)
async def get_a2a_servers(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[ListA2AServerResponse]:
    """读取 A2A 服务配置

    Args:
        app_config_service: 接口参数
        _admin: 当前管理员用户（依赖注入）
    """
    a2a_servers = await app_config_service.get_a2a_servers()
    return Response.success(
        msg="获取a2a服务列表成功",
        data=ListA2AServerResponse(a2a_servers=a2a_servers)
    )


@router.post(
    path="/a2a-servers",
    response_model=Response[Optional[Dict]],
    summary="新增a2a服务器",
    description="为系统新增a2a服务器",
)
async def create_a2a_server(
        base_url: str = Body(..., embed=True),
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """新增 A2A 服务配置

    Args:
        base_url: A2A 服务地址
    """
    await app_config_service.create_a2a_server(base_url)
    return Response.success(msg="新增A2A服务配置成功")


@router.post(
    path="/a2a-servers/{a2a_id}/delete",
    response_model=Response[Optional[Dict]],
    summary="删除a2a服务器",
    description="根据A2A服务id标识删除指定的A2A服务"
)
async def delete_a2a_server(
        a2a_id: str,
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """删除 A2A 服务配置

    Args:
        a2a_id: A2A 服务 ID
    """
    await app_config_service.delete_a2a_server(a2a_id)
    return Response.success(msg="删除a2a服务器成功")


@router.post(
    path="/a2a-servers/{a2a_id}/enabled",
    response_model=Response[Optional[Dict]],
    summary="更新A2A服务的启用状态",
    description="启动or禁用A2A服务的状态",
)
async def set_a2a_server_enabled(
        a2a_id: str,
        enabled: bool = Body(..., embed=True),
        app_config_service: AppConfigService = Depends(get_app_config_service),
        _admin: User = Depends(require_admin),
) -> Response[Optional[Dict]]:
    """启用或停用 A2A 服务

    Args:
        a2a_id: A2A 服务 ID
        enabled: 是否启用
    """
    await app_config_service.set_a2a_server_enabled(a2a_id, enabled)
    return Response.success(msg="更新a2a服务器启用状态成功")


@router.get(
    path="/features",
    response_model=Response[Dict],
    summary="获取前端功能开关(只读)",
    description=(
        "U1-U8 交互单元的独立开关快照: 仅布尔与枚举, 不含密钥/上限等敏感配置。"
        "前端启动时拉取一次并缓存; 拉取失败静默回落全 false(等价现状)。"
    ),
)
async def get_ui_features(
        _user: User = Depends(get_current_user),
) -> Response[Dict]:
    """读取前端可用的功能开关

    Args:
        _user: 当前登录用户（依赖注入）
    """
    return Response.success(data={
        "failure_card": is_failure_card_enabled(),
        # P1-3: 失败后的结构化"换路子"分支
        "failure_approach_presets": is_failure_approach_presets_enabled(),
        "wait_reason": is_wait_reason_enabled(),
        "completion_gate": get_completion_gate_mode() is CompletionGateMode.WARN,
        "task_notes": is_task_notes_enabled(),
        "discovery_guide": is_discovery_guide_enabled(),
        "group_collab_visibility": is_group_collab_visibility_enabled(),
        # 助理层(P0): 任务账本 / 并行派活 / 交付凭据
        "task_ledger": is_task_ledger_enabled(),
        "parallel_dispatch": is_parallel_dispatch_enabled(),
        "delivery_evidence": is_delivery_evidence_enabled(),
        # P1-1: 交付凭据从计数展开到证据指针
        "delivery_evidence_pointer": is_delivery_evidence_pointer_enabled(),
        # P1-1: 项目级记忆(记忆作用域按当前会话项目过滤)
        "project_memory": is_project_memory_enabled(),
        # P1-2: 账本父子视图(父任务收敛其 Worker 子任务)
        "ledger_worker_view": is_ledger_worker_view_enabled(),
        # P0 增强: 账本展示等待原因与失败摘要
        "ledger_signals": is_ledger_signals_enabled(),
        # P1-3: 同会话排队执行(关闭时前端零入口、零请求)
        "queued_execution": is_queued_execution_enabled(),
        # 触发与反馈面: 运行中输入收敛 / 会话草稿 / 后台完成回报
        "session_input_trigger": is_session_input_trigger_enabled(),
        "session_draft": is_session_draft_enabled(),
        "background_completion_notify": is_background_completion_notify_enabled(),
        # P1-4: 首页"一动手就开始"(本机作用域折叠为高级行)
        "quick_start": is_quick_start_enabled(),
        # P1-2: 账本线索来源统一标签
        "session_origin_labels": is_session_origin_labels_enabled(),
        # U7: 仅暴露默认值枚举, 实际生效值由 Bot 版本配置决定
        "tool_loading_default": "full",
    })
