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
import asyncio
import logging
from typing import Optional


from app.core.config import get_settings

logger = logging.getLogger(__name__)

# S4.1 主机名→IP解析TTL缓存(替代alru_cache永久缓存):
# Swarm VIP变更/容器重建后60秒内自愈,避免持续命中已销毁容器的旧地址
_HOSTNAME_CACHE_TTL_SECONDS = 60

_HOSTNAME_CACHE_MAX_ENTRIES = 128

_hostname_ip_cache: dict[str, tuple[Optional[str], float]] = {}

_HEALTHY_CHECK_TTL_SECONDS = 30

_sandbox_create_semaphore: Optional[asyncio.Semaphore] = None

_sandbox_sem_init_lock = asyncio.Lock()

async def _get_sandbox_create_semaphore() -> asyncio.Semaphore:
    """获取沙箱创建信号量(懒初始化,双重检查锁)"""
    global _sandbox_create_semaphore
    if _sandbox_create_semaphore is not None:
        return _sandbox_create_semaphore
    async with _sandbox_sem_init_lock:
        if _sandbox_create_semaphore is None:
            settings = get_settings()
            _sandbox_create_semaphore = asyncio.Semaphore(settings.sandbox_create_max_concurrency)
            logger.info(
                f"Sandbox creation concurrency limit enabled: max_concurrency={settings.sandbox_create_max_concurrency}"
            )
    return _sandbox_create_semaphore

__all__ = [name for name in globals() if name.startswith("_")]
