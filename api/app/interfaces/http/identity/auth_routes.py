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

"""认证路由 - SSO回调/登出/刷新令牌/获取当前用户/SSO配置"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from app.application.app_config.service import AppConfigService
from app.application.admin.settings.email_service import EmailConfigurationService
from app.application.identity.access.service import OrganizationAccess, UserAccess, UserAccessService
from app.application.identity.registration.service import RegistrationService
from app.application.identity.oidc.service import OidcLoginService
from app.application.identity.third_party.service import ThirdPartyLoginService
from app.application.identity.user.service import UserService
from app.bootstrap.wiring.config import get_app_config_service
from app.bootstrap.wiring.config import get_email_configuration_service
from app.bootstrap.wiring.identity import (
    get_oidc_login_service,
    get_third_party_login_service,
    get_user_access_service,
    get_user_service,
    get_registration_service,
)
from app.core.i18n import localize_message
from app.core.security import get_current_user_id
from app.interfaces.http.dependencies import get_request_locale
from app.interfaces.schemas import Response
from app.interfaces.schemas.identity.auth import (
    SSOCallbackRequest, SSOLoginResponse,
    PasswordLoginRequest,
    RegistrationMethod, RegistrationMethodsResponse,
    RegistrationChallengeRequest, RegistrationChallengeResponse,
    RegistrationRequest, EmailLoginRequest,
    RefreshTokenRequest, RefreshTokenResponse,
    SSOConfigResponse, UserResponse,
    SetActiveOrganizationRequest, UserAccessResponse,
    UserOrganizationAccessResponse, UserOrganizationRoleResponse,
)
from app.interfaces.schemas.identity.third_party import (
    LoginMethodsResponse,
    ThirdPartyProviderItem,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["认证模块"])


@router.get(
    path="/registration-methods",
    response_model=Response[RegistrationMethodsResponse],
    summary="获取可用注册方式",
    description="公开读取当前可用的注册渠道，不返回通知服务凭据或联系方式",
)
async def get_registration_methods(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        third_party_service: ThirdPartyLoginService = Depends(get_third_party_login_service),
        email_config_service: EmailConfigurationService = Depends(get_email_configuration_service),
) -> Response[RegistrationMethodsResponse]:
    """返回当前配置且通知能力可用的匿名注册渠道"""
    auth_config = await app_config_service.get_auth_config()
    methods: list[RegistrationMethod] = []
    email_settings = (
        await email_config_service.get_config() if auth_config.registration_enabled else {}
    )

    if auth_config.registration_enabled:
        if auth_config.email_registration_enabled and email_settings.get("has_password"):
            methods.append(RegistrationMethod(code="email", display_name="Email"))
        third_party_available = await third_party_service.is_user_side_enabled()
        contact_requirement = auth_config.third_party_contact_requirement
        required_channels_ready = (
            contact_requirement == "none"
            or (
                contact_requirement in ("email", "phone_or_email")
                and bool(email_settings.get("has_password"))
            )
        )
        if auth_config.third_party_registration_enabled and third_party_available and required_channels_ready:
            methods.append(RegistrationMethod(code="third_party", display_name="Third-party"))

    result = RegistrationMethodsResponse(
        enabled=bool(methods),
        methods=methods,
        third_party_contact_requirement=auth_config.third_party_contact_requirement,
    )
    return Response.success(msg="获取注册方式成功", data=result)


@router.post(
    path="/registration/challenges",
    response_model=Response[RegistrationChallengeResponse],
    summary="发送注册验证码",
)
async def request_registration_challenge(
        request: RegistrationChallengeRequest,
        service: RegistrationService = Depends(get_registration_service),
) -> Response[RegistrationChallengeResponse]:
    """请求电子邮件验证码进行注册"""
    result = await service.request_challenge(request.channel, request.address)
    return Response.success(
        msg="If the channel is available, a verification code will be sent",
        data=RegistrationChallengeResponse.model_validate(result),
    )


@router.post(
    path="/register",
    response_model=Response[SSOLoginResponse],
    summary="完成邮箱注册",
)
async def register(
        request: RegistrationRequest,
        service: RegistrationService = Depends(get_registration_service),
) -> Response[SSOLoginResponse]:
    """Create an ordinary user only after a one-time email challenge succeeds."""
    user, access_token, refresh_token = await service.register(
        request.challenge_id,
        request.address,
        request.verification_code,
        request.username,
        request.password,
        request.phone,
    )
    return Response.success(msg="Registration completed", data=SSOLoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user_id=user.id,
        username=user.username,
        role=user.role.value,
        display_name=user.display_name,
        avatar=user.avatar,
    ))


@router.post(
    path="/email-login",
    response_model=Response[SSOLoginResponse],
    summary="邮箱密码登录",
)
async def email_login(
        request: EmailLoginRequest,
        service: RegistrationService = Depends(get_registration_service),
) -> Response[SSOLoginResponse]:
    """Sign in using a verified email contact and password."""
    user, access_token, refresh_token = await service.email_login(request.email, request.password)
    return Response.success(msg="Sign-in succeeded", data=SSOLoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user_id=user.id,
        username=user.username,
        role=user.role.value,
        display_name=user.display_name,
        avatar=user.avatar,
    ))


@router.get(
    path="/login-methods",
    response_model=Response[LoginMethodsResponse],
    response_model_exclude_none=True,
    summary="获取可用登录方式",
    description="登录页免鉴权获取当前启用的登录方式(统一身份认证/手机号密码/邮箱/第三方),供登录页渲染",
)
async def get_login_methods(
        app_config_service: AppConfigService = Depends(get_app_config_service),
        third_party_service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[LoginMethodsResponse]:
    """获取当前启用的登录方式

    Args:
        app_config_service: app 配置服务
        third_party_service: 第三方登录服务
    """
    auth_config = await app_config_service.get_auth_config()
    third_party: Optional[list[ThirdPartyProviderItem]] = None
    if await third_party_service.is_user_side_enabled():
        providers = await third_party_service.list_enabled_providers()
        third_party = [
            ThirdPartyProviderItem(
                code=p.code, display_name=p.display_name, icon_url=p.icon_url,
            )
            for p in providers
        ]
    data = LoginMethodsResponse(
        **auth_config.model_dump(), third_party=third_party,
    )
    return Response.success(msg="获取登录方式成功", data=data)


@router.get(
    path="/sso/config",
    response_model=Response[SSOConfigResponse],
    summary="获取SSO配置",
    description=(
        "返回 OIDC 授权页 URL、回调地址与登出 URL,供前端发起登录。"
        "内外网双域名部署时按请求来源(回调参数>Origin>Referer)匹配回调地址, "
        "公网来源自动切换公网 issuer;未配置 OIDC 时返回 503"
    ),
)
async def get_sso_config(
    callback_uri: Optional[str] = Query(
        default=None,
        description="前端当前访问的回调地址(如 https://app.example.com/callback), 须与白名单完全一致",
    ),
    origin: Optional[str] = Header(default=None, description="请求Origin头(兜底来源识别)"),
    referer: Optional[str] = Header(default=None, description="请求Referer头(Origin缺失时兜底)"),
    oidc_login_service: OidcLoginService = Depends(get_oidc_login_service),
) -> Response[SSOConfigResponse]:
    """获取单点登录配置

    Args:
        callback_uri: 回调 URI
        origin: 来源
        referer: Referer 请求头
        oidc_login_service: OIDC 登录编排服务
    """
    authorize_url, matched_callback, logout_url = await oidc_login_service.build_login_config(
        callback_uri=callback_uri, origin=origin, referer=referer,
    )
    return Response.success(
        msg="获取SSO配置成功",
        data=SSOConfigResponse(
            authorize_url=authorize_url,
            callback_url=matched_callback,
            logout_url=logout_url,
        ),
    )


@router.post(
    path="/sso/callback",
    response_model=Response[SSOLoginResponse],
    summary="SSO登录回调",
    description="接收前端传递的 OIDC 授权码与 state,校验后换取令牌并完成登录",
)
async def sso_callback(
    request: SSOCallbackRequest,
    oidc_login_service: OidcLoginService = Depends(get_oidc_login_service),
    app_config_service: AppConfigService = Depends(get_app_config_service),
    locale: str = Depends(get_request_locale),
) -> Response[SSOLoginResponse]:
    # 超级管理员可关闭统一身份认证登录: 关闭后拒绝回调,防止绕过登录页直接回调登录
    """单点登录回调

    Args:
        request: 请求对象
        oidc_login_service: OIDC 登录编排服务
        app_config_service: app 配置服务
        locale: 请求语言
    """
    auth_config = await app_config_service.get_auth_config()
    if not auth_config.sso_enabled:
        return JSONResponse(
            status_code=403,
            content={
                "code": 403,
                "msg": localize_message("Unified identity sign-in is disabled, please contact an administrator", locale),
                "data": None,
            },
        )
    user, access_token, refresh_token = await oidc_login_service.complete_login(
        request.code, request.state,
    )
    return Response.success(
        msg="登录成功",
        data=SSOLoginResponse(
            access_token=access_token, refresh_token=refresh_token,
            user_id=user.id, username=user.username, role=user.role.value,
            display_name=user.display_name, avatar=user.avatar,
        ),
    )


@router.post(
    path="/login",
    response_model=Response[SSOLoginResponse],
    summary="手机号密码登录",
    description="使用手机号+密码登录(需管理员预先设置密码),返回本项目JWT令牌对",
)
async def password_login(
    request: PasswordLoginRequest,
    user_service: UserService = Depends(get_user_service),
    app_config_service: AppConfigService = Depends(get_app_config_service),
    locale: str = Depends(get_request_locale),
) -> Response[SSOLoginResponse]:
    # 超级管理员可关闭手机号密码登录: 关闭后拒绝该方式的登录请求
    """密码登录

    Args:
        request: 请求对象
        user_service: 用户服务
        app_config_service: app 配置服务
        locale: 请求语言
    """
    auth_config = await app_config_service.get_auth_config()
    if not auth_config.phone_login_enabled:
        return JSONResponse(
            status_code=403,
            content={
                "code": 403,
                "msg": localize_message("Phone and password sign-in is disabled, please contact an administrator", locale),
                "data": None,
            },
        )
    user, access_token, refresh_token = await user_service.password_login(
        request.phone, request.password,
    )
    return Response.success(
        msg="登录成功",
        data=SSOLoginResponse(
            access_token=access_token, refresh_token=refresh_token,
            user_id=user.id, username=user.username, role=user.role.value,
            display_name=user.display_name, avatar=user.avatar,
        ),
    )


@router.post(
    path="/logout",
    response_model=Response[Optional[dict]],
    summary="用户登出",
    description="将当前访问令牌和刷新令牌加入黑名单使其失效(不强制JWT校验,支持过期令牌登出)",
)
async def logout(
    authorization: str = Header(default="", description="Bearer access_token"),
    x_refresh_token: str = Header(default="", description="刷新令牌"),
    user_service: UserService = Depends(get_user_service),
) -> Response[Optional[dict]]:
    """用户登出

    Args:
        authorization: 授权
        x_refresh_token: 刷新令牌请求头
        user_service: 用户服务
    """
    access_token = authorization.removeprefix("Bearer ").strip()
    refresh_token = x_refresh_token.strip() or None
    await user_service.logout(access_token, refresh_token)
    return Response.success(msg="登出成功")


@router.post(
    path="/refresh",
    response_model=Response[RefreshTokenResponse],
    summary="刷新令牌",
    description="使用刷新令牌获取新的访问令牌和刷新令牌",
)
async def refresh_token(
    request: RefreshTokenRequest,
    user_service: UserService = Depends(get_user_service),
) -> Response[RefreshTokenResponse]:
    """刷新令牌

    Args:
        request: 请求对象
        user_service: 用户服务
    """
    new_access, new_refresh = await user_service.refresh_tokens(request.refresh_token)
    return Response.success(
        msg="刷新令牌成功",
        data=RefreshTokenResponse(
            access_token=new_access, refresh_token=new_refresh,
        ),
    )


@router.get(
    path="/me",
    response_model=Response[UserResponse],
    summary="获取当前用户信息",
    description="根据JWT令牌获取当前登录用户信息，并返回平台权限码与已加入组织摘要",
)
async def get_current_user_info(
    current_user_id: str = Depends(get_current_user_id),
    user_service: UserService = Depends(get_user_service),
    access_service: UserAccessService = Depends(get_user_access_service),
    locale: str = Depends(get_request_locale),
) -> Response[UserResponse]:
    """获取当前用户信息

    Args:
        current_user_id: 当前用户 ID
        user_service: 用户服务
        access_service: 访问摘要服务
        locale: 请求语言
    """
    user = await user_service.get_user_by_id(current_user_id)
    if not user:
        return Response.fail(code=404, msg=localize_message("User not found", locale))
    # 用户已被禁用: 返回401触发前端令牌刷新→刷新失败→强制登出流程
    if not user.is_active:
        raise HTTPException(status_code=401, detail="The user has been disabled, please contact an administrator")
    access = await access_service.get_access(user.id)
    return Response.success(
        msg="获取用户信息成功",
        data=UserResponse(
            user_id=user.id, username=user.username, phone=user.phone,
            role=user.role.value, is_active=user.is_active,
            display_name=user.display_name, avatar=user.avatar,
            email=user.email,
            created_at=user.created_at.isoformat() if user.created_at else None,
            permissions=access.platform_permissions,
            organizations=[
                _organization_access_response(item)
                for item in access.organizations
            ],
            active_org_id=access.active_org_id,
        ),
    )


@router.get(
    path="/organizations",
    response_model=Response[list[UserOrganizationAccessResponse]],
    summary="获取当前用户已加入组织",
    description="返回用户在哪些组织内、拥有哪些组织角色与组织作用域权限码",
)
async def list_my_organizations(
    current_user_id: str = Depends(get_current_user_id),
    access_service: UserAccessService = Depends(get_user_access_service),
) -> Response[list[UserOrganizationAccessResponse]]:
    """查询当前用户已加入组织

    Args:
        current_user_id: 当前用户 ID
        access_service: 访问摘要服务
    """
    organizations = await access_service.list_organizations(current_user_id)
    return Response.success(
        data=[_organization_access_response(item) for item in organizations],
    )


@router.put(
    path="/active-organization",
    response_model=Response[UserAccessResponse],
    summary="切换当前组织",
    description="持久化当前组织选择；目标组织必须是当前用户的有效成员",
)
async def set_active_organization(
    request: SetActiveOrganizationRequest,
    current_user_id: str = Depends(get_current_user_id),
    access_service: UserAccessService = Depends(get_user_access_service),
) -> Response[UserAccessResponse]:
    """切换当前组织

    Args:
        request: 切换请求
        current_user_id: 当前用户 ID
        access_service: 访问摘要服务
    """
    access = await access_service.set_active_organization(current_user_id, request.org_id)
    return Response.success(
        msg="Active organization updated",
        data=_user_access_response(access),
    )


def _organization_access_response(access: OrganizationAccess) -> UserOrganizationAccessResponse:
    """把组织访问摘要转换为接口响应

    Args:
        access: 组织访问摘要
    """
    return UserOrganizationAccessResponse(
        org_id=access.org_id,
        name=access.name,
        slug=access.slug,
        status=access.status,
        roles=[
            UserOrganizationRoleResponse(role_id=role.role_id, key=role.key, name=role.name)
            for role in access.roles
        ],
        permissions=access.permissions,
        is_owner=access.is_owner,
        is_manager=access.is_manager,
    )


def _user_access_response(access: UserAccess) -> UserAccessResponse:
    """把用户访问摘要转换为接口响应

    Args:
        access: 用户访问摘要
    """
    return UserAccessResponse(
        permissions=access.platform_permissions,
        organizations=[
            _organization_access_response(item) for item in access.organizations
        ],
        active_org_id=access.active_org_id,
    )
