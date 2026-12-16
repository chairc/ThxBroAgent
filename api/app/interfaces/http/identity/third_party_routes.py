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

"""第三方账号登录、关联与解绑路由。"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

from app.application.identity.third_party.service import (
    ThirdPartyBindResult,
    ThirdPartyLoginResult,
    ThirdPartyLoginService,
    ThirdPartyRegistrationRequiredResult,
)
from app.bootstrap.wiring.identity import get_third_party_login_service
from app.core.security import get_current_user_id, get_optional_current_user_id
from app.domain.identity.models.third_party import ThirdPartyIntent
from app.interfaces.schemas import Response
from app.interfaces.schemas.identity.third_party import (
    ThirdPartyAuthorizeResponse,
    ThirdPartyBindingItem,
    ThirdPartyBindingsResponse,
    ThirdPartyBindResponse,
    ThirdPartyCallbackRequest,
    ThirdPartyCallbackResult,
    ThirdPartyCompleteRegistrationRequest,
    ThirdPartyLoginResponse,
    ThirdPartyRegistrationChallengeRequest,
    ThirdPartyRegistrationRequiredResponse,
    ThirdPartyUnbindResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/third-party", tags=["第三方登录"])


@router.get(
    path="/{code}/authorize",
    response_model=Response[ThirdPartyAuthorizeResponse],
    summary="发起第三方授权",
    description=(
        "intent=login 时免鉴权，返回平台授权页地址；intent=bind 时必须登录，"
        "仅把第三方账号关联到当前用户。state 与 PKCE 全部由服务端生成并写入 Redis"
    ),
)
async def third_party_authorize(
    code: str,
    intent: str = Query(default=ThirdPartyIntent.LOGIN.value, pattern="^(login|bind)$"),
    callback_uri: Optional[str] = Query(default=None, description="当前前端回调地址(须与白名单一致)"),
    origin: Optional[str] = Header(default=None, description="请求Origin头"),
    referer: Optional[str] = Header(default=None, description="请求Referer头"),
    current_user_id: Optional[str] = Depends(get_optional_current_user_id),
    service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[ThirdPartyAuthorizeResponse]:
    """构建第三方授权地址

    Args:
        code: 平台标识
        intent: 授权意图
        callback_uri: 前端回调地址
        origin: 来源
        referer: Referer 请求头
        current_user_id: 可选当前用户
        service: 第三方登录服务
    """
    resolved_intent = ThirdPartyIntent(intent)
    if resolved_intent is ThirdPartyIntent.BIND and not current_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in before linking a third-party account",
            headers={"WWW-Authenticate": "Bearer"},
        )
    authorize_url, callback_url = await service.build_authorize(
        code=code,
        intent=resolved_intent,
        current_user_id=current_user_id,
        callback_uri=callback_uri,
        origin=origin,
        referer=referer,
    )
    return Response.success(
        msg="第三方授权地址获取成功",
        data=ThirdPartyAuthorizeResponse(
            authorize_url=authorize_url, callback_url=callback_url,
        ),
    )


@router.post(
    path="/{code}/callback",
    response_model=Response[ThirdPartyCallbackResult],
    summary="第三方授权回调",
    description="前端 /callback 页面上报授权码与一次性 state，服务端完成兑换并按意图登录或绑定",
)
async def third_party_callback(
    code: str,
    request: ThirdPartyCallbackRequest,
    http_request: Request,
    service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[ThirdPartyCallbackResult]:
    """完成第三方回调

    Args:
        code: 平台标识
        request: 回调请求
        http_request: HTTP 请求（读取客户端 IP）
        service: 第三方登录服务
    """
    client_ip = http_request.client.host if http_request.client else "unknown"
    await service.enforce_callback_rate_limit(code, client_ip)
    result = await service.complete(code, request.code, request.state)

    if isinstance(result, ThirdPartyLoginResult):
        user = result.user
        return Response.success(
            msg="登录成功",
            data=ThirdPartyLoginResponse(
                access_token=result.access_token,
                refresh_token=result.refresh_token,
                user_id=user.id,
                username=user.username,
                role=user.role.value,
                display_name=user.display_name,
                avatar=user.avatar,
            ),
        )

    if isinstance(result, ThirdPartyBindResult):
        return Response.success(
            msg="关联成功",
            data=ThirdPartyBindResponse(
                provider_code=result.provider_code,
                subject_masked=result.subject_masked,
            ),
        )

    if isinstance(result, ThirdPartyRegistrationRequiredResult):
        return Response.success(
            msg="请先验证联系方式",
            data=ThirdPartyRegistrationRequiredResponse(
                pending_token=result.pending_token,
                contact_requirement=result.contact_requirement,
                expires_in=result.expires_in,
            ),
        )

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unexpected third-party callback result",
    )


@router.post(
    path="/registration/challenges",
    response_model=Response[dict],
    summary="发送第三方注册联系方式验证码",
    description="仅对处于待注册状态的第三方首次登录有效；不创建用户、不签发令牌",
)
async def request_third_party_registration_challenge(
    request: ThirdPartyRegistrationChallengeRequest,
    service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[dict]:
    """向待注册用户要求验证的联系方式发送验证码

    Args:
        request: 待注册凭据与目标联系方式
        service: 第三方登录服务
    """
    result = await service.request_registration_challenge(
        request.pending_token, request.channel, request.address,
    )
    return Response.success(
        msg="If the contact is available, a verification code will be sent",
        data=result,
    )


@router.post(
    path="/{code}/complete-registration",
    response_model=Response[ThirdPartyLoginResponse],
    summary="完成第三方首次注册",
    description="验证联系方式后在同一事务内创建普通用户、已验证联系方式与第三方绑定并签发令牌",
)
async def complete_third_party_registration(
    code: str,
    request: ThirdPartyCompleteRegistrationRequest,
    service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[ThirdPartyLoginResponse]:
    """完成联系方式验证并创建第三方注册用户

    Args:
        code: 平台标识
        request: 补验证与建号参数
        service: 第三方登录服务
    """
    result = await service.complete_registration(
        pending_token=request.pending_token,
        challenge_id=request.challenge_id,
        address=request.address,
        verification_code=request.verification_code,
        username=request.username,
        password=request.password,
    )
    user = result.user
    return Response.success(
        msg="Registration completed",
        data=ThirdPartyLoginResponse(
            access_token=result.access_token,
            refresh_token=result.refresh_token,
            user_id=user.id,
            username=user.username,
            role=user.role.value,
            display_name=user.display_name,
            avatar=user.avatar,
        ),
    )


@router.get(
    path="/bindings",
    response_model=Response[ThirdPartyBindingsResponse],
    summary="查询已关联的第三方账号",
    description="返回当前用户已关联的第三方账号列表（受全局开关控制）",
)
async def list_third_party_bindings(
    current_user_id: str = Depends(get_current_user_id),
    service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[ThirdPartyBindingsResponse]:
    """查询当前用户的第三方绑定

    Args:
        current_user_id: 当前用户 ID
        service: 第三方登录服务
    """
    bindings = await service.list_bindings(current_user_id)
    return Response.success(
        msg="获取关联账号成功",
        data=ThirdPartyBindingsResponse(
            bindings=[ThirdPartyBindingItem(**item) for item in bindings],
        ),
    )


@router.delete(
    path="/bindings/{binding_id}",
    response_model=Response[ThirdPartyUnbindResponse],
    summary="解绑第三方账号",
    description="解除当前用户的第三方关联；必须保留至少一种可用登录方式",
)
async def unbind_third_party_identity(
    binding_id: str,
    current_user_id: str = Depends(get_current_user_id),
    service: ThirdPartyLoginService = Depends(get_third_party_login_service),
) -> Response[ThirdPartyUnbindResponse]:
    """解绑第三方账号

    Args:
        binding_id: 绑定主键
        current_user_id: 当前用户 ID
        service: 第三方登录服务
    """
    await service.unbind(current_user_id, binding_id)
    return Response.success(
        msg="解绑成功", data=ThirdPartyUnbindResponse(removed=True),
    )
