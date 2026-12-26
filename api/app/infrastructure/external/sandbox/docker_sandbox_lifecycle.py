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
import random
import socket
import time
from typing import Optional, Self

import httpx
from docker.models.resource import Model

from app.domain.ports.integration.browser import Browser
from app.domain.ports.llm.llm import LLM
from app.domain.agents.models.tool_result import ToolResult
from app.infrastructure.external.browser.playwright_browser import PlaywrightBrowser
from app.infrastructure.external.sandbox.scheduler_factory import get_sandbox_scheduler
from app.core import metrics
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# S4.1 主机名→IP解析TTL缓存(替代alru_cache永久缓存):
# Swarm VIP变更/容器重建后60秒内自愈,避免持续命中已销毁容器的旧地址
from app.infrastructure.external.sandbox.docker_sandbox_support import (
    _HEALTHY_CHECK_TTL_SECONDS,
    _HOSTNAME_CACHE_MAX_ENTRIES,
    _HOSTNAME_CACHE_TTL_SECONDS,
    _get_sandbox_create_semaphore,
    _hostname_ip_cache,
)

class DockerSandboxLifecycleMixin:
    """Docker 沙箱适配器的lifecycle职责。"""

    @classmethod
    async def _resolve_hostname_to_ip(cls, hostname: str) -> Optional[str]:
        """将docker容器主机/地址转换成ipv4格式数据

        S4.1: TTL缓存(60秒)替代原alru_cache永久缓存——Swarm VIP变更/
        容器重建后,过期IP最多存活60秒自动自愈,避免唤醒/工具调用
        持续命中已销毁容器的旧地址。缓存读写无锁(CPython GIL下
        字典操作原子,最坏情况为并发重复解析,结果幂等)。
        """
        cached = _hostname_ip_cache.get(hostname)
        if cached is not None and (time.monotonic() - cached[1]) < _HOSTNAME_CACHE_TTL_SECONDS:
            return cached[0]

        try:
            ip: Optional[str] = None
            # 1.首先解析传递的hostname是不是ip(无需缓存,直接返回)
            try:
                socket.inet_pton(socket.AF_INET, hostname)
                return hostname
            except OSError:
                pass

            # 2.使用socket获取地址信息(解析失败缓存None,防故障主机反复触发DNS查询)
            try:
                addr_info = socket.getaddrinfo(hostname, None, family=socket.AF_INET)
                if addr_info and len(addr_info) > 0:
                    ip = addr_info[0][4][0]
            except OSError as e:
                logger.error(f"Failed to resolve Docker container host address {hostname}: {str(e)}")

            # 写入TTL缓存(含解析失败结果)
            if len(_hostname_ip_cache) >= _HOSTNAME_CACHE_MAX_ENTRIES:
                _hostname_ip_cache.clear()
            _hostname_ip_cache[hostname] = (ip, time.monotonic())
            return ip
        except Exception as e:
            logger.error(f"Failed to resolve Docker container host address {hostname}: {str(e)}")
            return None

    @classmethod
    def _get_container_ip(cls, container: Model) -> str:
        """根据传递的容器获取ip信息"""
        # 1.获取inspect网络设置
        network_settings = container.attrs["NetworkSettings"]
        # 新版Docker Engine对仅挂自定义网络(非默认bridge)的容器,NetworkSettings
        # 不再提供顶层IPAddress字段,直接用[]取值抛KeyError:'IPAddress'。
        # 改用.get()空值后走下方Networks兜底(与swarm_scheduler._get_container_ip一致)。
        ip_address = network_settings.get("IPAddress")

        # 2.判断容器是否存在ip，如果不存在则从networks中获取
        if not ip_address and "Networks" in network_settings:
            networks = network_settings["Networks"]
            # 3.循环遍历每一项网络配置
            for _network_name, network_config in networks.items():
                if "IPAddress" in network_config and network_config["IPAddress"]:
                    ip_address = network_config["IPAddress"]
                    break

        return ip_address

    @classmethod
    async def _create_task(cls) -> Self:
        """创建沙箱容器的异步任务(委托调度后端)

        通过 scheduler_factory 获取调度后端(Standalone/Swarm),
        生成唯一名称并委托调度器创建容器/服务。
        调度器返回 SandboxInfo(含IP),此处构造 DockerSandbox 实例。

        注意: 保持类方法签名(兼容现有测试 mock),但改为async以支持异步调度器。
        """
        # 1.获取调度后端单例(Standalone/Swarm,由配置决定)
        scheduler = await get_sandbox_scheduler()

        # 2.生成唯一沙箱名称(调度器负责命名规则)
        container_name = scheduler.generate_name()

        # 3.委托调度器创建容器/服务(T3.2: 按配置路由规格档位),获取沙箱元信息
        profile = get_settings().sandbox_profile_routing
        info = await scheduler.create(container_name, profile=profile)
        if profile == "small":
            logger.info(f"Sandbox [{container_name}] created with small profile (light-task density tier)")

        # 4.构造DockerSandbox实例(IP可能为服务名,由overlay网络DNS解析)
        return cls(ip=info.ip, container_name=info.name, api_token=info.api_token)

    @classmethod
    async def create(cls) -> Self:
        """类方法，创建沙箱容器

        并发控制: 通过信号量限制同时创建沙箱的数量,防止并发会话惊群效应
        导致宿主机CPU争抢、supervisor服务启动缓慢最终ensure_sandbox超时失败。
        信号量在创建期间持有,容器启动后释放(ensure_sandbox由调用方后续执行)。
        """
        # 1.获取系统配置信息
        settings = get_settings()

        # 2.判断是否使用现成的沙箱
        if settings.sandbox_address:
            # 3.将沙箱主机/地址解析成ip
            ip = await cls._resolve_hostname_to_ip(settings.sandbox_address)
            return cls(ip=ip)

        # 4.并发控制: 信号量限制同时创建沙箱数量,串行化容器创建避免CPU争抢
        semaphore = await _get_sandbox_create_semaphore()
        async with semaphore:
            # 5.委托调度后端创建容器/服务(原asyncio.to_thread已由调度器内部处理)
            _start = time.monotonic()
            sandbox = await cls._create_task()
            metrics.sandbox_created(time.monotonic() - _start)
            return sandbox

    async def destroy(self) -> bool:
        """销毁当前的DockerSandbox实例

        资源清理分离: httpx客户端与调度后端各自独立try块,
        确保httpx关闭失败不阻断容器/服务清理(避免资源泄漏)。
        """
        # 1.关闭httpx客户端(失败不影响后续容器清理)
        if self.client:
            try:
                await self.client.aclose()
            except Exception as e:
                logger.warning(f"Failed to close httpx client: {str(e)}")

        # 2.委托调度后端销毁容器/服务
        if self._container_name:
            try:
                scheduler = await get_sandbox_scheduler()
                success = await scheduler.destroy(self._container_name)
                if not success:
                    logger.error(f"Failed to remove sandbox [{self._container_name}]")
                    return False
            except Exception as e:
                logger.error(f"Failed to remove sandbox [{self._container_name}]: {str(e)}")
                return False

        metrics.sandbox_destroyed()
        return True

    async def hibernate(self) -> None:
        """冻结沙箱(Cgroups freezer),释放CPU但保留内存

        并发优化: 替代destroy()用于空闲场景
        - pause: 0.1s,保留内存状态,唤醒后直接复用
        - destroy: 2~5s重建+10s初始化+LLM上下文重建

        异常不阻断: 休眠失败仅记录警告(沙箱有独立TTL兜底自动清理)
        """
        if not self._container_name:
            return
        # 失效健康结论: 冻结后supervisor必然无响应, 唤醒路径须重新全量探测
        # (休眠失败也一并失效——保守重探测无害, 复用过期结论有误放行风险)
        self._last_healthy_at = 0.0
        try:
            scheduler = await get_sandbox_scheduler()
            await scheduler.hibernate(self._container_name)
            metrics.sandbox_hibernated()
        except Exception as e:
            logger.warning(f"Sandbox [{self._container_name}] hibernate failed: {e}")

    async def wake(self) -> bool:
        """唤醒休眠的沙箱,恢复执行

        并发优化: 配合hibernate()使用,unpause恢复容器运行
        Returns: True=唤醒成功(容器运行且Supervisor健康), False=唤醒失败(容器不存在或Supervisor无响应)

        健康检查加固: 容器running≠Supervisor健康(OOM/崩溃可能导致容器在但服务死)。
        若仅检查容器状态而忽略Supervisor健康,会导致ensure_sandbox()无意义重试40次后中止。
        """
        if not self._container_name:
            return False
        try:
            # 1.委托调度后端执行容器级unpause(不含Supervisor健康检查)
            scheduler = await get_sandbox_scheduler()
            container_ready = await scheduler.wake(self._container_name)
            if not container_ready:
                logger.warning(f"Sandbox [{self._container_name}] wake failed: container not found or unpause failed")
                return False

            # 2.Supervisor健康检查(保留原有5xx快速失败逻辑)
            # 容器运行但Supervisor可能已崩溃(OOM等): 快速探测健康状态,
            # 避免ensure_sandbox 40次无意义重试(约2分钟)后才失败
            if not await self._check_supervisor_health():
                logger.warning(
                    f"Sandbox [{self._container_name}] container running but Supervisor unresponsive, marked unavailable"
                )
                return False
            metrics.sandbox_woken()
            # 唤醒即健康(容器运行+Supervisor探测通过): 登记节流结论,
            # 后续ensure_sandbox在TTL窗口内免重复探测
            self._last_healthy_at = time.monotonic()
            return True
        except Exception as e:
            logger.warning(f"Sandbox [{self._container_name}] wake failed: {e}")
            return False

    async def _check_supervisor_health(self) -> bool:
        """快速探测Supervisor服务是否响应(单次请求,短超时)

        用于wake()时验证沙箱可用性: 容器running≠Supervisor健康
        (OOM/崩溃可能导致容器仍在running状态但内部服务已死)
        Returns: True=Supervisor响应, False=无响应
        """
        try:
            settings = get_settings()
            response = await self.client.get(
                f"{self._base_url}/api/supervisor/status",
                timeout=httpx.Timeout(
                    connect=settings.sandbox_status_connect_timeout,
                    read=settings.sandbox_status_read_timeout,
                    write=5.0,
                    pool=5.0,
                ),
            )
            return response.status_code == 200
        except Exception:
            return False

    async def _container_exists(self) -> bool:
        """检查沙箱容器/服务是否仍然存在

        用于ensure_sandbox()首次连接失败时快速判定沙箱是否已被回收,
        避免对已不存在的沙箱进行40次无意义重试。
        委托调度后端的exists()方法(Standalone查容器/Swarm查服务)。
        """
        if not self._container_name:
            return False
        try:
            scheduler = await get_sandbox_scheduler()
            return await scheduler.exists(self._container_name)
        except Exception:
            return False

    @classmethod
    async def get(cls, id: str) -> Optional[Self]:
        """按 ID 获取沙箱实例

        Args:
            id: 沙箱 ID

        Returns:
            Sandbox | None: 沙箱实例；不存在返回 None
        """
        # 1.先获取系统配置并判断是否直连沙箱
        settings = get_settings()
        if settings.sandbox_address:
            try:
                ip = await cls._resolve_hostname_to_ip(settings.sandbox_address)
                return cls(ip=ip, container_name=id)
            except Exception as e:
                logger.error(f"Failed to resolve sandbox address: {str(e)}")
                return None

        try:
            # 2.委托调度后端查询沙箱(Standalone查容器/Swarm查服务)
            scheduler = await get_sandbox_scheduler()
            info = await scheduler.get(id)

            if info is None:
                logger.warning(f"Sandbox [{id}] not found (may have been destroyed)")
                return None

            if not info.ip:
                logger.warning(f"Sandbox [{id}] exists but IP not ready")
                return None

            return cls(ip=info.ip, container_name=info.name, api_token=info.api_token)
        except Exception as e:
            logger.error(f"Unknown error while getting sandbox: {str(e)}")
            return None

    async def get_browser(
            self,
            llm: Optional[LLM] = None,
            multimodal_llm: Optional[LLM] = None,
    ) -> Browser:
        """获取沙箱内的浏览器实例

        Args:
            llm: 文本 LLM，用于长页面摘要
            multimodal_llm: 多模态 LLM，用于视觉点击兜底

        Returns:
            Browser: 浏览器实例
        """
        return PlaywrightBrowser(self.cdp_url, llm=llm, multimodal_llm=multimodal_llm)

    async def ensure_sandbox(self) -> None:
        """确保沙箱一定存在/服务全部都开启了才执行后续步骤

        自适应重试策略(优化):
        - 连接拒绝(ConnectError): 沙箱容器仍在启动,使用短间隔快速重试
        - 读超时(ReadTimeout): supervisor HTTP服务接受连接但无法响应(CPU过载),
          使用指数退避给予恢复时间,避免高并发下持续争抢CPU
        - 服务未就绪: 正常指数退避等待服务启动
        - 指数退避 + 随机抖动: 避免多个沙箱同步重试形成惊群效应

        超时设计: supervisor状态检查使用独立短超时(配置可调),
        不复用self.client的read=660s长超时(该超时为shell_execute等长命令设计)。
        """
        # 0.节流: TTL窗口内已有健康结论(wake/上次校验登记)直接复用,
        # 跳过全量探测——预热入池/技能预同步等密集调用路径零重复开销
        if self._last_healthy_at and (
                time.monotonic() - self._last_healthy_at < _HEALTHY_CHECK_TTL_SECONDS):
            logger.debug(f"Sandbox [{self._container_name}] reusing throttled health result, skipping repeated probe")
            return
        # 1.从配置读取重试参数(支持.env/环境变量覆盖)
        settings = get_settings()
        max_retries = settings.sandbox_status_max_retries
        base_interval = settings.sandbox_status_base_interval
        max_interval = settings.sandbox_status_max_interval
        # supervisor状态检查专用短超时(不使用self.client的660s read超时)
        status_timeout = httpx.Timeout(
            connect=settings.sandbox_status_connect_timeout,
            read=settings.sandbox_status_read_timeout,
            write=5.0,
            pool=5.0,
        )

        # 2.连续5xx计数: Supervisor进程崩溃信号(OOM/内部错误),不可自愈,快速失败
        consecutive_5xx = 0
        # 连续ReadTimeout计数: app进程假死信号(TCP连接成功但HTTP无响应),不可自愈,快速失败
        consecutive_read_timeout = 0

        # 3.循环请求获取supervisor状态并判断服务是否正常
        for attempt in range(max_retries):
            try:
                # 3.调用client客户端向沙箱发起api请求获取状态(使用短超时)
                response = await self.client.get(
                    f"{self._base_url}/api/supervisor/status",
                    timeout=status_timeout,
                )
                response.raise_for_status()
                # HTTP 200: supervisor HTTP层正常,重置快速失败计数器
                consecutive_5xx = 0
                consecutive_read_timeout = 0

                # 4.将响应结果转换为ToolResult
                tool_result = ToolResult.from_sandbox(**response.json())

                # 5.判断是否执行成功
                if not tool_result.success:
                    logger.warning(
                        f"Supervisor process status check failed (attempt {attempt + 1}/{max_retries}): "
                        f"{tool_result.message}"
                    )
                    await self._sleep_with_backoff(attempt, base_interval, max_interval, "status_failed")
                    continue

                # 6.读取services数据并判断
                services = tool_result.data or []
                if not services:
                    logger.warning(f"No services found in Supervisor process (attempt {attempt + 1}/{max_retries})")
                    await self._sleep_with_backoff(attempt, base_interval, max_interval, "no_services")
                    continue

                # 7.循环遍历所有服务并判断是否全部正常运行
                all_running = True
                non_running_services = []
                for service in services:
                    service_name = service.get("name", "unknown")
                    state_name = service.get("statename", "")
                    exit_status = service.get("exitstatus", 0)

                    # 8.判断服务状态: RUNNING 正常; EXITED+exitstatus=0 视为一次性程序正常完成
                    # (如 python-warmup 预热程序, autorestart=false, 退出码 0 表示成功)
                    # 其他状态(STARTING/BACKOFF/FATAL/STOPPING/UNKNOWN 等)视为未就绪
                    is_running = state_name == "RUNNING"
                    is_completed_oneshot = state_name == "EXITED" and exit_status == 0
                    if not (is_running or is_completed_oneshot):
                        all_running = False
                        non_running_services.append(f"{service_name}({state_name})")

                # 9.判断是否所有服务都启动
                if all_running:
                    logger.info("All Sandbox Supervisor process services are running normally")
                    # 登记健康结论, 节流窗口内的后续ensure_sandbox免重复探测
                    self._last_healthy_at = time.monotonic()
                    return
                else:
                    logger.info(
                        f"Waiting for Sandbox Supervisor process services to start (attempt {attempt + 1}/{max_retries}), "
                        f"services not yet running: {non_running_services}"
                    )
                    await self._sleep_with_backoff(attempt, base_interval, max_interval, "services_starting")
            except httpx.ConnectError as e:
                # 连接拒绝: 沙箱容器仍在启动,supervisor HTTP服务尚未监听
                # 使用短间隔快速重试,容器启动通常只需1~3秒
                # 每次连接失败时检查容器是否存在,避免对已销毁容器无意义重试40次
                # (仅Docker容器模式生效,直连IP模式无container_name跳过此检查)
                # 注意: 不限attempt==0,因为容器可能在重试途中被OOM/TTL回收
                # (如先返回5xx,容器崩溃后转为ConnectError,此时attempt已>0)
                if self._container_name and not await self._container_exists():
                    logger.error(
                        f"Sandbox container [{self._container_name}] not found, aborting retry (container may have been reclaimed)"
                    )
                    raise Exception(
                        f"沙箱容器[{self._container_name}]已被销毁,无法确保Sandbox Supervisor状态"
                    )
                logger.warning(
                    f"Sandbox Supervisor service not started - connection refused (attempt {attempt + 1}/{max_retries}): {str(e)}"
                )
                await asyncio.sleep(base_interval)
            except httpx.ConnectTimeout as e:
                # 连接超时: 网络不通或容器仍在初始化网络栈
                # 每次连接超时时检查容器是否存在(与ConnectError同理,不限attempt==0)
                if self._container_name and not await self._container_exists():
                    logger.error(
                        f"Sandbox container [{self._container_name}] not found, aborting retry (container may have been reclaimed)"
                    )
                    raise Exception(
                        f"沙箱容器[{self._container_name}]已被销毁,无法确保Sandbox Supervisor状态"
                    )
                logger.warning(
                    f"Sandbox Supervisor connection timed out (attempt {attempt + 1}/{max_retries}): {str(e)}"
                )
                await asyncio.sleep(base_interval)
            except httpx.ReadTimeout as e:
                # 读超时: HTTP服务接受连接但无法响应(app进程假死/CPU过载)
                # 快速失败: 连续ReadTimeout超过阈值则判定app进程挂起(不可自愈),
                # 立即终止重试,避免40次无意义重试(~13分钟)导致会话创建超时
                consecutive_read_timeout += 1
                if consecutive_read_timeout >= self._READ_TIMEOUT_MAX_RETRIES:
                    logger.error(
                        f"Sandbox [{self._container_name}] Supervisor read timed out {consecutive_read_timeout} times "
                        f"consecutively, app process assumed hung, aborting retry (sandbox rebuild required)"
                    )
                    raise Exception(
                        f"沙箱Supervisor服务无响应(连续{consecutive_read_timeout}次ReadTimeout),"
                        f"app进程可能假死,需重建沙箱"
                    )
                logger.warning(
                    f"Sandbox Supervisor response timed out - possible CPU overload (attempt {attempt + 1}/{max_retries}, "
                    f"consecutive read timeouts={consecutive_read_timeout}): {str(e)}"
                )
                await self._sleep_with_backoff(
                    attempt, base_interval * self._READ_TIMEOUT_BACKOFF_MULTIPLIER,
                    max_interval, "read_timeout",
                )
            except httpx.HTTPStatusError as e:
                # Supervisor HTTP层返回错误状态码(raise_for_status触发)
                status_code = e.response.status_code
                if 500 <= status_code < 600:
                    # 5xx: Supervisor进程内部崩溃(OOM/XML-RPC错误等),不可自愈
                    # 连续5xx超过阈值则快速失败,避免40次无意义重试(~4分钟卡死)
                    consecutive_5xx += 1
                    if consecutive_5xx >= self._HTTP_5XX_MAX_RETRIES:
                        logger.error(
                            f"Sandbox [{self._container_name}] Supervisor returned HTTP {status_code} "
                            f"{consecutive_5xx} times consecutively, process crash detected, aborting retry"
                        )
                        raise Exception(
                            f"沙箱Supervisor服务崩溃(HTTP {status_code}),"
                            f"连续{consecutive_5xx}次5xx错误,需重建沙箱"
                        )
                    logger.warning(
                        f"Sandbox Supervisor returned HTTP {status_code} - service error "
                        f"(attempt {attempt + 1}/{max_retries}, consecutive 5xx={consecutive_5xx})"
                    )
                else:
                    # 4xx客户端错误: 请求格式/路由问题,重试不可恢复,立即失败
                    logger.error(
                        f"Sandbox [{self._container_name}] Supervisor returned HTTP {status_code}, "
                        f"client error unrecoverable, aborting retry"
                    )
                    raise Exception(
                        f"沙箱Supervisor返回HTTP {status_code}客户端错误,不可恢复"
                    )
                await self._sleep_with_backoff(attempt, base_interval, max_interval, "http_5xx")
            except Exception as e:
                logger.warning(
                    f"Unable to confirm Sandbox Supervisor process status (attempt {attempt + 1}/{max_retries}): {str(e)}"
                )
                await self._sleep_with_backoff(attempt, base_interval, max_interval, "other")

        # 经过max_retries次监测后还无法确认则抛出异常
        logger.error(f"Unable to confirm Sandbox Supervisor status after {max_retries} attempts")
        raise Exception(f"在经过{max_retries}次尝试后仍无法确认Sandbox Supervisor状态信息")

    @staticmethod
    async def _sleep_with_backoff(
            attempt: int,
            base_interval: float,
            max_interval: float,
            reason: str,
    ) -> None:
        """指数退避 + 随机抖动等待

        公式: interval = min(base * _BACKOFF_FACTOR^attempt, max) + jitter(0~interval*_BACKOFF_JITTER_RATIO)
        抖动避免多个沙箱同步重试形成惊群效应,分散CPU争抢。

        Args:
            attempt: 当前重试次数(0-based)
            base_interval: 基础间隔(秒)
            max_interval: 退避上限(秒)
            reason: 等待原因(用于debug日志)
        """
        # 延迟导入: docker_sandbox 依赖本 mixin, 模块级导入会形成循环
        from app.infrastructure.external.sandbox.docker_sandbox import DockerSandbox

        interval = min(base_interval * (DockerSandbox._BACKOFF_FACTOR ** attempt), max_interval)
        jitter = random.uniform(0, interval * DockerSandbox._BACKOFF_JITTER_RATIO)
        total = interval + jitter
        logger.debug(f"Backoff wait {total:.1f}s (base={base_interval}, attempt={attempt}, reason={reason})")
        await asyncio.sleep(total)

