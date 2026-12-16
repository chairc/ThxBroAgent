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

"""用户自建服务应用层模型（被 interfaces/schemas/user_services/ 重导出）。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class UserMCPServerItem(BaseModel):
    """用户自建MCP服务列表项"""
    server_name: str = Field(..., description="MCP服务名(全局唯一)")
    transport: str = Field(..., description="传输协议(streamable_http/sse)")
    enabled: bool = Field(..., description="是否启用")
    description: Optional[str] = Field(None, description="服务描述")
    url: Optional[str] = Field(None, description="服务URL")
    auth_scheme: str = Field("none", description="鉴权策略(none/static_headers)")
    auth_configured: bool = Field(False, description="是否已配置凭证(不回显明文)")
    auth_token_header: Optional[str] = Field(None, description="令牌注入头名(仅user_api_key语义,自建配置不使用)")
    headers_masked: Dict[str, str] = Field(default_factory=dict, description="请求头(敏感值已脱敏)")
    invoke_timeout: Optional[int] = Field(None, description="单次调用超时(秒)")
    max_concurrency: Optional[int] = Field(None, description="单服务并发上限")


class UserMCPServerListResponse(BaseModel):
    """用户自建MCP服务列表响应"""
    mcp_servers: List[UserMCPServerItem] = Field(default_factory=list)


class CreateUserMCPServerRequest(BaseModel):
    """新增用户自建MCP服务请求"""
    server_name: str = Field(..., max_length=64, description="服务名(字母/数字/中划线/下划线)")
    transport: str = Field("streamable_http", description="传输协议(streamable_http/sse)")
    enabled: bool = Field(True, description="是否启用")
    description: Optional[str] = Field(None, max_length=500, description="服务描述")
    url: str = Field(..., max_length=2048, description="服务URL(http/https)")
    auth_scheme: str = Field("none", description="鉴权策略(none/static_headers)")
    auth_token_header: Optional[str] = Field(None, description="自定义令牌头名")
    headers: Optional[Dict[str, str]] = Field(None, description="请求头(可含个人凭证)")
    invoke_timeout: Optional[int] = Field(None, ge=1, le=3600, description="单次调用超时(秒)")
    max_concurrency: Optional[int] = Field(None, ge=1, le=64, description="单服务并发上限")


class UpdateUserMCPServerRequest(BaseModel):
    """更新用户自建MCP服务请求(仅覆盖显式提交字段)"""
    transport: Optional[str] = Field(None, description="传输协议")
    enabled: Optional[bool] = Field(None, description="是否启用")
    description: Optional[str] = Field(None, max_length=500, description="服务描述")
    url: Optional[str] = Field(None, max_length=2048, description="服务URL")
    auth_scheme: Optional[str] = Field(None, description="鉴权策略(none/static_headers)")
    auth_token_header: Optional[str] = Field(None, description="自定义令牌头名")
    headers: Optional[Dict[str, str]] = Field(None, description="请求头(支持回传脱敏值保持原值)")
    invoke_timeout: Optional[int] = Field(None, ge=1, le=3600, description="单次调用超时(秒)")
    max_concurrency: Optional[int] = Field(None, ge=1, le=64, description="单服务并发上限")


class UserA2AServerItem(BaseModel):
    """用户自建A2A服务列表项"""
    id: str = Field(..., description="A2A服务ID")
    base_url: str = Field(..., description="服务URL")
    name: str = Field("", description="可读名称(Agent Card名缺失时回退主机名/ID)")
    description: Optional[str] = Field(None, description="服务描述")
    enabled: bool = Field(True, description="是否启用")
    auth_scheme: str = Field("none", description="出站鉴权策略(必须非none)")
    auth_configured: bool = Field(False, description="鉴权凭证是否已配置(不回显明文)")
    auth_token_header: Optional[str] = Field(None, description="api_key策略的令牌头名")
    auth_config_masked: Dict[str, str] = Field(default_factory=dict, description="凭证(已脱敏)")


class UserA2AServerListResponse(BaseModel):
    """用户自建A2A服务列表响应"""
    a2a_servers: List[UserA2AServerItem] = Field(default_factory=list)


class CreateUserA2AServerRequest(BaseModel):
    """新增用户自建A2A服务请求"""
    base_url: str = Field(..., max_length=2048, description="服务URL(http/https)")
    enabled: bool = Field(True, description="是否启用")
    auth_scheme: str = Field(..., description="出站鉴权策略(static_headers/bearer_token/api_key)")
    auth_token_header: Optional[str] = Field(None, description="api_key策略的令牌头名")
    auth_config: Dict[str, Any] = Field(default_factory=dict, description="凭证载体(headers可为嵌套字典)")


class UpdateUserA2AServerRequest(BaseModel):
    """更新用户自建A2A服务请求(仅覆盖显式提交字段)"""
    base_url: Optional[str] = Field(None, max_length=2048, description="服务URL")
    enabled: Optional[bool] = Field(None, description="是否启用")
    auth_scheme: Optional[str] = Field(None, description="出站鉴权策略(不得改为none)")
    auth_token_header: Optional[str] = Field(None, description="api_key策略的令牌头名")
    auth_config: Optional[Dict[str, Any]] = Field(None, description="凭证载体(支持回传脱敏值保持原值)")
