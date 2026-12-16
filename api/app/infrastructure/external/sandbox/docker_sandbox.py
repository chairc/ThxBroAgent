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

from app.domain.ports.sandbox.execution_env import (
    CLOUD_DOCKER_CAPABILITIES,
    ENV_TYPE_CLOUD_DOCKER,
    SandboxCapabilities,
)
from app.domain.ports.sandbox.sandbox import Sandbox
from app.infrastructure.external.sandbox.docker_sandbox_lifecycle import DockerSandboxLifecycleMixin
from app.infrastructure.external.sandbox.docker_sandbox_files import DockerSandboxFilesMixin
from app.infrastructure.external.sandbox.docker_sandbox_process import DockerSandboxProcessMixin

logger = logging.getLogger(__name__)

# S4.1 主机名→IP解析TTL缓存(替代alru_cache永久缓存):
# Swarm VIP变更/容器重建后60秒内自愈,避免持续命中已销毁容器的旧地址

# 健康校验节流窗口(秒): ensure_sandbox在窗口内复用健康结论跳过重复探测。
# 预热池入池健康校验与技能脚本预同步等路径会对同一沙箱密集触发ensure_sandbox,
# 全量探测(supervisor状态轮询+服务清单校验)单次达秒级, 窗口内复用结论
# 将重复开销压缩为零(首响应优化); hibernate即失效(冻结后服务必然无响应)。

# 沙箱创建并发控制: 信号量限制同时创建沙箱数量,防止惊群效应
# 懒初始化避免import时绑定事件循环(Python 3.10+ Semaphore不再绑定loop,仍保留懒初始化以支持配置热加载)






class DockerSandbox(
        DockerSandboxLifecycleMixin,
        DockerSandboxFilesMixin,
        DockerSandboxProcessMixin,
        Sandbox
):
    """基于Docker的沙箱服务"""

    # find_files 调用专用超时(秒)：覆盖默认 read=660s，避免 sandbox glob 挂起时
    # HTTP 请求等待 11 分钟导致会话卡死。sandbox 层已有 15s/30s glob 超时兜底，
    # 此处 30s 上限作为第二层防御，给 sandbox 异常情况留余量
    _FIND_FILES_TIMEOUT = 30

    # ensure_sandbox 自适应重试退避参数
    _BACKOFF_FACTOR = 1.4          # 指数退避因子: interval = base * factor^attempt
    _BACKOFF_JITTER_RATIO = 0.3    # 抖动比例: jitter = uniform(0, interval * ratio)
    _READ_TIMEOUT_BACKOFF_MULTIPLIER = 1.5  # 读超时(CPU过载)退避加成,给予更长恢复时间
    # HTTP 5xx 快速失败阈值: Supervisor连续返回5xx超过此值则判定进程崩溃(不可自愈),
    # 立即终止重试。3次≈15s(含退避),避免对崩溃的supervisor无意义重试40次(~4分钟)
    _HTTP_5XX_MAX_RETRIES = 3
    # ReadTimeout 快速失败阈值: app进程假死(TCP连接成功但HTTP无响应)时连续读超时超过此值,
    # 判定进程挂起(不可自愈),立即终止重试。2次≈30s(含超时+退避),
    # 配合_create_task的3次沙箱重建重试(3×30s=90s),在会话创建超时(120s)内最大化成功率
    _READ_TIMEOUT_MAX_RETRIES = 2

    def __init__(
            self,
            ip: Optional[str] = None,
            container_name: Optional[str] = None,
            api_token: Optional[str] = None,
    ) -> None:
        """构造函数，完成Docker沙箱扩展创建

        Args:
            ip: 沙箱IP或overlay网络内可解析的服务名
            container_name: 容器/服务名(作为沙箱唯一id)
            api_token: 沙箱API访问令牌(S2.1,创建时注入沙箱并写入标签;
                       非None时所有请求默认携带X-Sandbox-Token头)
        """
        default_headers = {"X-Sandbox-Token": api_token} if api_token else None
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=660.0, write=30.0, pool=30.0),
            headers=default_headers,
        )
        self._ip = ip
        self._container_name = container_name
        self._api_token = api_token
        self._base_url = f"http://{ip}:8080"
        self._vnc_url = f"ws://{ip}:5901"
        self._cdp_url = f"http://{ip}:9222"
        # 最近一次健康校验通过的monotonic时间戳(0=未校验/已失效), 供节流复用
        self._last_healthy_at = 0.0

    @property
    def id(self) -> str:
        """获取沙箱的唯一id，使用容器名字作为唯一id"""
        if not self._container_name:
            return "sandbox"
        return self._container_name

    @property
    def env_type(self) -> str:
        """执行环境类型: 云端 Docker 沙箱(双形态执行面声明,见 execution_env)"""
        return ENV_TYPE_CLOUD_DOCKER

    @property
    def capabilities(self) -> SandboxCapabilities:
        """执行环境能力清单: 与沙箱镜像实际预置一致(见 execution_env 基线)"""
        return CLOUD_DOCKER_CAPABILITIES

    @property
    def vnc_url(self) -> str:
        """返回沙箱的 VNC 访问地址

        Returns:
            str: VNC 地址
        """
        return self._vnc_url

    @property
    def cdp_url(self) -> str:
        """返回沙箱的 CDP 调试地址

        Returns:
            str: CDP 地址
        """
        return self._cdp_url






























