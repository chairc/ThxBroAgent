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

"""Q4 mcp_event常驻订阅器: 为存在启用mcp_event任务的MCP服务维持长连接

职责:
- 周期reconcile: DB中启用mcp_event任务订阅的服务名 ∩ MCP配置中启用的服务
- 为每个目标服务在独立Task内建立常驻会话(复用MCPClientManager的传输/鉴权/故障隔离)
- 服务端推送通知经MCPEventBus扇出到AutomationService.trigger_mcp_event

多副本语义: 各副本独立订阅,同一通知的重复触发由trigger_mcp_event内的
Redis SET NX去重键拦截,不依赖订阅侧选主。

边界:
- user_api_key策略为按用户签发的个人凭证,常驻共享连接无法代表任一用户,
  直接跳过并在日志中明示(该服务的事件任务不会触发)
- 连接失败按指数退避重试,连接成功后周期心跳探测;订阅集合变化时优雅断开重连
"""
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from app.domain.app_config.models.app_config import (
    AutomationConfig,
    MCPConfig,
    MCPServerAuthScheme,
    MCPServerConfig,
)
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.agents.core.mcp_event_bus import MCPEventBus, get_mcp_event_bus

logger = logging.getLogger(__name__)

# 重连退避(秒): 首次5s,逐次翻倍至上限,成功后复位
_RECONNECT_BASE_SECONDS = 5
_RECONNECT_MAX_SECONDS = 300
# 已连接会话的心跳探测周期(秒): 探测失败即断开重连
_HEALTH_PROBE_SECONDS = 300
# 停止订阅时等待任务优雅退出的上限(秒),超时强制取消
_STOP_TIMEOUT_SECONDS = 15

# 服务名→MCP配置 的加载函数(DB为配置真相源)
MCPConfigLoader = Callable[[], Awaitable[MCPConfig]]
# 事件处理函数(由 bootstrap 注入,生产为 AutomationService.trigger_mcp_event)
EventPublisher = Callable[[str, str, Dict[str, Any]], Awaitable[Any]]
# 单服务MCP客户端管理器工厂(测试注入替身)
ManagerFactory = Callable[[MCPConfig], Any]


def _default_manager_factory(mcp_config: MCPConfig) -> Any:
    """构建常驻订阅专用的MCP客户端管理器(复用传输/鉴权/超时实现)

    user_api_key策略依赖具体用户身份,常驻连接不注入该provider;
    该策略服务在_reconcile阶段即被跳过,不会走到这里。
    """
    from app.domain.agents.tools.mcp import MCPClientManager
    from app.application.identity.token.service import get_mcp_service_token_service

    return MCPClientManager(
        mcp_config=mcp_config,
        service_token_provider=get_mcp_service_token_service().get_valid_token,
    )


@dataclass
class _Subscription:
    """单个MCP服务的常驻订阅句柄"""
    server_name: str
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: Optional[asyncio.Task] = None
    connected: bool = False


