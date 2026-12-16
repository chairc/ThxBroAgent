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

"""本地节点沙箱 —— 执行环境第二后端(local_node, 对标Manus My Computer)

定位(双形态升级方案轨道二v3-P1最小切片):
- 实现Sandbox Protocol的Shell子集, 命令经Redis桥转发到用户桌面连接器EXE执行;
  env_type=local_node使工具层/提示词层可感知"命令在用户本机运行"
- 安全边界在EXE侧(授权目录白名单+命令审批+高危模式拦截, 见desktop/connector),
  云端不做二次判定——信任链: 用户token → 节点注册 → EXE本地防线(v3 RiskEngine后续接管)
- 最小切片仅支撑local_shell_execute工具; file/browser等能力随v3后续阶段扩展
"""
import logging
import re
from typing import Optional

from app.domain.ports.sandbox.execution_env import ENV_TYPE_LOCAL_NODE, SandboxCapabilities
from app.domain.agents.models.tool_result import ToolResult
from app.infrastructure.connector.local_node_bridge import (
    DEFAULT_CMD_TIMEOUT_SECONDS,
    bridge,
)

logger = logging.getLogger(__name__)

# message面向LLM上下文的截尾上限(仅展示语义): 超长原始输出全量保留在
# data.output(结构化负载契约, 如@app-fs upload的b64 JSON, BD轮显式化)
_MESSAGE_TAIL_LIMIT_CHARS = 4000


class LocalNodeSandbox:
    """用户桌面本地节点执行面(经连接器EXE受控执行shell命令)"""

    def __init__(
            self, node_id: str, hostname: str = "", authorized_dirs: str = "",
            approval_mode: str = "", workspace_dirs: Optional[list] = None,
    ) -> None:
        self._node_id = node_id
        self._hostname = hostname
        # 授权目录清单(逗号分隔串, 注册帧上报): 供工具提示词注入(C2目录hint)
        self._authorized_dirs = authorized_dirs
        # 会话级作用域(W2, 均可缺省=节点默认行为): 命令帧透传节点侧生效
        self._approval_mode = approval_mode or ""
        self._workspace_dirs = workspace_dirs or []

    @property
    def authorized_dirs(self) -> list:
        """授权目录列表(空串/损坏输入返回空, fail-safe)

        兼容","与";"双分隔符: 节点注册/dirs_changed上行以";"join, 早期实现按","split
        """
        return [d.strip() for d in re.split(r"[,;]", self._authorized_dirs) if d.strip()]

    @property
    def scoped(self) -> bool:
        """会话工作空间作用域生效与否(AM: hint文案判据, 非空且与授权目录有交集)"""
        return bool(self._workspace_dirs) and bool(self.effective_dirs)

    @property
    def effective_dirs(self) -> list:
        """提示词可见目录(AM): 会话工作空间取授权目录交集(只收紧), 无工作空间=全量

        与exec_command的帧级收窄同源单点建模——hint层泄露全量目录会诱导Agent
        先查作用域外目录(9984c007实证: 只选Downloads却先试Documents被拒)。
        """
        if not self._workspace_dirs:
            return self.authorized_dirs
        return [d for d in self.authorized_dirs if d in self._workspace_dirs]

    @property
    def id(self) -> str:
        """返回本地节点沙箱标识

        Returns:
            str: 沙箱标识
        """
        return self._node_id

    @property
    def env_type(self) -> str:
        """返回执行环境类型

        Returns:
            str: 环境类型，固定为 local_node
        """
        return ENV_TYPE_LOCAL_NODE

    @property
    def capabilities(self) -> SandboxCapabilities:
        """本地节点能力: 用户已装软件CLI可达, 无公网保证/无云端GUI"""
        return SandboxCapabilities(
            label=f"用户本机({self._hostname or self._node_id})",
            platform="user-desktop",
            is_local=True,
            has_python=True,
        )

    async def exec_command(
            self, session_id: str, exec_dir: str, command: str,
            timeout: Optional[int] = None,
    ) -> ToolResult:
        """在用户本机执行命令

        Args:
            session_id: 会话 ID
            exec_dir: 执行目录
            command: 命令文本
            timeout: 超时秒数

        Returns:
            ToolResult: 命令输出
        """
        timeout_seconds = timeout if (timeout and timeout > 0) else DEFAULT_CMD_TIMEOUT_SECONDS
        # 会话级作用域(W2): 工作空间取授权目录交集(只收紧, 空交集=拒绝与节点侧同语义),
        # 模式值域校验(非法值缺省不带=节点默认)
        workspace_dirs = ",".join(
            d for d in self._workspace_dirs if d and d in self.authorized_dirs
        )
        if self._workspace_dirs and not workspace_dirs:
            return ToolResult(
                success=False,
                message="会话工作空间与节点授权目录无交集, 请在会话输入框重新选择工作空间(全部授权目录)",
                data={"node_id": self._node_id, "status": "denied"},
            )
        approval_mode = self._approval_mode if self._approval_mode in ("auto", "confirm", "readonly") else ""
        cmd_id = await bridge.publish_command(
            self._node_id, command, exec_dir, timeout_seconds,
            mode=approval_mode, dirs=workspace_dirs,
        )
        result = await bridge.wait_result(cmd_id, timeout_seconds + 5)
        if result is None:
            return ToolResult(
                success=False,
                message=(
                    f"本地节点({self._hostname or self._node_id})命令超时或节点已离线"
                    f"(等待{timeout_seconds}s)。请确认桌面连接器在线后重试, "
                    f"或改用云端沙箱执行"
                ),
                data={"cmd_id": cmd_id, "node_id": self._node_id, "status": "timeout"},
            )
        exit_code = int(result.get("exit_code", -1))
        output = result.get("output", "")
        error_msg = result.get("error", "")
        success = result.get("status") == "ok" and exit_code == 0
        message = output[-_MESSAGE_TAIL_LIMIT_CHARS:] if output else ""
        if not success:
            message = f"exit_code={exit_code}: {(error_msg or output)[-2000:]}"
        return ToolResult(
            success=success,
            message=message,
            data={
                "node_id": self._node_id,
                "session_id": session_id,
                "status": "completed" if result.get("status") == "ok" else "failed",
                "returncode": exit_code,
                "output": output,
            },
        )
