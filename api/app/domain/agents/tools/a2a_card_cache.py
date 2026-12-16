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

"""A2A Agent Card 缓存统一入口

设计要点:
1. 单一入口: 读取/写入/失效都通过本模块,缓存key只在此处定义,避免多处硬编码漂移
2. 全量失效: 卡片按"全部服务"聚合为一个key,服务级失效需拆分存储;A2A配置变更是低频
   管理操作,直接清理聚合key成本更低,且不会遗漏任何服务的卡片
3. 多副本收敛: 失效时清理Redis(L2)与本进程L1;其它副本的L1通过短TTL自然过期,
   最长 CONVERGENCE_L1_TTL_SECONDS 秒后重新从Redis加载最新卡片
4. 失败降级: 缓存读写/失效异常只记录告警,不影响A2A配置写入与主流程
"""
import json
import logging
from typing import Any, Dict, Optional

from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache

logger = logging.getLogger(__name__)

# 全局共享缓存标识(非真实会话ID,用于跨用户共享Agent Card)
GLOBAL_SESSION_ID = "__global__"
PROMPT_TYPE = "a2a_card"
CACHE_KEY = "all"

# 其它副本L1的最长收敛时间(秒): 失效后其它副本最多持有旧卡片60秒,
# 之后从Redis重新加载;取值兼顾一致性(管理端变更可接受延迟)与Redis读压力
CONVERGENCE_L1_TTL_SECONDS = 60


async def load_agent_cards(
        prompt_cache: Optional[ISessionPromptCache],
) -> Optional[Dict[str, Any]]:
    """读取全局 Agent Card 缓存

    Args:
        prompt_cache: 会话级提示词缓存；None 表示未启用

    Returns:
        dict | None: 卡片映射；未命中或解析失败返回 None
    """
    if prompt_cache is None:
        return None
    raw = await prompt_cache.get(
        GLOBAL_SESSION_ID,
        PROMPT_TYPE,
        CACHE_KEY,
        l1_ttl_seconds=CONVERGENCE_L1_TTL_SECONDS,
    )
    if not raw:
        return None
    try:
        cards = json.loads(raw)
        if not isinstance(cards, dict):
            logger.warning("A2A Agent Card cache format invalid, ignoring and falling back to source")
            return None
        return cards
    except (json.JSONDecodeError, TypeError) as e:
        logger.warning(f"A2A Agent Card cache parsing failed, ignoring and falling back to source: {e}")
        return None


async def save_agent_cards(
        prompt_cache: Optional[ISessionPromptCache],
        cards: Dict[str, Any],
) -> None:
    """写入全局 Agent Card 缓存

    Args:
        prompt_cache: 会话级提示词缓存；None 表示未启用
        cards: Agent Card 映射
    """
    if prompt_cache is None or not cards:
        return
    try:
        await prompt_cache.set(
            GLOBAL_SESSION_ID,
            PROMPT_TYPE,
            CACHE_KEY,
            json.dumps(cards, ensure_ascii=False),
            l1_ttl_seconds=CONVERGENCE_L1_TTL_SECONDS,
        )
    except Exception as e:
        logger.warning(f"A2A Agent Card cache write failed (non-blocking): {e}")


async def invalidate_agent_cards(
        prompt_cache: Optional[ISessionPromptCache],
) -> bool:
    """失效全局Agent Card缓存(L1+Redis),失败仅告警

    Returns:
        True表示已执行失效;False表示缓存未启用(调用方记录告警即可)
    """
    if prompt_cache is None:
        logger.warning("A2A Agent Card cache not enabled, skipping invalidation")
        return False
    try:
        await prompt_cache.clear_type(GLOBAL_SESSION_ID, PROMPT_TYPE)
        return True
    except Exception as e:
        # clear_type内部已做Redis异常降级,此处兜底防止失效流程阻断配置写入
        logger.warning(f"A2A Agent Card cache invalidation failed (does not affect config write): {e}")
        return False
