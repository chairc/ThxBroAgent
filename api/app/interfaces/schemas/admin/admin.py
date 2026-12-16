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

"""管理端 HTTP DTO（主要响应定义在 application/admin/models.py）。"""
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.application.admin.models import (
    AdminUserItem, PaginationMeta, AdminUserListResponse, UpdateUserRoleRequest,
    UpdateUserStatusRequest, SetUserPasswordRequest, UpdateUserProfileRequest,
    AdminUserSessionsResponse, AdminAssetBotImpact, AdminAssetInboundImpact,
    AdminAssetDispositionItem, AdminAssetImpactResponse, AdminAssetTypeSummary,
    AdminAssetOwnerItem, AdminAssetOverviewResponse, AdminOwnershipTransferRequest,
    AdminOwnershipTransferResponse, AdminOrphanAssetGroup, AdminOrphanAssetsResponse,
    AdminArchiveOrphanSkillsResponse, AdminMCPServerItem, AdminMCPServerListResponse,
    AdminMCPServerHealthItem, AdminMCPServerHealthResponse, CreateMCPServerRequest,
    UpdateMCPServerRequest, UpdateEnabledRequest, AdminA2AServerItem,
    AdminA2AServerListResponse, CreateA2AServerRequest, UpdateA2AServerRequest,
    UserMcpPermissionsResponse, UpdateUserMcpPermissionsRequest,
    UserA2aPermissionsResponse, UpdateUserA2aPermissionsRequest,
    AdminToolPackToolItem, AdminToolPackItem, AdminToolPackListResponse,
    AdminToolLoadingStatusResponse, UserServiceUsageItem, UserServiceUsageResponse,
    AdminUserServiceEnabledResponse,
)


class CreateUserRequest(BaseModel):
    """Super-admin request to create a user without returning their password."""

    username: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    phone: str = Field(default="", max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)
    role: Literal["user", "admin"] = "user"

    @model_validator(mode="after")
    def require_contact(self):
        """Require at least one contact method for manually created users."""
        if not self.phone.strip() and not (self.email or "").strip():
            raise ValueError("A phone number or email address is required")
        return self

__all__ = [
    "AdminUserItem", "PaginationMeta", "AdminUserListResponse", "UpdateUserRoleRequest",
    "UpdateUserStatusRequest", "SetUserPasswordRequest", "UpdateUserProfileRequest",
    "AdminUserSessionsResponse", "AdminAssetBotImpact", "AdminAssetInboundImpact",
    "AdminAssetDispositionItem", "AdminAssetImpactResponse", "AdminAssetTypeSummary",
    "AdminAssetOwnerItem", "AdminAssetOverviewResponse", "AdminOwnershipTransferRequest",
    "AdminOwnershipTransferResponse", "AdminOrphanAssetGroup", "AdminOrphanAssetsResponse",
    "AdminArchiveOrphanSkillsResponse", "AdminMCPServerItem", "AdminMCPServerListResponse",
    "AdminMCPServerHealthItem", "AdminMCPServerHealthResponse", "CreateMCPServerRequest",
    "UpdateMCPServerRequest", "UpdateEnabledRequest", "AdminA2AServerItem",
    "AdminA2AServerListResponse", "CreateA2AServerRequest", "UpdateA2AServerRequest",
    "UserMcpPermissionsResponse", "UpdateUserMcpPermissionsRequest",
    "UserA2aPermissionsResponse", "UpdateUserA2aPermissionsRequest",
    "AdminToolPackToolItem", "AdminToolPackItem", "AdminToolPackListResponse",
    "AdminToolLoadingStatusResponse", "UserServiceUsageItem", "UserServiceUsageResponse",
    "AdminUserServiceEnabledResponse",
    "CreateUserRequest",
]
