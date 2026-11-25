#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""用户自建服务 HTTP DTO（定义在 application/user_services/models.py）。"""
from app.application.user_services.models import (
    UserMCPServerItem, UserMCPServerListResponse, CreateUserMCPServerRequest,
    UpdateUserMCPServerRequest, UserA2AServerItem, UserA2AServerListResponse,
    CreateUserA2AServerRequest, UpdateUserA2AServerRequest,
)

__all__ = [
    "UserMCPServerItem", "UserMCPServerListResponse", "CreateUserMCPServerRequest",
    "UpdateUserMCPServerRequest", "UserA2AServerItem", "UserA2AServerListResponse",
    "CreateUserA2AServerRequest", "UpdateUserA2AServerRequest",
]
