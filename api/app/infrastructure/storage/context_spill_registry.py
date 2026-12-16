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

"""E4 溢出句柄Redis共享登记(跨副本召回兜底)

背景: ContextStore 的句柄原先进程内内存,api 三副本下会话迁移/SSE重连落到
其它副本后 recall_tool_result 必然找不到句柄,表现为"结果已归档但召回为空"。

方案(轻量写穿,不做重型存储):
- 句柄记录按会话隔离写 Redis: ctx:spill:{session}:{handle} → 记录JSON, 带TTL;
- 会话索引 ctx:spill:idx:{session} 保存最近句柄(LPUSH+LTRIM 50), 支撑清单召回;
- 序号 ctx:spill:seq:{session} 用 INCR 分配, 避免多副本同会话句柄重号覆盖;
- 所有操作失败均不抛出: 写失败降级为进程内(仅本副本可召回), 读失败按未命中处理;
- TTL 自清理, 与桥接文件/沙箱生命周期同量级, 零运维。
"""
import json
import logging
from typing import Any, Dict, List, Optional

from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

# 记录TTL(秒): 与异步句柄同量级,覆盖最长任务+重连窗口,到期自清理
_SPILL_TTL_SECONDS = 24 * 3600
# 会话保留句柄上限(与会话内内存上限一致)
_MAX_SHARED_RECORDS = 50

_KEY_PREFIX = "ctx:spill:"
_INDEX_PREFIX = "ctx:spill:idx:"
_SEQ_PREFIX = "ctx:spill:seq:"


class SessionSpillRegistry:
    """会话级溢出句柄的跨副本登记(Redis实现,失败降级不阻断主链路)"""

    async def allocate_seq(self, session_id: str) -> Optional[int]:
        """从会话维度的共享序号分配器取下一个序号(多副本不重号)

        Returns:
            正序号;Redis不可用时返回None(调用方退回进程内自增)
        """
        if not session_id:
            return None
        try:
            redis = get_redis()
            key = f"{_SEQ_PREFIX}{session_id}"
            seq = await redis.client.incr(key)
            await redis.client.expire(key, _SPILL_TTL_SECONDS)
            return int(seq)
        except Exception as e:
            logger.warning(f"Overflow handle shared sequence allocation failed (degraded to in-process increment): session={session_id}, err={e}")
            return None

    async def save(self, session_id: str, record: Dict[str, Any]) -> bool:
        """写穿单条句柄记录并刷新会话索引(失败返回False,降级本副本内存)

        Args:
            session_id: 会话 ID
            record: 记录数据
        """
        handle = record.get("handle")
        if not session_id or not handle:
            return False
        try:
            redis = get_redis()
            key = f"{_KEY_PREFIX}{session_id}:{handle}"
            await redis.client.set(
                key, json.dumps(record, ensure_ascii=False), ex=_SPILL_TTL_SECONDS,
            )
            index_key = f"{_INDEX_PREFIX}{session_id}"
            await redis.client.lpush(index_key, handle)
            await redis.client.ltrim(index_key, 0, _MAX_SHARED_RECORDS - 1)
            await redis.client.expire(index_key, _SPILL_TTL_SECONDS)
            return True
        except Exception as e:
            logger.warning(
                f"Overflow handle write-through to Redis failed (degraded to local replica memory, cross-replica recall unavailable): "
                f"session={session_id}, handle={handle}, err={e}"
            )
            return False

    async def fetch(self, session_id: str, handle: str) -> Optional[Dict[str, Any]]:
        """按句柄回源读取(未命中/Redis不可用返回None)

        Args:
            session_id: 会话 ID
            handle: 句柄
        """
        if not session_id or not handle:
            return None
        try:
            redis = get_redis()
            raw = await redis.client.get(f"{_KEY_PREFIX}{session_id}:{handle}")
            return json.loads(raw) if raw else None
        except Exception as e:
            logger.debug(f"Overflow handle source lookup failed (treated as miss): session={session_id}, handle={handle}, err={e}")
            return None

    async def list_records(self, session_id: str) -> List[Dict[str, Any]]:
        """列出会话共享登记(按登记时间倒序索引取回,按序号升序返回)

        Args:
            session_id: 会话 ID
        """
        if not session_id:
            return []
        try:
            redis = get_redis()
            handles = await redis.client.lrange(f"{_INDEX_PREFIX}{session_id}", 0, -1)
            if not handles:
                return []
            keys = [f"{_KEY_PREFIX}{session_id}:{handle}" for handle in handles]
            raws = await redis.client.mget(keys)
            records = [json.loads(raw) for raw in raws if raw]
            return sorted(records, key=lambda item: item.get("seq", 0))
        except Exception as e:
            logger.debug(f"Overflow handle list source lookup failed (treated as empty): session={session_id}, err={e}")
            return []