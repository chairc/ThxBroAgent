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

"""账号注销、恢复与管理员待注销列表的请求/响应 Schema。"""
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.application.admin.models import AdminAssetImpactResponse


class AccountDeletionPreviewResponse(BaseModel):
    """注销影响预览"""

    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    display_name: Optional[str] = Field(None, description="显示名称")
    role: str = Field(..., description="角色")
    is_pending_deletion: bool = Field(..., description="是否已受理注销")
    deletion_requested_at: Optional[datetime] = Field(None, description="受理时间")
    deletion_due_at: Optional[datetime] = Field(None, description="到期清理时间")
    grace_days: int = Field(..., description="恢复期天数")
    verification_methods: List[str] = Field(default_factory=list, description="可用再验证方式")
    has_third_party_identity: bool = Field(False, description="是否绑定了第三方身份")
    assets: AdminAssetImpactResponse = Field(..., description="资产影响与处置方案")


class AccountDeletionChallengeResponse(BaseModel):
    """邮箱再验证挑战"""

    challenge_id: str = Field(..., description="挑战ID")
    expires_in: int = Field(..., description="有效期（秒）")
    resend_after: int = Field(..., description="重发冷却（秒）")


class AccountDeletionRecoveryChallengeRequest(BaseModel):
    """恢复期重新发送验证码请求"""

    email: str = Field(..., min_length=1, description="已验证邮箱")


class AccountDeletionVerifyRequest(BaseModel):
    """注销受理请求"""

    verification_type: Literal["password", "email"] = Field(..., description="再验证方式")
    password: Optional[str] = Field(None, description="当前密码")
    challenge_id: Optional[str] = Field(None, description="邮箱挑战ID")
    verification_code: Optional[str] = Field(None, description="邮箱验证码")


class AccountDeletionAcceptedResponse(BaseModel):
    """注销受理结果"""

    accepted: bool = Field(..., description="是否受理")
    deletion_requested_at: datetime = Field(..., description="受理时间")
    deletion_due_at: datetime = Field(..., description="到期清理时间")


class AccountDeletionCancelRequest(BaseModel):
    """恢复期取消注销请求"""

    identifier: str = Field(..., min_length=1, description="已验证邮箱或用户名")
    verification_type: Literal["password", "email"] = Field(..., description="再验证方式")
    password: Optional[str] = Field(None, description="当前密码")
    challenge_id: Optional[str] = Field(None, description="邮箱挑战ID")
    verification_code: Optional[str] = Field(None, description="邮箱验证码")


class AccountDeletionCancelResponse(BaseModel):
    """取消注销结果"""

    cancelled: bool = Field(..., description="是否已取消")


class PendingDeletionItem(BaseModel):
    """待注销账户（脱敏）"""

    user_id: str = Field(..., description="用户ID")
    username_masked: str = Field(..., description="脱敏用户名")
    display_name_masked: str = Field("", description="脱敏显示名")
    deletion_requested_at: Optional[datetime] = Field(None, description="受理时间")
    deletion_due_at: Optional[datetime] = Field(None, description="到期清理时间")
    cleanup_attempts: int = Field(0, description="清理尝试次数")


class PendingDeletionListResponse(BaseModel):
    """待注销账户列表"""

    users: List[PendingDeletionItem] = Field(default_factory=list)
