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

"""管理端请求/响应 DTO（兼容门面）。

DTO 定义已按资源拆分到 `dto/` 子包，本模块保留既有名称的显式兼容导出。
"""
from app.application.admin.dto.pagination import PaginationMeta  # noqa: F401 兼容再导出
from app.application.admin.dto.users import AdminUserItem  # noqa: F401 兼容再导出
from app.application.admin.dto.users import AdminUserListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.users import UpdateUserRoleRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.users import UpdateUserStatusRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.users import SetUserPasswordRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.users import UpdateUserProfileRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.users import AdminUserSessionsResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetBotImpact  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetInboundImpact  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetDispositionItem  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetImpactResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetTypeSummary  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetOwnerItem  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminAssetOverviewResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminOwnershipTransferRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminOwnershipTransferResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminOrphanAssetGroup  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminOrphanAssetsResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.assets import AdminArchiveOrphanSkillsResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminMCPServerItem  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminMCPServerListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminMCPServerHealthItem  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminMCPServerHealthResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import CreateMCPServerRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UpdateMCPServerRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UpdateEnabledRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminA2AServerItem  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminA2AServerListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import CreateA2AServerRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UpdateA2AServerRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UserMcpPermissionsResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UpdateUserMcpPermissionsRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UserA2aPermissionsResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UpdateUserA2aPermissionsRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminToolPackToolItem  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminToolPackItem  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminToolPackListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminToolLoadingStatusResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UserServiceUsageItem  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import UserServiceUsageResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.integrations import AdminUserServiceEnabledResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrganizationItem  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrganizationListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrganizationRoleBrief  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrgMemberItem  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrgMemberListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import CreateOrganizationRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import UpdateOrganizationRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AddOrganizationMemberRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import UpdateOrganizationMemberRolesRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrgUserCandidate  # noqa: F401 兼容再导出
from app.application.admin.dto.organizations import AdminOrgUserCandidateListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminRoleItem  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminRoleListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminPermissionItem  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminPermissionListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminEffectiveRoleItem  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminEffectiveEntitlements  # noqa: F401 兼容再导出
from app.application.admin.dto.access import AdminEffectiveAccessResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.access import UpdateUserRolesRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.access import CreateRoleRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.access import UpdateRoleRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import AdminPlanItem  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import AdminPlanListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import AdminSubscriptionItem  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import AdminCancelSubscriptionResult  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import UpdatePlanRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import CreatePlanRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import GrantCreditsRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import AdjustCreditsRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import CreditGrantItem  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import CreditGrantResult  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import CreditGrantListResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import CreditPricingRequest  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import CreditPricingResponse  # noqa: F401 兼容再导出
from app.application.admin.dto.subscriptions import AssignSubscriptionRequest  # noqa: F401 兼容再导出
