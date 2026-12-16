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

"""会话终局记忆/技能自动提取(M3可选档, 方案§5.3后台自动提取+§5.4自动技能闭环合并)

设计要点(方案R4应对: 默认关闭+planner轻量档+频控):
- 挂载于AgentTaskRunner.invoke()终局finally(fire-and-forget后台任务);
- 频控: Redis SETNX每会话仅提取一次(TTL 7天防重复会话重试);
- 提取: planner轻量LLM审查末段对话(用户稳定偏好/事实/可复用方法),
  输出严格JSON → 经UserMemoryService/SkillCatalogService保存(规范校验+幂等);
- 全链路降级: 任何异常静默放弃(后台增强能力绝不影响会话主链路)。
"""
import json
import logging
from typing import Callable, Optional

from app.application.memory.user.service import (
    UserMemoryService,
    resolve_session_scope,
)
from app.application.skills.service import SkillCatalogService
from app.core.features import is_project_memory_enabled, is_reply_language_enabled
from app.domain.agents.language import resolve_working_language
from app.domain.agents.prompts.registry.packs import localize_assistive_prompt
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.ports.runtime.providers import get_redis

logger = logging.getLogger(__name__)

# 频控键(TTL内同一会话仅提取一次)
_EXTRACT_LOCK_KEY = "memory:extracted:{session_id}"
_EXTRACT_LOCK_TTL_SECONDS = 7 * 24 * 3600
# 送审对话末段条数与单条截断(控制planner成本, R4预算约束)
_MAX_DIALOG_TURNS = 20
_MAX_TURN_CHARS = 500
# 事件扫描上限(先取最近N条事件,再筛user/assistant最终消息)
_RECENT_EVENT_SCAN_LIMIT = 200

_EXTRACTION_PROMPT_ZH = """你是记忆策展助手。审查以下用户与智能体的对话末段, 提炼值得跨会话记住的信息。

只提取"稳定可复用"的内容, 严格标准:
- 记忆(memories): 用户明确表达的稳定偏好(表达/流程/工具习惯)、身份/环境等长期事实、长期项目背景;
  一次任务内的临时上下文、单次交付细节不要提取。
- 技能(skills): 对话中完成的、未来很可能重复出现的任务方法(固定流程/可复用步骤);
  name须小写字母数字连字符, description一句话≤60字符, content为完整Markdown操作指南。

不确定是否值得保留的一律放弃(宁缺毋滥)。无值得提取的内容时返回空数组。

对话内容:
{dialog}

仅输出JSON(无其他文字):
{{"memories": [{{"content": "...", "category": "preference|fact|project"}}], "skills": [{{"name": "...", "description": "...", "content": "..."}}]}}"""

_EXTRACTION_PROMPT_EN = """You are a memory curation assistant. Review the recent segment of the user-agent conversation below and extract information worth remembering across sessions.

Extract only "stable and reusable" content, with strict standards:
- memories: stable preferences explicitly stated by the user (expression/process/tool habits), long-term facts such as identity or environment, and long-term project background;
  do not extract temporary context within a single task or one-off delivery details.
- skills: task methods completed in the conversation that are likely to recur (fixed workflows/reusable steps);
  name must use lowercase letters, digits, and hyphens; description is one sentence of at most 60 characters; content is a complete Markdown operation guide.

When in doubt, drop it (better to miss than to keep noise). Return empty arrays when nothing is worth extracting.

Conversation:
{dialog}

Output JSON only (no other text):
{{"memories": [{{"content": "...", "category": "preference|fact|project"}}], "skills": [{{"name": "...", "description": "...", "content": "..."}}]}}"""


