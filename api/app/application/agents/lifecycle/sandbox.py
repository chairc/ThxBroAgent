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

"""沙箱生命周期 mixin：会话沙箱的 TTL 注册、取消、休眠与销毁。"""
import logging
from app.domain.ports.sandbox.sandbox import Sandbox
from typing import Optional

logger = logging.getLogger(__name__)


class SandboxLifecycleMixin:
    """沙箱生命周期 mixin：会话沙箱的 TTL 注册、取消、休眠与销毁。"""

    async def cancel_sandbox_ttl(self, session_id: str) -> None:
        """取消会话的沙箱延迟销毁任务（删除会话时调用）

        S4.1 TTL单轨化: 仅Redis ttl_manager路径(ZREM异步操作);
        管理器未注入(Redis不可用)时为空操作——孤儿清理器兜底回收沙箱。

        Args:
            session_id: 会话 ID
        """
        if self._ttl_manager:
            await self._ttl_manager.cancel(session_id)
            return
        logger.debug(f"session[{session_id}] TTL manager not injected, skipping TTL cancel (orphan cleaner fallback)")

    async def refresh_sandbox_ttl(self, session_id: str) -> bool:
        """重新登记会话沙箱TTL(复用沙箱/泄漏对账时调用)

        与 cancel 的区别: 复用沙箱不能只删队列条目,否则本轮若未走到
        收尾的 _schedule_sandbox_ttl(SSE 提前关闭/异常路径),该会话
        将永远不在任一队列中,容器永久泄漏。这里直接按当前时长重排。

        Returns:
            是否成功登记(管理器未注入时为 False)
        """
        if not self._ttl_manager:
            return False
        await self._schedule_sandbox_ttl(session_id)
        return True

    async def _get_session_sandbox(self, session_id: str) -> Optional[Sandbox]:
        """查询会话并获取其关联的沙箱实例(用于TTL休眠/销毁)

        独立UoW避免与chat()上下文共享连接,确保TTL后台任务不受chat取消影响
        """
        uow = self._uow_factory()
        async with uow:
            session = await uow.session.get_by_id(session_id)
        if not session or not session.sandbox_id:
            return None
        try:
            return await self._sandbox_cls.get(session.sandbox_id)
        except Exception as e:
            logger.warning(f"session[{session_id}] failed to acquire sandbox: {e}")
            return None

    async def _schedule_sandbox_ttl(self, session_id: str) -> None:
        """注册沙箱延迟销毁任务，在TTL超时后自动清理沙箱释放资源

        二级TTL策略(hibernate启用时):
        - 一级TTL(hibernate_ttl_seconds): pause冻结沙箱,释放CPU保留内存,可快速唤醒
        - 二级TTL(destroy_ttl_seconds): destroy销毁沙箱,释放内存防OOM

        S4.1 TTL单轨化: 仅Redis Sorted Set分布式TTL(多实例共享+重启不丢失)。
        历史的asyncio.Task进程内降级路径已删除——双轨曾在Redis模式下产生
        "cancel只取消进程内任务,复用沙箱仍被后台销毁"类竞态;
        ttl_manager未注入(Redis不可用属基础设施级故障)时不注册TTL,
        沙箱由预热池空闲回收与孤儿清理器(SandboxContainerCleaner)兜底。

        hibernate未启用时: 单级TTL(idle_ttl_seconds)直接销毁。

        每次任务完成或会话停止时调用。如果用户在TTL内发起新消息，
        refresh_sandbox_ttl()会按当前时长重排(而不是删除条目)，保证
        复用沙箱在使用中不被回收，同时保留兜底注销记录。
        """
        if not self._ttl_manager:
            logger.warning(
                f"session[{session_id}] TTL manager not injected, skipping TTL registration"
                f" (Redis unavailable is an infrastructure failure; sandbox relies on warm pool/orphan cleaner)"
            )
            return

        # 取消已有TTL(防重复注册导致旧任务仍触发)
        await self._ttl_manager.cancel(session_id)

        hibernate_ttl = self._sandbox_hibernate_ttl_seconds if self._sandbox_hibernate_enabled else 0
        destroy_ttl = self._sandbox_destroy_ttl_seconds if self._sandbox_hibernate_enabled else self._sandbox_idle_ttl_seconds
        await self._ttl_manager.schedule(
            session_id=session_id,
            hibernate_ttl_seconds=hibernate_ttl,
            destroy_ttl_seconds=destroy_ttl,
        )
        if hibernate_ttl > 0:
            logger.info(
                f"session[{session_id}] distributed TTL registered: "
                f"{hibernate_ttl}s then hibernate, {destroy_ttl}s then destroy"
            )
        else:
            logger.info(
                f"session[{session_id}] distributed TTL registered: "
                f"{destroy_ttl}s then destroy"
            )

    async def _destroy_session_sandbox(self, session_id: str) -> None:
        """销毁会话关联的沙箱并清除sandbox_id

        独立UoW避免与chat()上下文共享连接。
        作为TTL管理器的destroy_callback,由后台消费循环调用。

        P2.5销毁守卫: 销毁前对会话内未同步完成(SYNCING/PENDING)的文件做
        最后一轮强制同步(上限file_sync_finalize_timeout_seconds),
        残余无法挽救的显式标LOST,杜绝内容随沙箱静默蒸发(下载404)。
        """
        uow = self._uow_factory()
        async with uow:
            session = await uow.session.get_by_id(session_id)
        if not session or not session.sandbox_id:
            return
        # P2.5销毁守卫: 沙箱不可恢复前完成未同步文件的最后抢救
        if self._file_sync_worker is not None:
            try:
                saved = await self._file_sync_worker.finalize_session(session_id)
                if saved:
                    logger.info(f"session[{session_id}] destroy guard saved {saved} unsynced files")
            except Exception as e:
                # 守卫自身异常放行销毁: 沙箱TTL到期必须释放,防OOM误杀宿主
                logger.warning(f"session[{session_id}] file destroy guard error (allowing destroy): {e}")
        try:
            sandbox = await self._sandbox_cls.get(session.sandbox_id)
            if sandbox:
                await sandbox.destroy()
                logger.info(f"session[{session_id}] sandbox[{session.sandbox_id}] destroyed")
        except Exception as e:
            logger.warning(f"session[{session_id}] sandbox[{session.sandbox_id}] destroy failed: {e}")
        # 无论销毁是否成功,都清除sandbox_id(沙箱已不可用)
        async with uow:
            session.sandbox_id = None
            await uow.session.save(session)

    async def _hibernate_session_sandbox(self, session_id: str) -> None:
        """休眠会话关联的沙箱(pause释放CPU,保留内存)

        作为TTL管理器的hibernate_callback,由后台消费循环调用。
        独立UoW避免与chat()上下文共享连接。
        """
        sandbox = await self._get_session_sandbox(session_id)
        if sandbox:
            try:
                await sandbox.hibernate()
                logger.info(f"session[{session_id}] sandbox hibernated (pause), CPU released")
            except Exception as e:
                logger.warning(f"session[{session_id}] sandbox hibernate failed (non-blocking subsequent destroy): {e}")
