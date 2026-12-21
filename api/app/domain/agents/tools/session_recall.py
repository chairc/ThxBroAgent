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

"""跨会话召回工具包: Agent会话内检索当前用户的历史会话消息(L3全文召回)

设计思路(对齐 KnowledgeTool 模式):
1.工具为会话级实例, 构造时绑定user_id+当前会话id, 检索范围服务端硬过滤;
2.默认排除当前会话(其内容已在上下文中, 召回历史会话才有增量价值);
3.当前会话所属分叉/派生家族整体隔离, 源会话、兄弟分支与下游分叉不进入召回;
4.召回服务异常绝不影响会话主链路, 全部降级为结构化ToolResult错误。
"""
import logging
from typing import TYPE_CHECKING, Dict, List, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.retrieval import LLMReranker, rerankable_search
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    # 领域工具通过端口声明依赖, 不引用应用层实现
    from app.domain.ports.agents.session_recall import SessionRecaller

logger = logging.getLogger(__name__)


class SessionRecallTool(BaseTool):
    """跨会话召回工具包: 提供历史会话消息的全文检索能力"""
    name: str = "session_recall"

    def __init__(
            self,
            recall_service: Optional["SessionRecaller"] = None,
            user_id: str = "",
            current_session_id: str = "",
            reranker: Optional[LLMReranker] = None,
            expansion_groups: Optional[Dict[str, List[str]]] = None,
    ) -> None:
        """构造函数，完成工具包初始化

        Args:
            recall_service: 召回应用服务(None时工具返回引导错误,不抛异常)
            user_id: 会话归属用户id(检索范围服务端过滤依据)
            current_session_id: 当前会话id(默认从召回中排除)
            reranker: C3 LLM轻量重排器(None时检索行为与既有完全一致)
            expansion_groups: C3管理员追加同义词组(None=仅内置词典)
        """
        super().__init__()
        self._recall_service = recall_service
        self._user_id = user_id
        self._current_session_id = current_session_id
        self._reranker = reranker
        self._expansion_groups = expansion_groups

    @tool(
        name="search_sessions",
        description=(
            "检索当前用户历史会话中的消息内容(全文匹配)。"
            "适用场景: 用户提及'之前/上次/我们做过...'类历史任务且当前上下文缺少细节时,"
            "用本工具找回历史会话中的做法、结论或交付物说明。"
            "仅检索与当前会话相互独立的历史会话: 同一分叉分支的源会话、兄弟分支与派生子会话会被隔离,不会返回。"
            "返回按相关度排序的命中消息(含会话标题/角色/时间/摘要), 需要完整上下文时提示用户打开对应会话。"
        ),
        parameters={
            "query": {
                "type": "string",
                "description": "检索关键词或问题描述(中文直接输入,服务端自动分词)",
            },
            "top_k": {
                "type": "integer",
                "description": "(可选)返回条数,默认5,最大10",
            },
            "include_current": {
                "type": "boolean",
                "description": "(可选)是否包含当前会话自身内容,默认false排除(当前对话已在上下文中);同分支其他会话始终隔离",
            },
        },
        required=["query"],
    )
    async def search_sessions(
            self,
            query: str,
            top_k: int = 5,
            include_current: bool = False,
    ) -> ToolResult:
        """跨会话检索历史消息

        Args:
            query: 检索词
            top_k: 返回条数
            include_current: 是否包含当前会话

        Returns:
            ToolResult: 命中的历史消息
        """
        if not self._recall_service or not self._user_id:
            return ToolResult(
                success=False,
                message=pick_localized(
                    "跨会话召回服务未启用,无法检索历史会话",
                    "Cross-session recall is disabled; cannot search past sessions",
                    active_language(),
                ),
            )
        if not query or not query.strip():
            return ToolResult(success=False, message=pick_localized(
                "检索关键词不能为空", "Search keywords cannot be empty", active_language(),
            ))

        exclude = None if include_current else self._current_session_id
        try:
            # C3检索管道(L1扩展→L2宽召回→L3重排; reranker未注入时对齐既有+扩展词)
            async def _fetch(extra_tokens, fetch_k):
                return await self._recall_service.recall(
                    user_id=self._user_id,
                    query=query,
                    top_k=top_k,
                    exclude_session_id=exclude,
                    extra_tokens=extra_tokens,
                    fetch_k=fetch_k,
                    current_session_id=self._current_session_id or None,
                    include_current=include_current,
                )

            hits = await rerankable_search(
                query=query,
                top_k=top_k,
                fetch=_fetch,
                text_getter=lambda hit: hit.message,
                reranker=self._reranker,
                expansion_groups=self._expansion_groups,
            )
        except Exception as e:
            logger.warning(f"Cross-session recall retrieval failed (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"跨会话召回失败: {e}",
                f"Cross-session recall failed: {e}",
                active_language(),
            ))
        if not hits:
            return ToolResult(
                success=True,
                message=pick_localized(
                    "未在历史会话中检索到相关内容",
                    "No relevant content was found in past sessions",
                    active_language(),
                ),
                data={"total": 0, "hits": []},
            )

        lines = [pick_localized(
            f"共召回{len(hits)}条历史会话消息(按相关度排序):",
            f"{len(hits)} past session messages recalled (sorted by relevance):",
            active_language(),
        )]
        for i, hit in enumerate(hits, start=1):
            time_label = hit.created_at.strftime("%Y-%m-%d %H:%M") if hit.created_at else pick_localized(
                "时间未知", "unknown time", active_language(),
            )
            lines.append(
                f"{i}. [{hit.title}] {hit.role} @ {time_label} (session_id={hit.session_id})\n"
                f"   {hit.message}"
            )
        return ToolResult(
            success=True,
            message="\n".join(lines),
            data={
                "total": len(hits),
                "hits": [
                    {
                        "session_id": h.session_id,
                        "title": h.title,
                        "role": h.role,
                        "message": h.message,
                        "created_at": h.created_at.isoformat() if h.created_at else None,
                        "rank": h.rank,
                    }
                    for h in hits
                ],
            },
        )