class MCPEventSubscriber:
    """MCP事件常驻订阅器(进程级单例,由lifespan启停)"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            config: AutomationConfig,
            mcp_config_loader: MCPConfigLoader,
            event_publisher: EventPublisher,
            manager_factory: Optional[ManagerFactory] = None,
            event_bus: Optional[MCPEventBus] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._config = config
        self._mcp_config_loader = mcp_config_loader
        self._event_publisher = event_publisher
        self._manager_factory = manager_factory or _default_manager_factory
        self._bus = event_bus or get_mcp_event_bus()
        self._subscriptions: Dict[str, _Subscription] = {}
        self._run_task: Optional[asyncio.Task] = None
        self._stopping: Optional[asyncio.Event] = None
        self._subscribed_bus = False

    @property
    def reconcile_interval_seconds(self) -> int:
        """reconcile周期(秒)"""
        return getattr(self._config, "mcp_event_reconcile_seconds", 60)

    def subscribed_servers(self) -> Set[str]:
        """当前持有订阅句柄的服务名集合(可观测/测试用)"""
        return set(self._subscriptions.keys())

    def connected_servers(self) -> Set[str]:
        """当前已建立会话的服务名集合(可观测/测试用)"""
        return {
            name for name, sub in self._subscriptions.items() if sub.connected
        }

    async def start(self) -> None:
        """启动常驻订阅(配置关闭或已启动时幂等返回)"""
        if not getattr(self._config, "mcp_event_subscriber_enabled", True):
            logger.info("MCP event resident subscriber disabled (mcp_event_subscriber_enabled=false)")
            return
        if self._run_task is not None and not self._run_task.done():
            return
        self._stopping = asyncio.Event()
        if not self._subscribed_bus:
            self._bus.subscribe(self._on_notification)
            self._subscribed_bus = True
        self._run_task = asyncio.create_task(
            self._run_loop(self._stopping), name="mcp-event-subscriber",
        )
        logger.info(
            f"MCP event resident subscriber started (reconcile interval {self.reconcile_interval_seconds}s)"
        )

    async def stop(self) -> None:
        """停止常驻订阅: 先停reconcile循环,再逐个优雅断开连接"""
        if self._stopping is not None:
            self._stopping.set()
        for server_name in list(self._subscriptions.keys()):
            await self._stop_subscription(server_name)
        run_task = self._run_task
        self._run_task = None
        if run_task is not None:
            run_task.cancel()
            await asyncio.gather(run_task, return_exceptions=True)
        if self._subscribed_bus:
            self._bus.unsubscribe(self._on_notification)
            self._subscribed_bus = False
        self._update_metrics()
        logger.info("MCP event resident subscriber stopped")

    async def _run_loop(self, stopping: asyncio.Event) -> None:
        """reconcile主循环(单轮异常不终止订阅)"""
        while not stopping.is_set():
            try:
                await self.reconcile()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"MCP event subscription reconcile error (retry next cycle): {e}")
            try:
                await asyncio.wait_for(
                    stopping.wait(), timeout=self.reconcile_interval_seconds,
                )
            except asyncio.TimeoutError:
                continue

    async def reconcile(self) -> None:
        """对齐订阅集合: 新任务订阅的服务建立连接,取消订阅的服务断开"""
        targets = await self._load_targets()
        desired = set(targets.keys())

        for server_name in list(self._subscriptions.keys()):
            if server_name not in desired:
                logger.info(f"MCP service[{server_name}] no longer subscribed by mcp_event tasks, disconnecting resident connection")
                await self._stop_subscription(server_name)

        for server_name, server_config in targets.items():
            if server_name in self._subscriptions:
                continue
            self._start_subscription(server_name, server_config)

        self._update_metrics()

    async def _load_targets(self) -> Dict[str, MCPServerConfig]:
        """加载需要订阅的服务配置(DB订阅集合 ∩ MCP启用配置)"""
        async with self._uow_factory() as uow:
            names: List[str] = await uow.scheduled_task.list_mcp_event_server_names()
        if not names:
            return {}
        try:
            mcp_config = await self._mcp_config_loader()
        except Exception as e:
            logger.warning(f"failed to load MCP config (skipping subscription this cycle): {e}")
            return {}

        targets: Dict[str, MCPServerConfig] = {}
        for name in names:
            server_config = mcp_config.mcpServers.get(name)
            if server_config is None:
                logger.warning(
                    f"MCP service subscribed by mcp_event task[{name}] not found in MCP config, cannot subscribe"
                )
                continue
            if not server_config.enabled:
                logger.warning(f"MCP service[{name}] disabled, mcp_event tasks will not trigger")
                continue
            if server_config.resolved_auth_scheme == MCPServerAuthScheme.USER_API_KEY:
                logger.warning(
                    f"MCP service[{name}] uses user_api_key strategy (issued per user),"
                    f" resident subscription cannot represent user identity, skipped (mcp_event tasks for this service will not trigger)"
                )
                continue
            targets[name] = server_config
        return targets

    def _start_subscription(
            self, server_name: str, server_config: MCPServerConfig,
    ) -> None:
        """为单个服务启动常驻订阅Task"""
        subscription = _Subscription(server_name=server_name)
        subscription.task = asyncio.create_task(
            self._serve(server_name, server_config, subscription),
            name=f"mcp-event-subscribe:{server_name}",
        )
        self._subscriptions[server_name] = subscription
        logger.info(f"MCP service[{server_name}] resident subscription started")

    async def _stop_subscription(self, server_name: str) -> None:
        """优雅停止单个服务订阅(超时强制取消)"""
        subscription = self._subscriptions.pop(server_name, None)
        if subscription is None:
            return
        subscription.stop_event.set()
        task = subscription.task
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=_STOP_TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                logger.warning(f"MCP service[{server_name}] subscription stop timed out, force cancelling")
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"MCP service[{server_name}] subscription stop error (ignored): {e}")

    async def _serve(
            self,
            server_name: str,
            server_config: MCPServerConfig,
            subscription: _Subscription,
    ) -> None:
        """单服务常驻会话生命周期(连接→心跳保活→断开重连退避)

        连接与清理必须在本Task内完成(anyio要求context进出同Task)。
        """
        backoff = _RECONNECT_BASE_SECONDS
        while not subscription.stop_event.is_set():
            manager = None
            try:
                manager = self._manager_factory(
                    MCPConfig(mcpServers={server_name: server_config}),
                )
                await manager.initialize()
                if server_name not in manager.get_active_servers():
                    raise RuntimeError("常驻MCP会话未建立")
                subscription.connected = True
                backoff = _RECONNECT_BASE_SECONDS
                self._update_metrics()
                logger.info(f"MCP service[{server_name}] resident subscription connected")
                await self._wait_until_stopped_or_unhealthy(
                    server_name, manager, subscription.stop_event,
                )
            except asyncio.CancelledError:
                raise
            except Exception as e:
                subscription.connected = False
                logger.warning(f"MCP service[{server_name}] resident subscription connection failed (will retry): {e}")
            finally:
                subscription.connected = False
                if manager is not None:
                    try:
                        await manager.cleanup()
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        logger.warning(
                            f"MCP service[{server_name}] resident session cleanup error (ignored): {e}"
                        )
                self._update_metrics()

            if subscription.stop_event.is_set():
                break
            await self._sleep_or_stop(backoff, subscription.stop_event)
            backoff = min(backoff * 2, _RECONNECT_MAX_SECONDS)

    async def _wait_until_stopped_or_unhealthy(
            self, server_name: str, manager: Any, stop_event: asyncio.Event,
    ) -> None:
        """等待停止信号;心跳周期到期时探测会话,失败则抛错触发重连"""
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=_HEALTH_PROBE_SECONDS)
                return
            except asyncio.TimeoutError:
                healthy = await manager.ping(server_name)
                if not healthy:
                    raise RuntimeError("常驻MCP会话心跳失败")

    @staticmethod
    async def _sleep_or_stop(seconds: float, stop_event: asyncio.Event) -> None:
        """退避等待(期间收到停止信号立即返回)"""
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass

    async def _on_notification(
            self, server_name: str, method: str, payload: Dict[str, Any],
    ) -> None:
        """总线通知回调: 交给自动化服务分发(异常不回流总线)"""
        try:
            await self._event_publisher(server_name, method, payload)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"MCP event dispatch failed (server={server_name}, method={method}): {e}")

    def _update_metrics(self) -> None:
        """更新订阅服务数指标(指标异常不影响订阅)"""
        try:
            from app.core.metrics import AUTOMATION_MCP_EVENT_SUBSCRIBERS

            AUTOMATION_MCP_EVENT_SUBSCRIBERS.labels(state="desired").set(
                len(self._subscriptions)
            )
            AUTOMATION_MCP_EVENT_SUBSCRIBERS.labels(state="connected").set(
                len(self.connected_servers())
            )
        except Exception as e:
            logger.debug(f"failed to update MCP event subscription metrics (ignored): {e}")
