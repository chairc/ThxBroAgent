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

"""管理端子服务包：按资源拆分，AdminService 门面负责装配。"""

from app.application.admin.base import AdminSubService
from app.application.admin.services.user_admin_service import UserAdminService
from app.application.admin.services.asset_admin_service import AssetAdminService
from app.application.admin.services.mcp_admin_service import MCPAdminService
from app.application.admin.services.a2a_admin_service import A2AAdminService
from app.application.admin.services.permission_admin_service import PermissionAdminService
from app.application.admin.services.usage_admin_service import UsageAdminService
