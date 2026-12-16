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

"""用户长期记忆应用服务(L2, 双形态升级方案轨道三M1)

分层约定(对齐 session_recall_service.py):
- 服务层负责内容规范化/去重/预算钳制/查询分词拼装, 仓储负责FTS与属主过滤
- 一切读写以user_id属主过滤为红线
- 读路径(快照/检索)任何异常降级为None/空(记忆是增强能力,绝不阻断会话主链路);
  写路径异常上抛由调用方(工具/路由)结构化处理
"""
import logging
from typing import Callable, List, Optional, Tuple

from app.domain.memory.models.user_memory import MemoryCategory, MemoryScope, UserMemory
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize

logger = logging.getLogger(__name__)

# 记忆正文长度上限(规范化短句, 超长截断——长文应走知识库而非记忆)
MAX_CONTENT_CHARS = 500
# 冻结快照注入预算硬顶(方案R5: L2记忆注入≤2000字符, 挤占上下文红线)
SNAPSHOT_MAX_CHARS = 2000
# 快照/列表最大条数(防极端量记忆刷屏)
_MAX_ITEMS = 50
# 检索条数钳制上限
_MAX_TOP_K = 10
_DEFAULT_TOP_K = 5
# C3宽召回内部检索上限(供LLM重排取候选)
_MAX_FETCH_K = 30
# 查询token上限(对齐knowledge检索护栏)
_MAX_QUERY_TOKENS = 16

# 类别中文名(快照注入的可读标签)
_CATEGORY_LABELS = {
    MemoryCategory.PREFERENCE.value: "偏好",
    MemoryCategory.FACT.value: "事实",
    MemoryCategory.PROJECT.value: "项目",
}


_SCOPE_VALUES = (
    MemoryScope.SHARED.value,
    MemoryScope.ISOLATED.value,
    MemoryScope.PROJECT.value,
)


def _normalize_scope(memory_scope: str, bot_id: str, project_id: str = "") -> tuple:
    """规范化分域参数: 非法值回退shared; 分片键缺失时回退shared(告警)"""
    scope = memory_scope if memory_scope in _SCOPE_VALUES else MemoryScope.SHARED.value
    bot_key = (bot_id or "").strip()
    project_key = (project_id or "").strip()
    if scope == MemoryScope.ISOLATED.value:
        if bot_key:
            return scope, bot_key, ""
        logger.warning("scoped memory missing bot_id, fell back to user scope (shared) to avoid writing invisible orphan shards")
        return MemoryScope.SHARED.value, "", ""
    if scope == MemoryScope.PROJECT.value:
        if project_key:
            return scope, "", project_key
        logger.warning("scoped memory missing project_id, fell back to user scope (shared) to avoid writing invisible orphan shards")
        return MemoryScope.SHARED.value, "", ""
    return MemoryScope.SHARED.value, "", ""


def resolve_session_scope(
        memory_scope: str,
        bot_id: str,
        project_id: str,
        project_memory_enabled: bool,
) -> tuple:
    """解析会话的记忆分域: Bot角色域 > 项目域 > 用户域

    项目记忆开关关闭时彻底忽略 project_id(读写链路与改动前一致)。
    Returns:
        (scope, bot_id, project_id); shared 时两个分片键均为空串
    """
    scope = memory_scope if memory_scope in _SCOPE_VALUES else MemoryScope.SHARED.value
    bot_key = (bot_id or "").strip()
    project_key = (project_id or "").strip()
    if scope == MemoryScope.ISOLATED.value and bot_key:
        return scope, bot_key, ""
    if project_memory_enabled and project_key:
        return MemoryScope.PROJECT.value, "", project_key
    return MemoryScope.SHARED.value, "", ""


def _merge_memories(*groups: List[UserMemory]) -> List[UserMemory]:
    """按id去重合并(前一组优先)

    项目域记忆与用户域偏好叠加注入: 项目约定优先, 个人偏好不因入项目而消失。
    """
    seen = set()
    merged: List[UserMemory] = []
    for group in groups:
        for memory in group:
            if memory.id in seen:
                continue
            seen.add(memory.id)
            merged.append(memory)
    return merged


