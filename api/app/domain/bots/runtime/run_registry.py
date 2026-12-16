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

"""Q3 Bot运行注册表 - 委派实例的心跳/终态/深度反查/stale清理

定位: 每次A2A出站委派都是一个"Bot运行实例",注册表回答四个问题:
1) 这个实例还活着吗(心跳)
2) 它最终成功还是失败(终态标记)
3) 它处在多深的委派链上(父链反查,超限禁止继续委派)
4) 已经静默超时的实例怎么收口(stale自动清理)

存储: Redis(跨副本共享),键 agent:botrun:{run_id} 带TTL自清理,
活跃集合 agent:botrun:active 供stale扫描;Redis不可用时降级进程内字典,
仅本副本可查(委派主链路不因此阻断,深度护栏仍按本地记录生效)。
"""
import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple


logger = logging.getLogger(__name__)

# 委派链最大深度(根会话=0,第一层委派=1;超过即拒绝,防A2A回环无限套娃)
MAX_DELEGATION_DEPTH = 3
# 运行实例记录TTL(与异步句柄/溢出句柄同量级,到期自清理)
_RUN_TTL_SECONDS = 24 * 3600
# 心跳间隔(委派执行期间由心跳任务按此周期刷新)
HEARTBEAT_INTERVAL_SECONDS = 30
# stale判定: 超过该时长无心跳视为失联
STALE_IDLE_SECONDS = 10 * 60

STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_TERMINATED = "terminated"
_TERMINAL_STATUSES = (STATUS_COMPLETED, STATUS_FAILED, STATUS_TERMINATED)

_KEY_PREFIX = "agent:botrun:"
_ACTIVE_KEY = "agent:botrun:active"
_CHILDREN_PREFIX = "agent:botrun:children:"
# 进程内降级字典上限(仅兜底,超限淘汰最旧记录)
_LOCAL_MAX = 512


