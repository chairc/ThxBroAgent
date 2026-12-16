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

"""超管账号注销复核路由。

允许超管在恢复期到期前查看待注销账户并撤销请求；审计只记录操作者与动作，
不写入目标账户的手机号、邮箱或第三方主体。
"""
import logging

from fastapi import APIRouter, Depends

from app.application.identity.deletion.service import AccountDeletionService
from app.bootstrap.wiring.identity import get_account_deletion_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas import Response
from app.interfaces.schemas.identity.account_deletion import (
    AccountDeletionCancelResponse,
    PendingDeletionItem,
    PendingDeletionListResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["账号注销管理"])


@router.get(
    path="/users/deletion-requests",
    response_model=Response[PendingDeletionListResponse],
    summary="查看待注销账户",
    description="仅超管；返回脱敏的用户名与注销时间，不返回联系方式",
)
async def list_pending_deletions(
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[PendingDeletionListResponse]:
    """列出待清理账户

    Args:
        service: 注销服务
    """
    items = await service.list_pending()
    return Response.success(
        msg="获取待注销账户成功",
        data=PendingDeletionListResponse(
            users=[PendingDeletionItem.model_validate(item) for item in items],
        ),
    )


@router.post(
    path="/users/{user_id}/cancel-deletion",
    response_model=Response[AccountDeletionCancelResponse],
    summary="撤销待注销状态",
    description="仅超管；恢复账户启用状态但不会自动恢复已下架资产",
)
async def cancel_pending_deletion(
    user_id: str,
    current_user: User = Depends(get_current_user),
    service: AccountDeletionService = Depends(get_account_deletion_service),
) -> Response[AccountDeletionCancelResponse]:
    """管理员撤销待注销请求

    Args:
        user_id: 目标用户 ID
        current_user: 当前用户
        service: 注销服务
    """
    await service.admin_cancel(user_id, current_user.id)
    return Response.success(
        msg="Account deletion cancelled", data=AccountDeletionCancelResponse(cancelled=True),
    )
