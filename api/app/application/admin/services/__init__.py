#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端子服务包：按资源拆分，AdminService 门面负责装配。"""

from app.application.admin.base import AdminSubService
from app.application.admin.services.user_admin_service import UserAdminService
from app.application.admin.services.asset_admin_service import AssetAdminService
from app.application.admin.services.mcp_admin_service import MCPAdminService
from app.application.admin.services.a2a_admin_service import A2AAdminService
from app.application.admin.services.permission_admin_service import PermissionAdminService
from app.application.admin.services.usage_admin_service import UsageAdminService
