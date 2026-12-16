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

"""跨会话全文召回应用服务(L3, 双形态升级方案轨道三M2)

分层约定(对齐 knowledge_service.py):
- 服务层负责查询分词拼装/结果裁剪, 仓储负责FTS检索与属主过滤
- 检索范围恒以 user_id 属主过滤(隔离红线), 服务不接收也不信任前端kb/会话白名单
- 任何异常不上抛: 跨会话召回是增强能力, 失败降级为空结果不影响会话主链路
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional

from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize

logger = logging.getLogger(__name__)

# 查询token上限(对齐knowledge检索护栏,防超长查询打爆tsquery规划器)
_MAX_QUERY_TOKENS = 16
# 单条命中消息返回给Agent的截断长度(上下文护栏,全量内容可凭session_id查会话详情)
_HIT_MESSAGE_MAX_CHARS = 600
# 返回条数上限
_MAX_TOP_K = 10
_DEFAULT_TOP_K = 5
# C3宽召回内部检索上限(供LLM重排取候选)
_MAX_FETCH_K = 30


@dataclass(frozen=True)
class SessionRecallHit:
    """跨会话召回命中(不可变值对象)"""
    session_id: str
    title: str
    role: str
    message: str
    created_at: Optional[datetime]
    rank: float


class SessionRecallService:
    """跨会话全文召回服务: 历史会话消息的FTS检索入口(session_recall工具后端)"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]):
        self._uow_factory = uow_factory

    async def recall(
            self,
            user_id: str,
            query: str,
            top_k: int = _DEFAULT_TOP_K,
            exclude_session_id: Optional[str] = None,
            extra_tokens: Optional[List[str]] = None,
            fetch_k: Optional[int] = None,
    ) -> List[SessionRecallHit]:
        """按关键词召回当前用户历史会话中的相关消息

        Args:
            user_id: 属主(隔离红线,服务端强制)
            query: 自然语言查询(服务层CJK分词→OR语义tsquery)
            top_k: 返回条数(钳制到上限)
            exclude_session_id: 排除的会话id(通常为当前会话,其内容已在上下文)
            extra_tokens: C3查询扩展token(并入OR串, 原词在前优先)
            fetch_k: C3宽召回内部检索条数(None=取top_k; 返回可能超top_k由调用方截断)

        Returns:
            命中列表(ts_rank降序);异常降级为空列表(不阻断会话)
        """
        tokens = tokenize(query)
        if extra_tokens:
            seen = set(tokens)
            tokens += [t for t in extra_tokens if t not in seen]
        tokens = tokens[:_MAX_QUERY_TOKENS]
        if not tokens:
            return []
        query_tsquery = join_tokens(tokens, separator=" | ")
        effective_top_k = max(1, min(top_k, _MAX_TOP_K))
        fetch_limit = effective_top_k if fetch_k is None else max(
            effective_top_k, min(int(fetch_k), _MAX_FETCH_K))
        try:
            async with self._uow_factory() as uow:
                rows = await uow.session.search_events(
                    user_id=user_id,
                    query_tsquery=query_tsquery,
                    top_k=fetch_limit,
                    exclude_session_id=exclude_session_id,
                )
        except Exception as e:
            logger.warning(f"cross-session recall failed (degraded to empty result): user={user_id}, error={e}")
            return []
        return [
            SessionRecallHit(
                session_id=row["session_id"],
                title=row.get("title") or "未命名会话",
                role=str(row.get("role") or ""),
                message=str(row.get("message") or "")[:_HIT_MESSAGE_MAX_CHARS],
                created_at=row.get("created_at"),
                rank=float(row.get("rank") or 0.0),
            )
            for row in rows
        ]
