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

"""自助账号注销与恢复路由。

受理与预览要求常规登录态；恢复入口对冻结账户开放，但必须先完成
一次性再验证，不能借此获得任何常规会话能力。
"""
import logging

from fastapi import APIRouter, Depends

from app.application.identity.deletion.service import AccountDeletionService
from app.bootstrap.wiring.identity import get_account_deletion_service
from app.core.security import get_current_user_id
from app.interfaces.schemas import Response
from app.interfaces.schemas.identity.account_deletion import (
    AccountDeletionAcceptedResponse,
    AccountDeletionCancelRequest,
    AccountDeletionCancelResponse,
    AccountDeletionChallengeResponse,
    AccountDeletionPreviewResponse,
    AccountDeletionRecoveryChallengeRequest,
    AccountDeletionVerifyRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/account-deletion", tags=["账号注销"])


@router.get(
    path="/impact",
    response_model=Response[AccountDeletionPreviewResponse],
    summary="获取注销影响预览",
    description="展示资产影响、可用再验证方式与 30 天恢复期说明，不改变任何状态",
)
async def get_account_deletion_impact(
    current_user_id: str = Depends(get_current_user_id),
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[AccountDeletionPreviewResponse]:
    """返回当前用户的注销影响预览

    Args:
        current_user_id: 当前用户 ID
        service: 注销服务
    """
    data = await service.preview(current_user_id)
    return Response.success(
        msg="获取注销影响成功", data=AccountDeletionPreviewResponse.model_validate(data),
    )


@router.post(
    path="/challenges",
    response_model=Response[AccountDeletionChallengeResponse],
    summary="发送注销确认验证码",
    description="仅向当前账户的已验证邮箱发送一次性验证码",
)
async def request_account_deletion_challenge(
    current_user_id: str = Depends(get_current_user_id),
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[AccountDeletionChallengeResponse]:
    """发送注销再验证验证码

    Args:
        current_user_id: 当前用户 ID
        service: 注销服务
    """
    data = await service.request_challenge(current_user_id)
    return Response.success(
        msg="If the email is available, a verification code will be sent",
        data=AccountDeletionChallengeResponse.model_validate(data),
    )


@router.post(
    path="",
    response_model=Response[AccountDeletionAcceptedResponse],
    summary="受理账号注销",
    description="再验证通过后立即冻结账户、撤销会话并使旧令牌失效，30 天后物理清理",
)
async def request_account_deletion(
    request: AccountDeletionVerifyRequest,
    current_user_id: str = Depends(get_current_user_id),
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[AccountDeletionAcceptedResponse]:
    """受理当前用户的注销请求

    Args:
        request: 再验证参数
        current_user_id: 当前用户 ID
        service: 注销服务
    """
    data = await service.request_deletion(
        current_user_id,
        request.verification_type,
        request.password,
        request.challenge_id,
        request.verification_code,
    )
    return Response.success(
        msg="Account deletion accepted", data=AccountDeletionAcceptedResponse.model_validate(data),
    )


@router.post(
    path="/recovery-challenges",
    response_model=Response[AccountDeletionChallengeResponse],
    summary="发送恢复期验证码",
    description="公开入口；仅当邮箱属于待注销账户时真实发送，响应形态保持一致",
)
async def request_account_recovery_challenge(
    request: AccountDeletionRecoveryChallengeRequest,
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[AccountDeletionChallengeResponse]:
    """发送恢复期验证码

    Args:
        request: 邮箱
        service: 注销服务
    """
    data = await service.request_recovery_challenge(request.email)
    return Response.success(
        msg="If the account can be recovered, a verification code will be sent",
        data=AccountDeletionChallengeResponse.model_validate(data),
    )


@router.post(
    path="/cancel",
    response_model=Response[AccountDeletionCancelResponse],
    summary="取消注销并恢复账户",
    description="冻结账户可通过原已验证邮箱或原密码重新证明身份；恢复后旧令牌仍不可复用",
)
async def cancel_account_deletion(
    request: AccountDeletionCancelRequest,
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[AccountDeletionCancelResponse]:
    """恢复期内取消注销

    Args:
        request: 账号标识与再验证参数
        service: 注销服务
    """
    data = await service.cancel_deletion(
        request.identifier,
        request.verification_type,
        request.password,
        request.challenge_id,
        request.verification_code,
    )
    return Response.success(msg="Account deletion cancelled", data=AccountDeletionCancelResponse.model_validate(data))
