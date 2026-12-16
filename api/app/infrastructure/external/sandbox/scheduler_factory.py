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

"""沙箱调度后端工厂(单例 + 懒初始化)

根据 settings.sandbox_scheduler_mode 选择 Standalone/Swarm 后端。
单例语义确保整个进程共享同一后端实例(连接复用)。

懒初始化模式与 _get_sandbox_create_semaphore 一致(双重检查锁),
避免 import 时绑定事件循环,支持配置热加载与测试隔离。
"""
import asyncio
import logging
from typing import Optional

from app.infrastructure.external.sandbox.scheduler import SandboxScheduler
from app.infrastructure.external.sandbox.standalone_scheduler import StandaloneScheduler
from app.infrastructure.external.sandbox.swarm_scheduler import SwarmScheduler
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# 模块级单例(懒初始化)
_scheduler_singleton: Optional[SandboxScheduler] = None
_scheduler_init_lock = asyncio.Lock()


async def get_sandbox_scheduler() -> SandboxScheduler:
    """获取沙箱调度后端单例(懒初始化,双重检查锁)

    根据 settings.sandbox_scheduler_mode 选择:
    - "standalone": StandaloneScheduler(单机,默认,行为零变更)
    - "swarm": SwarmScheduler(多宿主,需先初始化Docker Swarm)

    Returns:
        SandboxScheduler: 调度后端单例
    Raises:
        ValueError: 未知的调度模式
    """
    global _scheduler_singleton
    if _scheduler_singleton is not None:
        return _scheduler_singleton

    async with _scheduler_init_lock:
        if _scheduler_singleton is None:
            settings = get_settings()
            mode = (settings.sandbox_scheduler_mode or "standalone").lower()

            if mode == "swarm":
                _scheduler_singleton = SwarmScheduler(settings)
                logger.info(
                    f"Sandbox scheduler backend: Swarm (multi-host, "
                    f"network={settings.sandbox_swarm_network})"
                )
            elif mode == "standalone":
                _scheduler_singleton = StandaloneScheduler(settings)
                logger.info("Sandbox scheduler backend: Standalone (single host)")
            else:
                raise ValueError(
                    f"未知的 sandbox_scheduler_mode: {mode} (支持: standalone/swarm)"
                )

    return _scheduler_singleton
