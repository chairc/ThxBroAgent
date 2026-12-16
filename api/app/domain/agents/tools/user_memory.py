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

"""用户长期记忆工具包(L2, 双形态升级方案轨道三M1)

设计思路(对齐 KnowledgeTool/SessionRecallTool 模式):
1.工具为会话级实例, 构造时绑定user_id+当前会话id, 读写范围服务端硬过滤;
2.双工具语义: memory_save(当用户表达稳定偏好/重要事实时主动沉淀) +
   memory_search(按需检索, 与冻结快照互补——快照仅含最近active记忆);
3.记忆服务异常绝不影响会话主链路, 全部降级为结构化ToolResult错误。
"""
import logging
from typing import TYPE_CHECKING, Dict, List, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.retrieval import LLMReranker, rerankable_search
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    # 领域工具通过端口声明依赖, 不引用应用层实现
    from app.domain.ports.agents.user_memory import UserMemoryStore

logger = logging.getLogger(__name__)


class UserMemoryTool(BaseTool):
    """用户长期记忆工具包: 提供跨会话记忆的沉淀与检索能力"""
    name: str = "user_memory"

    def __init__(
            self,
            memory_service: Optional["UserMemoryStore"] = None,
            user_id: str = "",
            current_session_id: str = "",
            reranker: Optional[LLMReranker] = None,
            expansion_groups: Optional[Dict[str, List[str]]] = None,
            memory_scope: str = "shared",
            bot_id: str = "",
            project_id: str = "",
    ) -> None:
        """构造函数，完成工具包初始化

        Args:
            memory_service: 记忆应用服务(None时工具返回引导错误,不抛异常)
            user_id: 会话归属用户id(读写范围服务端过滤依据)
            current_session_id: 当前会话id(沉淀时作来源审计标记)
            reranker: C3 LLM轻量重排器(None时检索行为与既有完全一致)
            expansion_groups: C3管理员追加同义词组(None=仅内置词典)
            memory_scope: 分域(shared=用户域共享, isolated=Bot角色域, project=项目域)
            bot_id: Bot分域键(isolated时必填; 缺失时服务层回退shared并告警)
            project_id: 项目分域键(project时必填; 缺失时服务层回退shared并告警)
        """
        super().__init__()
        self._memory_service = memory_service
        self._user_id = user_id
        self._current_session_id = current_session_id
        self._reranker = reranker
        self._expansion_groups = expansion_groups
        self._memory_scope = memory_scope or "shared"
        self._bot_id = bot_id or ""
        self._project_id = project_id or ""

    async def get_memory_snapshot(self) -> Optional[str]:
        """返回用户记忆冻结快照文本,供Planner首次调用前注入系统提示

        冻结语义(方案M1): 会话内仅注入一次(由Flow置位控制), 中途新沉淀的
        记忆不改动提示词(保prefix cache),增量语义经memory_search按需检索。
        无记忆/服务异常时返回None(零注入)。

        Returns:
            快照文本(预算硬顶内最近active记忆), None=无可用记忆
        """
        if not self._memory_service or not self._user_id:
            return None
        try:
            return await self._memory_service.get_snapshot(
                self._user_id,
                memory_scope=self._memory_scope,
                bot_id=self._bot_id,
                project_id=self._project_id,
            )
        except Exception as e:
            logger.warning(f"Failed to build user memory snapshot (fallback to not injecting): {e}")
            return None

    @tool(
        name="memory_save",
        description=(
            "将用户的稳定偏好、重要事实或长期项目背景保存为长期记忆, 跨会话生效。"
            "适用场景: 用户明确要求记住某事, 或对话中出现稳定的个人偏好"
            "(如'我喜欢简洁的回复''我们公司用XX系统')。"
            "注意: 仅保存稳定可复用的信息, 一次任务内的临时上下文不要保存。"
        ),
        parameters={
            "content": {
                "type": "string",
                "description": "记忆内容(一句话规范化陈述, 如'用户偏好中文简洁回复')",
            },
            "category": {
                "type": "string",
                "enum": ["preference", "fact", "project"],
                "description": "(可选)类别: preference=用户偏好, fact=稳定事实, project=项目背景; 默认fact",
            },
        },
        required=["content"],
    )
    async def memory_save(self, content: str, category: str = "fact") -> ToolResult:
        """写入一条用户长期记忆

        Args:
            content: 记忆内容
            category: 记忆分类

        Returns:
            ToolResult: 写入结果
        """
        if not self._memory_service or not self._user_id:
            return ToolResult(success=False, message=pick_localized(
                "长期记忆服务未启用,无法保存",
                "Long-term memory is disabled; cannot save",
                active_language(),
            ))
        if not content or not content.strip():
            return ToolResult(success=False, message=pick_localized(
                "记忆内容不能为空", "Memory content cannot be empty", active_language(),
            ))

        try:
            created, message = await self._memory_service.save(
                user_id=self._user_id,
                content=content,
                category=category,
                source_session_id=self._current_session_id,
                memory_scope=self._memory_scope,
                bot_id=self._bot_id,
                project_id=self._project_id,
            )
        except Exception as e:
            logger.warning(f"Failed to save user memory (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"保存记忆失败: {e}",
                f"Failed to save memory: {e}",
                active_language(),
            ))
        return ToolResult(success=created, message=message)

    @tool(
        name="memory_search",
        description=(
            "检索当前用户的长期记忆(偏好/事实/项目背景, 全文匹配)。"
            "适用场景: 需要确认用户既有偏好或背景且当前上下文未提供时,"
            "在执行任务前先检索记忆以对齐用户习惯。"
        ),
        parameters={
            "query": {
                "type": "string",
                "description": "检索关键词或描述(中文直接输入,服务端自动分词)",
            },
            "top_k": {
                "type": "integer",
                "description": "(可选)返回条数,默认5,最大10",
            },
        },
        required=["query"],
    )
    async def memory_search(self, query: str, top_k: int = 5) -> ToolResult:
        """检索用户长期记忆

        Args:
            query: 检索词
            top_k: 返回条数

        Returns:
            ToolResult: 命中的记忆
        """
        if not self._memory_service or not self._user_id:
            return ToolResult(success=False, message=pick_localized(
                "长期记忆服务未启用,无法检索",
                "Long-term memory is disabled; cannot search",
                active_language(),
            ))
        if not query or not query.strip():
            return ToolResult(success=False, message=pick_localized(
                "检索关键词不能为空", "Search keywords cannot be empty", active_language(),
            ))

        try:
            # C3检索管道(L1扩展→L2宽召回→L3重排; reranker未注入时对齐既有+扩展词)
            async def _fetch(extra_tokens, fetch_k):
                return await self._memory_service.search(
                    user_id=self._user_id, query=query, top_k=top_k,
                    extra_tokens=extra_tokens, fetch_k=fetch_k,
                    memory_scope=self._memory_scope, bot_id=self._bot_id,
                    project_id=self._project_id,
                )

            hits = await rerankable_search(
                query=query,
                top_k=top_k,
                fetch=_fetch,
                text_getter=lambda hit: hit.content,
                reranker=self._reranker,
                expansion_groups=self._expansion_groups,
            )
        except Exception as e:
            logger.warning(f"Long-term memory retrieval failed (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"记忆检索失败: {e}",
                f"Memory search failed: {e}",
                active_language(),
            ))
        if not hits:
            return ToolResult(
                success=True,
                message=pick_localized(
                    "未检索到相关长期记忆",
                    "No relevant long-term memories found",
                    active_language(),
                ),
                data={"total": 0, "hits": []},
            )

        lines = [pick_localized(
            f"共检索到{len(hits)}条长期记忆(按相关度排序):",
            f"{len(hits)} long-term memories found (sorted by relevance):",
            active_language(),
        )]
        for i, hit in enumerate(hits, start=1):
            lines.append(f"{i}. ({hit.category}) {hit.content}")
        return ToolResult(
            success=True,
            message="\n".join(lines),
            data={
                "total": len(hits),
                "hits": [
                    {"id": h.id, "category": h.category, "content": h.content}
                    for h in hits
                ],
            },
        )
