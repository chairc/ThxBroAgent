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

"""MCPClientManager 门面。

保留构造与连接池/任务级管理器状态；连接生命周期与调用逻辑由同目录 Mixin 承载。
"""
import asyncio
import logging
from contextlib import AsyncExitStack
from typing import Any, Callable, Dict, List, Optional

from mcp import ClientSession, Tool

from app.domain.app_config.models.app_config import MCPConfig, MCPServerConfig
from app.domain.agents.tools.mcp_runtime.client_connect import MCPClientConnectMixin
from app.domain.agents.tools.mcp_runtime.client_invoke import MCPClientInvokeMixin

logger = logging.getLogger(__name__)


class MCPClientManager(MCPClientConnectMixin, MCPClientInvokeMixin):
    """MCP客户端管理器"""

    def __init__(
        self,
        mcp_config: Optional[MCPConfig] = None,
        user_api_key_provider: Optional[Callable[[str], Any]] = None,
        service_token_provider: Optional[Callable[[MCPServerConfig], Any]] = None,
    ) -> None:
        """构造函数，完成MCP客户端管理器的初步初始化

        Args:
            mcp_config: mcp配置信息
            user_api_key_provider: 用户级API Key获取函数(异步,接收server_name返回
                       key或None,user_api_key策略消费)。连接与登录失效自愈重连时
                       实时调用,凭证来源为管理员为用户分配MCP时配置的个人密钥
            service_token_provider: 服务级令牌获取函数(异步,接收MCPServerConfig返回
                       token或None,service_account策略消费)。初始化与自愈重连时实时调用
        """
        self._mcp_config: MCPConfig = mcp_config  # mcp配置信息
        self._user_api_key_provider = user_api_key_provider  # 用户级API Key实时获取函数
        self._service_token_provider = service_token_provider  # 服务级令牌实时获取函数
        self._service_tokens: Dict[str, str] = {}  # 各service_account服务的令牌快照(server_name→token)
        self._user_api_keys: Dict[str, str] = {}  # 各user_api_key服务的密钥快照(server_name→key)
        self._exit_stack: AsyncExitStack = AsyncExitStack()  # 异步上下文管理器
        self._clients: Dict[str, ClientSession] = {}  # 缓存的客户端会话
        self._tools: Dict[str, List[Tool]] = {}  # 缓存的MCP工具参数声明
        self._initialized: bool = False  # 是否初始化标识
        # 初始化所属asyncio Task: anyio要求context进入/退出在同一Task,
        # 登录失效自愈重连(重入context)必须校验调用方Task一致
        self._owner_task: Optional[asyncio.Task] = None
        # 各服务最近一次自愈重连时间戳(monotonic): 冷却窗口防连接风暴
        self._last_reconnect_at: Dict[str, float] = {}
        # 最近一次initialize的结构化失败明细(E5管理端可观测): 服务名→中文原因
        # 与连接日志一一对应,供管理端区分不可达/鉴权拒绝/连接异常,消除ok+tools:[]盲区
        self._last_init_failures: Dict[str, str] = {}
        # 最近一次initialize的成因码(E5四成因): 服务名→MCP_HEALTH_CAUSE_*,失败与零注册均记录
        self._last_init_causes: Dict[str, str] = {}
        # 握手成功但工具列表获取失败的服务(服务名→原因): 用于把"零注册"与"列表协议失败"区分开
        self._tools_listing_failures: Dict[str, str] = {}