class MemoryExtractionService:
    """会话终局自动提取: 频控→取末段对话→planner轻量LLM提炼→幂等落库"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]):
        self._uow_factory = uow_factory
        self._memory_service = UserMemoryService(uow_factory=uow_factory)
        self._skill_service = SkillCatalogService(uow_factory=uow_factory)

    async def extract_for_session(
            self, session_id: str, llm,
            memory_scope: str = "shared", bot_id: str = "",
    ) -> None:
        """终局提取入口(调用方保证fire-and-forget; 本方法自身全降级)

        Args:
            llm: planner轻量LLM(仅用invoke, 不流式)
            memory_scope/bot_id: 分域入参, 与memory工具/tool链路同源;
              项目域由会话归属与开关共同解析(P1-1)
        """
        try:
            session = await self._resolve_session(session_id)
            if session is None or not session.user_id:
                return
            user_id = session.user_id
            if not await self._acquire_lock(session_id):
                return  # 频控: 该会话已提取过
            dialog = await self._load_recent_dialog(session_id)
            if not dialog:
                return
            payload = await self._extract_with_llm(llm, dialog)
            if not payload:
                return
            scope, scope_bot_id, scope_project_id = resolve_session_scope(
                memory_scope, bot_id, getattr(session, "project_id", None),
                is_project_memory_enabled(),
            )
            await self._persist(
                user_id, session_id, payload,
                memory_scope=scope, bot_id=scope_bot_id, project_id=scope_project_id,
            )
        except Exception as e:
            logger.debug(f"session[{session_id}] memory auto extraction degraded, abandoned: {e}")

    # ── 内部步骤 ─────────────────────────────────────────────

    async def _resolve_session(self, session_id: str):
        async with self._uow_factory() as uow:
            return await uow.session.get_by_id(session_id)

    async def _acquire_lock(self, session_id: str) -> bool:
        """SETNX频控: True=获得提取权"""
        try:
            r = get_redis().client
            return bool(await r.set(
                _EXTRACT_LOCK_KEY.format(session_id=session_id), "1",
                nx=True, ex=_EXTRACT_LOCK_TTL_SECONDS,
            ))
        except Exception as e:
            logger.debug(f"extraction frequency control check failed (degraded to allow, abandoning): {e}")
            return False  # Redis异常时放弃(频控宁严勿滥)

    async def _load_recent_dialog(self, session_id: str) -> str:
        """取末段user/assistant最终消息(拼接为审查文本)

        通过仓储读取事件载荷,应用层不直接依赖ORM模型与SQL细节。
        """
        async with self._uow_factory() as uow:
            events = await uow.session.get_recent_dialog_messages(
                session_id, limit=_RECENT_EVENT_SCAN_LIMIT,
            )
        lines = []
        for event in events:
            if len(lines) >= _MAX_DIALOG_TURNS * 2:
                break
            role = event.get("role")
            message = event.get("message") or ""
            if role not in ("user", "assistant"):
                continue
            if role == "assistant" and not event.get("is_final"):
                continue  # 中间轮噪音(生产实勘: 思考/状态行占九成)
            text = str(message).strip()[:_MAX_TURN_CHARS]
            if text:
                lines.append(f"[{role}] {text}")
        return "\n".join(lines[-_MAX_DIALOG_TURNS:])

    async def _extract_with_llm(self, llm, dialog: str) -> Optional[dict]:
        # LLM接口契约: 消息列表入参, 返回normalized dict(content键)——对齐deep_research用法
        # 提示词按对话语言选择；开关关闭或中文对话沿用中文母版
        language = resolve_working_language(dialog) if is_reply_language_enabled() else None
        template = (
            _EXTRACTION_PROMPT_ZH if language in (None, "zh") else _EXTRACTION_PROMPT_EN
        )
        messages = [{"role": "user", "content": localize_assistive_prompt(
            template.format(dialog=dialog), dialog
        )}]
        response = await llm.invoke(messages=messages)
        raw = str((response or {}).get("content", "") or "")
        # 容错定位JSON体(LLM可能包裹markdown围栏)
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            payload = json.loads(raw[start:end + 1])
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        payload["memories"] = payload.get("memories") or []
        payload["skills"] = payload.get("skills") or []
        return payload

    async def _persist(
            self, user_id: str, session_id: str, payload: dict,
            memory_scope: str = "shared", bot_id: str = "", project_id: str = "",
    ) -> None:
        saved_memories = saved_skills = 0
        for item in payload["memories"][:5]:  # 单次上限(预算护栏)
            content = str(item.get("content", "")).strip()
            category = str(item.get("category", "fact"))
            if content:
                created, _ = await self._memory_service.save(
                    user_id, content, category, source_session_id=session_id,
                    memory_scope=memory_scope, bot_id=bot_id, project_id=project_id,
                )
                saved_memories += int(created)
        for item in payload["skills"][:2]:
            name = str(item.get("name", "")).strip()
            description = str(item.get("description", "")).strip()
            content = str(item.get("content", "")).strip()
            if name and description and content:
                created, _ = await self._skill_service.save_skill(
                    user_id, name, description, content,
                    source_session_id=session_id,
                )
                saved_skills += int(created)
        if saved_memories or saved_skills:
            logger.info(
                f"session[{session_id}] auto extraction completed: memories={saved_memories}, skills={saved_skills}"
            )
