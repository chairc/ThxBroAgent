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

"""7.0巨类拆分收官组件: 运行时引导器。

承接Runner原散落的初始化职责(方法体逐字迁移,行为零变化):
- 运行时准备: ensure_sandbox + 技能脚本增量同步 + A2A/MCP初始化编排
  (Skills同步与A2A初始化并行降延迟; MCP必须顺序执行——anyio cancel scope
  要求initialize与cleanup在同一asyncio Task)
- 启动耗时埋点(startup_ensure_sandbox/startup_tools_init)
- 技能脚本manifest四薄委托(实现已在skill_script_sync共用模块)
- 工具清理: MCP/A2A资源释放(与初始化同一Task上下文)

渐进拆分中间态: 依赖与状态经宿主Runner属性访问(self._r._xxx)——
保持既有测试patch注入语义(runner._sync_skill_scripts_to_sandbox=AsyncMock)。
"""
import asyncio
import logging
import time
from typing import Dict, TYPE_CHECKING

from app.domain.skills.services.script_sync import (
    build_local_skill_manifest,
    read_remote_skill_manifest,
    sync_skill_scripts,
    write_remote_skill_manifest,
)

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)


class SandboxBootstrap:
    """运行时引导器(宿主Runner回指模式,行为与拆分前字节级一致)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    # ---------- 首响应分段埋点 ----------

    def _trace_startup(self, phase: str) -> None:
        """首响应分段埋点: 以chat入口T0为基准上报沙箱/工具阶段耗时(纯日志)"""
        t0 = getattr(self._r, "_startup_t0", None)
        if not isinstance(t0, (int, float)):
            return
        try:
            logger.info(
                f"startup_trace session={getattr(self._r, '_session_id', '')} "
                f"phase={phase} elapsed_ms={int((time.monotonic() - t0) * 1000)}"
            )
        except Exception as e:
            logger.debug(f"Failed to report first-response timing (ignored): {e}")

    # ---------- 运行时准备 ----------

    async def prepare_runtime(self) -> None:
        """确保沙箱、技能脚本、mcp、a2a均初始化完成(含启动耗时埋点)

        Skills同步与A2A初始化互不依赖,并行执行降低启动延迟;
        MCP初始化必须顺序执行: streamablehttp_client使用anyio cancel scope,
        要求initialize和cleanup在同一asyncio Task中(并行会创建子Task导致
        cancel scope冲突)。
        """
        logger.info("AgentTaskRunner task processing started")
        # Phase 0: 启动各阶段耗时埋点(诊断首响应延迟构成;_metrics缺失时跳过)
        startup_metrics = getattr(self._r, "_metrics", None)
        if startup_metrics:
            with startup_metrics.start_timer("startup_ensure_sandbox"):
                await self._r._sandbox.ensure_sandbox()
            self._trace_startup("sandbox_ready")
            with startup_metrics.start_timer("startup_tools_init"):
                await asyncio.gather(
                    self._r._sync_skill_scripts_to_sandbox(),
                    self._r._a2a_tool.initialize(self._r._a2a_config),
                )
                await self._r._mcp_tool.initialize(self._r._mcp_config)
            self._trace_startup("tools_ready")
        else:
            await self._r._sandbox.ensure_sandbox()
            self._trace_startup("sandbox_ready")
            await asyncio.gather(
                self._r._sync_skill_scripts_to_sandbox(),
                self._r._a2a_tool.initialize(self._r._a2a_config),
            )
            await self._r._mcp_tool.initialize(self._r._mcp_config)
            self._trace_startup("tools_ready")

    # ---------- 技能脚本同步(薄委托到共用模块,runner与沙箱预热池共享) ----------

    async def sync_skill_scripts_to_sandbox(self) -> None:
        """增量同步技能脚本到沙箱环境(抽至skill_script_sync共用模块)

        预热池沙箱入池前后台预同步, 此处为任务启动路径的增量校验兜底:
        manifest(md5)比对无变更时零上传, 秒级通过; 有差异转后台补同步
        (defer_uploads, 不阻塞首响应——生产6822a22e实证全量上传6min39s黑洞)。
        """
        await sync_skill_scripts(
            self._r._sandbox,
            self._r._skill_tool._skill_service,
            self._r._agent_config.sandbox_skill_scripts_allowlist,
            defer_uploads=True,
        )

    async def build_local_skill_manifest(self) -> Dict[str, str]:
        """构建本地技能脚本manifest: {相对路径: md5}(委托共用模块)"""
        return await build_local_skill_manifest(
            self._r._skill_tool._skill_service,
            self._r._agent_config.sandbox_skill_scripts_allowlist,
        )

    async def read_remote_skill_manifest(self) -> Dict[str, str]:
        """读取沙箱中已有的技能脚本manifest,读取失败时返回空字典(降级为全量同步)"""
        return await read_remote_skill_manifest(self._r._sandbox)

    async def write_remote_skill_manifest(self, manifest: Dict[str, str]) -> None:
        """写入技能脚本manifest到沙箱

        Args:
            manifest: 清单数据
        """
        await write_remote_skill_manifest(self._r._sandbox, manifest)

    # ---------- 工具清理 ----------

    async def cleanup_tools(self) -> None:
        """清理MCP和A2A工具资源，确保在同一任务上下文中释放

        注意：该方法必须在初始化MCP/A2A的同一个asyncio Task中调用，
        否则anyio的cancel scope会检测到任务上下文切换并抛出RuntimeError。
        """
        try:
            if self._r._mcp_tool:
                await self._r._mcp_tool.cleanup()
        except Exception as e:
            logger.warning(f"Error while cleaning up MCP tool resources: {e}")
        try:
            if self._r._a2a_tool:
                await self._r._a2a_tool.manager.cleanup()
        except Exception as e:
            logger.warning(f"Error while cleaning up A2A tool resources: {e}")