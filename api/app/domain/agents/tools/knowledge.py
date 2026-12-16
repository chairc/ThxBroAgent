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

"""知识库工具包: Agent会话内检索用户知识库(FTS关键词召回)

设计思路(对齐A2ATool/MCPTool模式):
1.工具为会话级实例, 构造时绑定user_id+检索白名单(kb_ids), 检索范围服务端硬过滤;
2.渐进披露(借鉴Hermes): get_capability_hint()仅注入库清单摘要, 正文经
  search_knowledge_base按需拉取, 无启用库时hint返回None零注入;
3.知识服务异常绝不影响会话主链路, 全部降级为结构化ToolResult错误。
"""
import logging
from typing import TYPE_CHECKING, Dict, List, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.retrieval import LLMReranker, rerankable_search
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    # 领域工具通过端口声明依赖, 不引用应用层实现
    from app.domain.ports.agents.knowledge import KnowledgeRetriever

logger = logging.getLogger(__name__)

# 工具描述中的默认返回条数(与服务层_MAX_TOP_K对齐的上限)
_DEFAULT_TOP_K = 5


class KnowledgeTool(BaseTool):
    """知识库工具包: 提供跨库FTS检索与库清单查询能力"""
    name: str = "knowledge"

    def __init__(
            self,
            knowledge_service: Optional["KnowledgeRetriever"] = None,
            user_id: str = "",
            kb_ids: Optional[List[str]] = None,
            reranker: Optional[LLMReranker] = None,
            expansion_groups: Optional[Dict[str, List[str]]] = None,
    ) -> None:
        """构造函数，完成工具包初始化

        Args:
            knowledge_service: 知识库应用服务(None时工具返回引导错误,不抛异常)
            user_id: 会话归属用户id(检索范围服务端过滤依据)
            kb_ids: 允许检索的知识库id白名单(None=该用户全部启用库)
            reranker: C3 LLM轻量重排器(None时检索行为与既有完全一致)
            expansion_groups: C3管理员追加同义词组(None=仅内置词典)
        """
        super().__init__()
        self._knowledge_service = knowledge_service
        self._user_id = user_id
        self._kb_ids = kb_ids
        self._reranker = reranker
        self._expansion_groups = expansion_groups
        self._capability_hint: Optional[str] = None  # 能力摘要缓存(首次查询后复用)
        self._hint_loaded: bool = False  # 是否已尝试加载(含结果为None的场景,防重复查询)

    async def get_capability_hint(self) -> Optional[str]:
        """返回知识库能力摘要,供Planner规划阶段感知知识库能力(异步惰性缓存)

        类似A2A的capability_hint,让Planner在规划阶段识别可检索的知识库,
        在步骤描述中引用"使用search_knowledge_base检索XXX"。
        渐进披露(借鉴Hermes): 仅注入库清单摘要,正文由工具按需拉取。

        Returns:
            知识库能力摘要文本,无可用库/服务异常时返回None(零注入)
        """
        # 1.已加载过直接复用缓存(含None结果,避免每轮重复查库)
        if self._hint_loaded:
            return self._capability_hint
        self._hint_loaded = True

        # 2.服务缺失或无user_id时降级为无知识库
        if not self._knowledge_service or not self._user_id:
            return None

        try:
            # 3.委托服务构建摘要(内部按属主+enabled过滤,异常时返回None)
            self._capability_hint = await self._knowledge_service.get_capability_hint(
                self._user_id, self._kb_ids,
            )
        except Exception as e:
            logger.warning(f"Failed to build knowledge base capability summary (fallback to no knowledge base): {e}")
            self._capability_hint = None
        return self._capability_hint

    @tool(
        name="list_knowledge_bases",
        description="获取当前用户可检索的知识库列表, 包含知识库id、名称、描述。",
        parameters={},
        required=[]
    )
    async def list_knowledge_bases(self) -> ToolResult:
        """获取可用知识库列表"""
        # 1.服务缺失时返回引导错误(降级不抛异常)
        if not self._knowledge_service:
            return ToolResult(success=False, message=pick_localized(
                "知识库服务不可用", "The knowledge base service is unavailable", active_language(),
            ))

        try:
            # 2.查询该用户的知识库列表
            kbs = await self._knowledge_service.list_knowledge_bases(self._user_id)
        except Exception as e:
            logger.warning(f"Failed to list knowledge bases (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"查询知识库列表失败: {e}",
                f"Failed to list knowledge bases: {e}",
                active_language(),
            ))

        # 3.组装响应(白名单过滤, 保持与检索范围一致)
        allowed = set(self._kb_ids) if self._kb_ids is not None else None
        items = [
            {
                "id": kb.id,
                "name": kb.name,
                "description": kb.description,
                "enabled": kb.enabled,
            }
            for kb in kbs
            if kb.enabled and (allowed is None or kb.id in allowed)
        ]
        return ToolResult(
            success=True,
            message=pick_localized(
                f"获取知识库列表成功, 共{len(items)}个可用",
                f"Knowledge base list loaded: {len(items)} available",
                active_language(),
            ),
            data=items,
        )

    @tool(
        name="search_knowledge_base",
        description=(
            "在用户知识库中检索与query相关的知识片段(关键词召回,中文/英文均可), "
            "返回命中片段及其所属知识库/文档名。回答私有文档类问题前应先检索。"
        ),
        parameters={
            "query": {
                "type": "string",
                "description": "检索查询文本(关键词或短句)",
            },
            "top_k": {
                "type": "integer",
                "description": f"返回条数上限, 默认{_DEFAULT_TOP_K}, 最大10",
            },
        },
        required=["query"],
    )
    async def search_knowledge_base(self, query: str, top_k: int = _DEFAULT_TOP_K) -> ToolResult:
        """检索知识库并返回命中片段

        Args:
            query: 检索词
            top_k: 返回片段数量

        Returns:
            ToolResult: 命中片段列表
        """
        # 1.服务缺失时返回引导错误(降级不抛异常)
        if not self._knowledge_service:
            return ToolResult(success=False, message=pick_localized(
                "知识库服务不可用", "The knowledge base service is unavailable", active_language(),
            ))

        # 2.参数护栏: 空查询直接引导
        if not query or not query.strip():
            return ToolResult(success=False, message=pick_localized(
                "检索查询不能为空, 请提供query",
                "Search query cannot be empty; provide a query",
                active_language(),
            ))

        try:
            # 3.C3检索管道(L1扩展→L2宽召回→L3重排; 范围恒为该用户属主库,
            #   kb_ids为白名单子集; reranker未注入时行为对齐既有+扩展词)
            async def _fetch(extra_tokens, fetch_k):
                result = await self._knowledge_service.search(
                    user_id=self._user_id,
                    query=query,
                    kb_ids=self._kb_ids,
                    top_k=top_k,
                    extra_tokens=extra_tokens,
                    fetch_k=fetch_k,
                )
                return result.hits

            hits = await rerankable_search(
                query=query,
                top_k=top_k,
                fetch=_fetch,
                text_getter=lambda hit: hit.content,
                reranker=self._reranker,
                expansion_groups=self._expansion_groups,
            )
        except Exception as e:
            logger.warning(f"Knowledge base retrieval failed (user [{self._user_id}], query={query[:50]}): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"知识库检索失败: {e}",
                f"Knowledge base search failed: {e}",
                active_language(),
            ))

        # 4.空结果引导语(对齐项目护栏风格, 供LLM调整策略)
        if not hits:
            return ToolResult(
                success=True,
                message=pick_localized(
                    "知识库中未检索到与该查询相关的内容。"
                    "可尝试更换关键词重查, 或确认对应知识库已导入相关文档。",
                    "No content related to this query was found in the knowledge base. Try different "
                    "keywords, or confirm that the relevant documents have been imported.",
                    active_language(),
                ),
                data=[],
            )

        return ToolResult(
            success=True,
            message=pick_localized(
                f"知识库检索成功, 命中{len(hits)}条",
                f"Knowledge base search succeeded: {len(hits)} hits",
                active_language(),
            ),
            data=[hit.model_dump() for hit in hits],
        )
