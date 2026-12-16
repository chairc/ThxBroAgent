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

"""沙箱调度后端协议与数据结构

将 DockerSandbox 的"容器生命周期管理"职责抽象为 SandboxScheduler 接口,
支持 Standalone(单机)和 Swarm(多宿主)两种调度后端,配置驱动切换。

设计原则:
- 调度器只管容器/服务生命周期(create/get/destroy/hibernate/wake/exists)
- 沙箱HTTP代理(httpx工具调用)和Supervisor健康检查仍由DockerSandbox负责
- 调用方(DockerSandbox)通过 scheduler_factory 获取单例,零侵入
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Protocol, runtime_checkable


@dataclass(frozen=True)
class SandboxInfo:
    """调度后端返回的沙箱元信息(供 DockerSandbox 构造实例)

    Attributes:
        name: 容器名/服务名(作为 sandbox.id,如 sandbox-a1b2c3d4)
        ip: IPv4地址(None表示尚未就绪,需等待启动完成)
        state: 当前状态(running/paused/exited/creating)
        created_at: 创建时间(用于年龄过滤与审计)
        api_token: 沙箱API访问令牌(None=未启用令牌认证)
    """
    name: str
    ip: Optional[str]
    state: str = "running"
    created_at: Optional[datetime] = None
    api_token: Optional[str] = None


@runtime_checkable
class SandboxScheduler(Protocol):
    """沙箱调度后端协议(Standalone/Swarm 共同实现)

    所有方法均为async(适配DockerSandbox的异步调用模式)。
    实现类应确保:
    - create: 创建并返回沙箱元信息(IP可能为None,由调用方后续ensure_sandbox确认就绪)
    - get: 查询现有沙箱,不存在返回None
    - destroy: 强制销毁(无论状态),返回是否成功
    - hibernate: pause冻结(失败仅记录不抛异常,沙箱有TTL兜底)
    - wake: 仅容器级unpause(不含Supervisor健康检查,后者由DockerSandbox.wake()负责)
    - exists: 快速存在性检查(用于ensure_sandbox早停,避免无意义重试)
    """

    async def create(self, name: str, profile: str = "standard") -> SandboxInfo:
        """按预定配置创建沙箱实例

        Args:
            name: 沙箱名称(由调用方生成,保证幂等可追溯)
            profile: 资源规格档位(T3.2): standard=2G/2核/512pids(默认,零行为变化),
                small=512M/1核/256pids(轻任务密度档,shell稳态pids~21的12倍冗余)
        Returns:
            SandboxInfo: 包含名称、IP(可能None)、状态
        Raises:
            Exception: 创建失败(镜像不存在/资源不足/网络错误等)
        """
        ...

    async def get(self, name: str) -> Optional[SandboxInfo]:
        """按名查询沙箱

        Args:
            name: 沙箱名称
        Returns:
            SandboxInfo: 存在则返回(含最新IP和状态),不存在返回None
        """
        ...

    async def destroy(self, name: str) -> bool:
        """强制销毁沙箱(幂等,不存在视为成功)

        Args:
            name: 沙箱名称
        Returns:
            bool: 销毁成功返回True,失败返回False
        """
        ...

    async def hibernate(self, name: str) -> None:
        """休眠指定沙箱

        Args:
            name: 沙箱名称
        """
        ...

    async def wake(self, name: str) -> bool:
        """唤醒休眠的沙箱(容器级unpause)

        Returns:
            bool: True=容器级唤醒成功(不代表Supervisor健康),
                  False=容器不存在或unpause失败
        """
        ...

    async def exists(self, name: str) -> bool:
        """快速存在性检查(用于ensure_sandbox早停)

        Returns:
            bool: 沙箱存在返回True,不存在返回False
        """
        ...