class UserMemoryService:
    """用户长期记忆服务: 沉淀/冻结快照/检索/管理(memory工具与管理路由后端)"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]):
        self._uow_factory = uow_factory

    # ==================== 写入 ====================

    async def save(
            self,
            user_id: str,
            content: str,
            category: str = MemoryCategory.FACT.value,
            source_session_id: str = "",
            memory_scope: str = MemoryScope.SHARED.value,
            bot_id: str = "",
            project_id: str = "",
    ) -> Tuple[bool, str]:
        """沉淀一条用户记忆(规范化+同域查重)

        Returns:
            (是否新增, 提示信息); 同域同内容已存在时不重复落库(幂等)
        """
        normalized = (content or "").strip()[:MAX_CONTENT_CHARS]
        if not normalized:
            return False, "记忆内容不能为空"
        if category not in _CATEGORY_LABELS:
            category = MemoryCategory.FACT.value
        scope, scope_bot_id, scope_project_id = _normalize_scope(
            memory_scope, bot_id, project_id,
        )

        async with self._uow_factory() as uow:
            duplicate = await uow.user_memory.find_by_content(
                user_id, normalized, memory_scope=scope, bot_id=scope_bot_id,
                project_id=scope_project_id,
            )
            if duplicate is not None:
                if duplicate.status == "active":
                    return False, "该记忆已存在, 无需重复保存"
                # 同文archived: 复活原条目(保留原id便于审计溯源)
                duplicate.status = "active"
                duplicate.category = category
                duplicate.memory_scope = scope
                duplicate.bot_id = scope_bot_id
                duplicate.project_id = scope_project_id
                await uow.user_memory.save(duplicate)
                return True, "已重新启用既有记忆"

            memory = UserMemory(
                user_id=user_id,
                content=normalized,
                category=category,
                source_session_id=source_session_id or "",
                memory_scope=scope,
                bot_id=scope_bot_id,
                project_id=scope_project_id,
            )
            await uow.user_memory.save(memory)
            return True, "记忆已保存"

    async def archive(self, user_id: str, memory_id: str) -> bool:
        """软删记忆(属主校验在仓储层强制)

        Args:
            user_id: 用户 ID
            memory_id: 记忆 ID
        """
        async with self._uow_factory() as uow:
            return await uow.user_memory.archive(user_id, memory_id)

    # ==================== 读取 ====================

    async def get_snapshot(
            self,
            user_id: str,
            memory_scope: str = MemoryScope.SHARED.value,
            bot_id: str = "",
            project_id: str = "",
    ) -> Optional[str]:
        """构建会话启动冻结快照文本(预算硬顶内按最近优先)

        项目域: 项目约定与用户域偏好叠加(项目优先), 个人偏好不因入项目而消失;
        Bot角色域: 分片为空时回退shared全局兜底(冷启动不空窗)。
        Returns:
            快照文本; 无记忆/异常时返回None(零注入)
        """
        scope, scope_bot_id, scope_project_id = _normalize_scope(
            memory_scope, bot_id, project_id,
        )
        if scope == MemoryScope.PROJECT.value:
            memories = _merge_memories(
                await self._list_active(user_id, scope, "", scope_project_id),
                await self._list_active(user_id, MemoryScope.SHARED.value, "", ""),
            )
        else:
            memories = await self._list_active(user_id, scope, scope_bot_id, "")
            if not memories and scope == MemoryScope.ISOLATED.value:
                memories = await self._list_active(
                    user_id, MemoryScope.SHARED.value, "", "")
        if not memories:
            return None
        lines: List[str] = []
        used = 0
        for memory in memories:
            label = _CATEGORY_LABELS.get(memory.category, memory.category)
            line = f"- [{label}] {memory.content}"
            # +1为行间换行符: 计入预算防join后超顶
            if used + len(line) + 1 > SNAPSHOT_MAX_CHARS:
                break  # 预算硬顶: 超出部分丢弃(最近优先, 截断记录debug)
            lines.append(line)
            used += len(line) + 1
        if not lines:
            return None
        logger.debug(
            f"user[{user_id}] memory snapshot injected {len(lines)} memories/{used} chars (scope={scope})"
        )
        return "\n".join(lines)

    async def search(
            self,
            user_id: str,
            query: str,
            top_k: int = _DEFAULT_TOP_K,
            extra_tokens: Optional[List[str]] = None,
            fetch_k: Optional[int] = None,
            memory_scope: str = MemoryScope.SHARED.value,
            bot_id: str = "",
            project_id: str = "",
    ) -> List[UserMemory]:
        """按关键词检索用户active记忆(异常降级为空)

        Args:
            extra_tokens: C3查询扩展token(并入OR串, 原词在前优先)
            fetch_k: C3宽召回内部检索条数(None=取top_k; 返回可能超top_k由调用方截断)
            memory_scope/bot_id/project_id: 分域; 分片为空时回退shared兜底
        """
        tokens = tokenize(query)
        if extra_tokens:
            seen = set(tokens)
            tokens += [t for t in extra_tokens if t not in seen]
        tokens = tokens[:_MAX_QUERY_TOKENS]
        if not tokens:
            return []
        effective_top_k = max(1, min(top_k, _MAX_TOP_K))
        fetch_limit = effective_top_k if fetch_k is None else max(
            effective_top_k, min(int(fetch_k), _MAX_FETCH_K))
        scope, scope_bot_id, scope_project_id = _normalize_scope(
            memory_scope, bot_id, project_id,
        )
        query_tsquery = join_tokens(tokens, separator=" | ")
        if scope == MemoryScope.PROJECT.value:
            # 项目约定 + 个人偏好叠加(项目命中优先), 个人偏好不因入项目而丢失
            hits = _merge_memories(
                await self._search_scope(
                    user_id, query_tsquery, fetch_limit, scope, "", scope_project_id),
                await self._search_scope(
                    user_id, query_tsquery, fetch_limit,
                    MemoryScope.SHARED.value, "", ""),
            )[:fetch_limit]
        else:
            hits = await self._search_scope(
                user_id, query_tsquery, fetch_limit, scope, scope_bot_id, "",
            )
            if not hits and scope == MemoryScope.ISOLATED.value:
                hits = await self._search_scope(
                    user_id, query_tsquery, fetch_limit,
                    MemoryScope.SHARED.value, "", "",
                )
        return hits

    async def list_memories(self, user_id: str) -> List[UserMemory]:
        """我的记忆页列表(active条目; 不限域, 异常降级为空)

        Args:
            user_id: 用户 ID
        """
        return await self._list_active(user_id, None, "", "")

    async def _search_scope(
            self,
            user_id: str,
            query_tsquery: str,
            fetch_limit: int,
            memory_scope: str,
            bot_id: str,
            project_id: str,
    ) -> List[UserMemory]:
        try:
            async with self._uow_factory() as uow:
                return await uow.user_memory.search(
                    user_id=user_id,
                    query_tsquery=query_tsquery,
                    top_k=fetch_limit,
                    memory_scope=memory_scope,
                    bot_id=bot_id,
                    project_id=project_id,
                )
        except Exception as e:
            logger.warning(f"user memory retrieval failed (degraded to empty result): user={user_id}, error={e}")
            return []

    async def _list_active(
            self,
            user_id: str,
            memory_scope: Optional[str],
            bot_id: str,
            project_id: str,
    ) -> List[UserMemory]:
        try:
            async with self._uow_factory() as uow:
                return await uow.user_memory.list_by_user(
                    user_id, active_only=True, limit=_MAX_ITEMS,
                    memory_scope=memory_scope, bot_id=bot_id, project_id=project_id,
                )
        except Exception as e:
            logger.warning(f"failed to query user memory (degraded to empty): user={user_id}, error={e}")
            return []