class BotRunRegistry:
    """Bot运行实例注册表(Redis优先,失败降级本副本内存)"""

    def __init__(self, redis_supplier=None) -> None:
        self._local: Dict[str, Dict[str, Any]] = {}
        self._redis_supplier = redis_supplier

    def _get_redis_client(self):
        """获取 Redis 原始客户端(由 bootstrap 注入供应商,领域层不依赖基础设施)"""
        if self._redis_supplier is None:
            raise RuntimeError("BotRunRegistry 未注入 Redis 供应商")
        return self._redis_supplier().client

    # ==================== 对外能力 ====================

    async def prepare_delegation(
        self, session_id: str, bot_id: str,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """为一次出站委派登记子运行实例(含深度护栏与stale机会清理)

        Returns:
            (运行实例记录, 阻断原因);深度超限时记录为None并给出原因
        """
        if not session_id:
            return None, "缺少会话标识,无法登记Bot运行实例"
        await self.cleanup_stale()
        root, _ = await self._ensure_root(session_id)
        if root is None:
            return None, None  # 注册表不可用: 放行但无深度护栏(降级不阻断)
        record, error = await self.register(
            session_id=session_id, bot_id=bot_id, parent_run_id=root.get("run_id"),
        )
        return record, error

    async def register(
        self,
        session_id: str,
        bot_id: str,
        parent_run_id: Optional[str] = None,
        run_id: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """登记一个运行实例并按父链反查深度

        Returns:
            (记录, 阻断原因);父链缺失时按一层处理并告警(不因登记表丢失阻断业务)
        """
        depth = 0
        if parent_run_id:
            parent = await self.get(parent_run_id)
            if parent is None:
                depth = 1
                logger.warning(
                    f"Bot run instance parent chain missing (treating as single-level delegation): parent={parent_run_id}"
                )
            else:
                depth = int(parent.get("depth", 0)) + 1
        if depth > MAX_DELEGATION_DEPTH:
            return None, (
                f"委派深度超过上限({MAX_DELEGATION_DEPTH}层,当前{depth}层),"
                "已拒绝本次委派以防A2A回环调用"
            )

        now = time.time()
        record = {
            "run_id": run_id or f"{session_id}:{uuid.uuid4().hex[:12]}",
            "session_id": session_id,
            "bot_id": bot_id,
            "parent_run_id": parent_run_id or "",
            "depth": depth,
            "status": STATUS_RUNNING,
            "started_at": now,
            "heartbeat_at": now,
        }
        await self._save(record)
        return record, None

    async def heartbeat(self, run_id: str) -> None:
        """刷新运行实例心跳

        Args:
            run_id: 运行实例 ID
        """
        if not run_id:
            return
        record = await self.get(run_id)
        if record is None or record.get("status") in _TERMINAL_STATUSES:
            return
        record["heartbeat_at"] = time.time()
        await self._save(record)

    async def finish(self, run_id: str, status: str) -> None:
        """标记运行实例终态

        Args:
            run_id: 运行实例 ID
            status: 终态状态
        """
        if not run_id:
            return
        record = await self.get(run_id)
        if record is None:
            return
        record["status"] = status if status in _TERMINAL_STATUSES else STATUS_FAILED
        record["finished_at"] = time.time()
        await self._save(record)
        await self._deactivate(run_id)

    async def get(self, run_id: str) -> Optional[Dict[str, Any]]:
        """读取运行实例

        Args:
            run_id: 运行实例 ID
        """
        if not run_id:
            return None
        try:
            raw = await self._get_redis_client().get(f"{_KEY_PREFIX}{run_id}")
            if raw:
                return json.loads(raw)
        except Exception as e:
            logger.debug(f"Bot run instance read failed (falling back to local replica memory): {run_id}, err={e}")
        return self._local.get(run_id)

    async def children(self, parent_run_id: str) -> List[Dict[str, Any]]:
        """查询运行实例的子运行列表

        Args:
            parent_run_id: 父运行实例 ID

        Returns:
            list: 子运行列表
        """
        if not parent_run_id:
            return []
        try:
            run_ids = await self._get_redis_client().smembers(
                f"{_CHILDREN_PREFIX}{parent_run_id}"
            )
        except Exception:
            run_ids = set()
        records = [await self.get(rid) for rid in run_ids]
        return sorted(
            [r for r in records if r], key=lambda item: item.get("started_at", 0)
        )

    async def lineage(self, run_id: str) -> List[Dict[str, Any]]:
        """上溯运行实例的完整委派链

        Args:
            run_id: 运行实例 ID

        Returns:
            list: 委派链
        """
        chain: List[Dict[str, Any]] = []
        current = await self.get(run_id)
        while current and len(chain) <= MAX_DELEGATION_DEPTH + 1:
            chain.append(current)
            parent_id = current.get("parent_run_id") or ""
            current = await self.get(parent_id) if parent_id else None
        return list(reversed(chain))

    async def cleanup_stale(
        self, idle_seconds: int = STALE_IDLE_SECONDS,
    ) -> List[str]:
        """清理静默超时的运行实例: 标记terminated并移出活跃集合

        Returns:
            被清理的run_id列表(stale计数供排障/指标观测)
        """
        try:
            run_ids = await self._get_redis_client().smembers(_ACTIVE_KEY)
        except Exception:
            run_ids = set(self._local.keys())
        cleaned: List[str] = []
        now = time.time()
        for run_id in run_ids:
            record = await self.get(run_id)
            if record is None:
                await self._deactivate(run_id)
                continue
            if record.get("status") in _TERMINAL_STATUSES:
                await self._deactivate(run_id)
                continue
            if now - float(record.get("heartbeat_at", 0)) > idle_seconds:
                record["status"] = STATUS_TERMINATED
                record["finished_at"] = now
                record["terminate_reason"] = f"stale(超过{idle_seconds}s无心跳)"
                await self._save(record)
                await self._deactivate(run_id)
                cleaned.append(run_id)
                logger.warning(f"Bot run instance terminated as stale: {run_id}")
        return cleaned

    # ==================== 内部实现 ====================

    async def _ensure_root(self, session_id: str) -> Tuple[Optional[Dict[str, Any]], None]:
        """获取/创建会话根实例(depth=0;注册表不可用时返回None)"""
        run_id = f"{session_id}:root"
        record = await self.get(run_id)
        if record is not None:
            return record, None
        record, _ = await self.register(
            session_id=session_id, bot_id="root", run_id=run_id,
        )
        return record, None

    async def _save(self, record: Dict[str, Any]) -> None:
        """写穿Redis并维护活跃/子实例索引;失败落本副本内存(不抛出)"""
        run_id = record.get("run_id", "")
        self._remember(record)
        if not run_id:
            return
        try:
            redis = self._get_redis_client()
            await redis.set(
                f"{_KEY_PREFIX}{run_id}",
                json.dumps(record, ensure_ascii=False),
                ex=_RUN_TTL_SECONDS,
            )
            await redis.sadd(_ACTIVE_KEY, run_id)
            await redis.expire(_ACTIVE_KEY, _RUN_TTL_SECONDS)
            parent_id = record.get("parent_run_id") or ""
            if parent_id:
                children_key = f"{_CHILDREN_PREFIX}{parent_id}"
                await redis.sadd(children_key, run_id)
                await redis.expire(children_key, _RUN_TTL_SECONDS)
        except Exception as e:
            logger.warning(f"Bot run instance registration degraded to local replica memory (not visible across replicas): {run_id}, err={e}")

    async def _deactivate(self, run_id: str) -> None:
        """从活跃集合移除(Redis不可用时忽略,TTL兜底)"""
        try:
            await self._get_redis_client().srem(_ACTIVE_KEY, run_id)
        except Exception as e:
            logger.debug(f"Bot run instance removal from active set failed (TTL fallback): {run_id}, err={e}")

    def _remember(self, record: Dict[str, Any]) -> None:
        """维护本副本镜像(上限FIFO,仅读降级时兜底)"""
        run_id = record.get("run_id", "")
        if not run_id:
            return
        self._local[run_id] = record
        while len(self._local) > _LOCAL_MAX:
            self._local.pop(next(iter(self._local)))


_REGISTRY: Optional[BotRunRegistry] = None


def init_bot_run_registry(redis_supplier=None) -> BotRunRegistry:
    """初始化 Bot 运行注册表单例

    Args:
        redis_supplier: Redis 客户端供应商
    """
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = BotRunRegistry(redis_supplier=redis_supplier)
    return _REGISTRY


def get_bot_run_registry() -> BotRunRegistry:
    """获取进程级Bot运行注册表单例(跨Runner共享本副本降级镜像)"""
    if _REGISTRY is None:
        raise RuntimeError("BotRunRegistry 未初始化，请先在 bootstrap 中调用 init_bot_run_registry")
    return _REGISTRY
