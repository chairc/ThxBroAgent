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

"""检索语义化L3: LLM轻量相关度重排(C3)

设计要点:
- 候选截断后经planner降级档LLM按查询相关度重排, 取top_k(对齐M3提取的
  轻量档调用模式: invoke(messages=[...])→normalized dict取content)
- 增强不阻断红线: 超时/LLM异常/解析失败/编号非法一律降级返回原序前top_k
- 三线共用(知识库/记忆/会话召回): 泛型items+text_getter, 工具层管道调用
"""
import asyncio
import logging
from typing import Any, Callable, List, Optional

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language
from app.domain.ports.llm.json_parser import JSONParser
from app.domain.ports.llm.llm import LLM

logger = logging.getLogger(__name__)

# 重排候选数上限(宽召回30候选截断后入LLM)
_MAX_CANDIDATES = 30
# 单候选文本截断(控制prompt长度, 相关度判断无需全文)
_MAX_ITEM_CHARS = 160
# 查询截断(同上)
_MAX_QUERY_CHARS = 120
# 重排超时(秒): 检索是交互路径, 超时降级原序优于阻塞
_RERANK_TIMEOUT_SECONDS = 8

_RERANK_PROMPT_ZH = (
    "你是检索结果重排器。根据查询对候选文本按相关度降序排序。\n"
    "查询: {query}\n"
    "候选(编号: 文本):\n{candidates}\n"
    "仅输出JSON对象: {{\"order\": [编号, 编号, ...]}}"
    "(包含全部候选编号, 最相关的在前, 不要输出其他内容)"
)

_RERANK_PROMPT_EN = (
    "You are a retrieval result re-ranker. Sort the candidate texts by relevance to the query in descending order.\n"
    "Query: {query}\n"
    "Candidates (index: text):\n{candidates}\n"
    "Output only a JSON object: {{\"order\": [index, index, ...]}}"
    "(include every candidate index, most relevant first, nothing else)"
)


class LLMReranker:
    """LLM轻量相关度重排器(planner降级档LLM, 失败全降级原序)"""

    def __init__(self, llm: LLM, json_parser: JSONParser) -> None:
        self._llm = llm
        self._json_parser = json_parser

    async def rerank(
            self,
            query: str,
            items: List[Any],
            top_k: int,
            text_getter: Callable[[Any], str],
    ) -> List[Any]:
        """按与query的相关度重排items并截取top_k

        Args:
            query: 原始检索查询
            items: 宽召回候选列表(原FTS相关度序)
            top_k: 最终返回条数
            text_getter: 从候选取重排文本的函数(各线命中结构字段不同)

        Returns:
            重排后的前top_k候选; 任一环节失败返回原序前top_k(增强不阻断)
        """
        if len(items) <= 2 or not query.strip() or top_k <= 0:
            return items[:top_k]

        candidates = items[:_MAX_CANDIDATES]
        try:
            order = await self._request_order(query, candidates, text_getter)
        except Exception as e:
            logger.warning(f"LLM rerank failed (fallback to original order): {e}")
            return items[:top_k]
        if not order:
            return items[:top_k]

        # LLM排序结果在前, 未列入的候选按原序补尾(防漏排丢失)
        ranked = [candidates[i] for i in order if i < len(candidates)]
        remainder = [it for idx, it in enumerate(candidates) if idx not in set(order)]
        return (ranked + remainder)[:top_k]

    async def _request_order(
            self,
            query: str,
            candidates: List[Any],
            text_getter: Callable[[Any], str],
    ) -> Optional[List[int]]:
        """调用LLM获取相关度降序的候选编号列表(解析失败返回None)"""
        lines = [
            f"[{idx}] {text_getter(item)[:_MAX_ITEM_CHARS]}"
            for idx, item in enumerate(candidates)
        ]
        # 重排提示词按查询语言选择；开关关闭或中文查询沿用中文母版
        language = resolve_working_language(query) if is_reply_language_enabled() else None
        template = pick_localized(_RERANK_PROMPT_ZH, _RERANK_PROMPT_EN, language)
        prompt = template.format(
            query=query[:_MAX_QUERY_CHARS],
            candidates="\n".join(lines),
        )
        async with asyncio.timeout(_RERANK_TIMEOUT_SECONDS):
            response = await self._llm.invoke(messages=[{"role": "user", "content": prompt}])
        raw = str((response or {}).get("content", "") or "")
        return await self._parse_order(raw, count=len(candidates))

    async def _parse_order(self, raw: str, count: int) -> Optional[List[int]]:
        """解析LLM输出的编号顺序(非法/缺失输入返回None, 编号越界去重)"""
        if not raw.strip():
            return None
        parsed = await self._json_parser.invoke(raw)
        order_raw = parsed.get("order") if isinstance(parsed, dict) else None
        if not isinstance(order_raw, list):
            return None
        order: List[int] = []
        seen: set = set()
        for value in order_raw:
            try:
                idx = int(value)
            except (TypeError, ValueError):
                continue
            if 0 <= idx < count and idx not in seen:
                seen.add(idx)
                order.append(idx)
        return order or None
