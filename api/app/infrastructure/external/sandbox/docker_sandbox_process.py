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

"""Docker 沙箱实现。

管理会话沙箱容器的创建、文件读写、命令执行、VNC 与销毁。
"""
import logging
from typing import Optional

import httpx

from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)

# S4.1 主机名→IP解析TTL缓存(替代alru_cache永久缓存):
# Swarm VIP变更/容器重建后60秒内自愈,避免持续命中已销毁容器的旧地址

class DockerSandboxProcessMixin:
    """Docker 沙箱适配器的process职责。"""

    async def exec_command(self, session_id: str, exec_dir: str, command: str, timeout: Optional[int] = None) -> ToolResult:
        """在沙箱中执行命令

        Args:
            session_id: 会话 ID
            exec_dir: 执行目录
            command: 命令文本
            timeout: 超时秒数

        Returns:
            ToolResult: 命令输出
        """
        request_body = {
            "session_id": session_id,
            "exec_dir": exec_dir,
            "command": command,
        }
        if timeout is not None:
            request_body["timeout"] = timeout

        try:
            response = await self.client.post(
                f"{self._base_url}/api/shell/exec-command",
                json=request_body,
            )
            return ToolResult.from_sandbox(**response.json())
        except httpx.TimeoutException as e:
            logger.error(f"Sandbox shell command execution HTTP timed out: {str(e)}")
            return ToolResult(
                success=False,
                message="沙箱通信超时，命令可能仍在后台执行。请使用shell_read_output查看结果或shell_kill_process终止进程",
            )
        except httpx.ConnectError as e:
            logger.error(f"Sandbox connection failed: {str(e)}")
            return ToolResult(
                success=False,
                message="沙箱连接失败，容器可能正在重启或已销毁",
            )

    async def read_shell_output(
            self,
            session_id: str,
            console: bool = False,
            offset: Optional[int] = None,
    ) -> ToolResult:
        """读取沙箱中shell的输出

        Args:
            session_id: Shell会话id
            console: 是否返回控制台记录
            offset: 增量游标(S1.2,上次响应的output_length),仅返回新增输出
        """
        response = await self.client.post(
            f"{self._base_url}/api/shell/read-shell-output",
            json={
                "session_id": session_id,
                "console": console,
                "offset": offset,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def write_shell_input(
            self,
            session_id: str,
            input_text: str,
            press_enter: bool = True,
    ) -> ToolResult:
        """向运行中的进程写入输入

        Args:
            session_id: 会话 ID
            input_text: 输入文本
            press_enter: 是否追加回车

        Returns:
            ToolResult: 写入结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/shell/write-shell-input",
            json={
                "session_id": session_id,
                "input_text": input_text,
                "press_enter": press_enter,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def wait_process(self, session_id: str, seconds: Optional[int] = None) -> ToolResult:
        """等待进程执行

        Args:
            session_id: 会话 ID
            seconds: 等待秒数

        Returns:
            ToolResult: 等待结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/shell/wait-process",
            json={
                "session_id": session_id,
                "seconds": seconds,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def kill_process(self, session_id: str) -> ToolResult:
        """终止沙箱中的进程

        Args:
            session_id: 会话 ID

        Returns:
            ToolResult: 终止结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/shell/kill-process",
            json={
                "session_id": session_id,
            }
        )
        return ToolResult.from_sandbox(**response.json())

