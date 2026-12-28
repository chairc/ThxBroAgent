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

"""技能中心对话提炼 Mixin。

承载会话归属校验、对话上下文加载、草稿蒸馏、草稿字段归一化与正文组装，
保持原 LLM 超时/降级/清洗与权限契约。
"""
import asyncio
import hashlib
import json
import logging
import re
from typing import List, Optional, Tuple

from app.application.skills.skill_catalog_errors import SkillAccessError
from app.application.skills.skill_catalog_limits import (
    _CONTROL_CHARS,
    _EXTRACTION_TIMEOUT_SECONDS,
    _MAX_ANSWER_CHARS,
    _MAX_BODY_CHARS,
    _MAX_QUESTION_CHARS,
    _MIN_ANSWER_CHARS,
)
from app.core.features import is_reply_language_enabled
from app.domain.agents.language import resolve_working_language
from app.domain.agents.prompts.registry.packs import localize_assistive_prompt
from app.domain.skills.models.skill_catalog import (
    SKILL_SOURCE_CONVERSATION,
    SkillRecord,
)

logger = logging.getLogger(__name__)


class _DraftInsufficientError(Exception):
    """LLM判定回答不足以形成可复用技能(非故障, 不再逐档重试/降级)"""


class SkillDraftMixin:
    """技能中心对话提炼职责"""

    async def assert_session_owned(self, user_id: str, session_id: str) -> None:
        """仅校验会话归属(保存草稿时复用, 避免再次触发LLM提炼)

        Args:
            user_id: 用户 ID
            session_id: 会话 ID
        """
        if not session_id:
            raise ValueError("session_id 不能为空")
        await self._load_owned_session(user_id, session_id)

    async def _load_owned_session(self, user_id: str, session_id: str):
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if session is None:
            raise SkillAccessError("Session not found")
        if session.user_id and session.user_id != user_id:
            raise SkillAccessError("You cannot read this session")
        return session

    async def _find_same_name_skill(self, user_id: str, name: str) -> Optional[SkillRecord]:
        """同名个人技能探测(仅用于草稿告警, 查询异常静默忽略)"""
        try:
            async with self._uow_factory() as uow:
                return await uow.skill_catalog.get_by_name(
                    name, owner_user_id=user_id, include_content=False,
                )
        except Exception as e:
            logger.debug(f"same-name skill probe failed (ignored): {e}")
            return None

    async def _distill_draft(
            self, title: str, question: str, answer: str,
    ) -> Optional[dict]:
        """LLM结构化提炼回答为技能草稿;逐档升级重试,全档失败返回None降级模板"""
        if not self._llm_chain:
            return None
        from app.domain.agents.prompts.fragments import (
            SKILL_EXTRACTION_PROMPT_ZH,
            SKILL_EXTRACTION_PROMPT_EN,
        )
        # 提炼提示词按素材语言选择；开关关闭或中文素材沿用中文母版
        source_text = f"{question or title}\n{answer}"
        language = resolve_working_language(source_text) if is_reply_language_enabled() else None
        template = (
            SKILL_EXTRACTION_PROMPT_ZH
            if language in (None, "zh")
            else SKILL_EXTRACTION_PROMPT_EN
        )
        # replace渲染(非format): 内容含花括号时format会抛错或误替换
        prompt = (
            template
            .replace("{question}", question or f"（会话标题：{title}）")
            .replace("{answer}", answer)
        )
        prompt = localize_assistive_prompt(prompt, source_text)
        last_error: Optional[Exception] = None
        for tier, llm in enumerate(self._llm_chain):
            try:
                response = await asyncio.wait_for(
                    llm.invoke(
                        messages=[{"role": "user", "content": prompt}],
                        tools=None,
                        response_format=None,
                    ),
                    timeout=_EXTRACTION_TIMEOUT_SECONDS,
                )
                raw = str((response or {}).get("content", "") or "")
                return self._parse_draft_payload(raw)
            except _DraftInsufficientError:
                raise
            except Exception as e:
                last_error = e
                logger.warning(f"conversation distillation tier {tier + 1}/{len(self._llm_chain)} failed: {e}")
        logger.warning(f"conversation distillation all tiers failed, degraded to original template: {last_error}")
        return None

    @staticmethod
    def _parse_draft_payload(raw: str) -> dict:
        """解析提炼输出(insufficient/name/description/content);无效抛异常由调用方逐档重试"""
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("提炼输出无JSON体")
        payload = json.loads(raw[start:end + 1])
        if not isinstance(payload, dict):
            raise ValueError("提炼输出不是JSON对象")
        if payload.get("insufficient"):
            reason = str(payload.get("reason") or "").strip()[:100]
            raise _DraftInsufficientError(reason or "该回答缺少可复用的操作步骤")
        content = str(payload.get("content") or "").strip()
        if len(content) < _MIN_ANSWER_CHARS:
            raise ValueError("提炼正文过短")
        payload["content"] = content
        return payload

    @staticmethod
    def _normalize_skill_name(raw, fallback: str) -> str:
        """归一技能名: 小写/非法字符转连字符/去首尾连字符, 不合规回退自动名"""
        slug = re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")[:64]
        if not slug or not re.match(r"^[a-z0-9][a-z0-9-]*$", slug):
            return fallback
        return slug

    @staticmethod
    def _normalize_description(raw, fallback: str) -> str:
        """归一描述: 压平空白/截断到索引有效长度60字符"""
        text = re.sub(r"\s+", " ", str(raw or "")).strip()
        return (text or fallback)[:60]

    @staticmethod
    def _find_assistant_answer(session, message_id: str) -> Tuple[str, str, str]:
        """定位目标助手回答及其前一条用户提问(优先ID精确匹配)

        Returns:
            (回答正文, 消息ID, 前一条用户提问; 无则空串)
        """
        events = list(session.events or [])
        candidates = []
        for idx, event in enumerate(events):
            if getattr(event, "type", "") != "message":
                continue
            if getattr(event, "role", "") != "assistant":
                continue
            if getattr(event, "is_thinking", False) or getattr(event, "is_heartbeat", False):
                continue
            text = (getattr(event, "message", "") or "").strip()
            if text:
                candidates.append((idx, getattr(event, "id", ""), text))
        chosen: Optional[Tuple[int, str, str]] = None
        if message_id:
            for item in candidates:
                if item[1] == message_id:
                    chosen = item
                    break
        if chosen is None and candidates:
            chosen = candidates[-1]
        if chosen is None:
            # 回退: 会话最终消息(历史数据可能未保留事件)
            return (session.latest_message or "").strip(), message_id or "", ""
        question = ""
        for idx in range(chosen[0] - 1, -1, -1):
            event = events[idx]
            if getattr(event, "type", "") != "message":
                continue
            if getattr(event, "role", "") != "user":
                continue
            if getattr(event, "is_thinking", False) or getattr(event, "is_heartbeat", False):
                continue
            text = (getattr(event, "message", "") or "").strip()
            if text:
                question = text
                break
        return chosen[2], chosen[1], question

    @staticmethod
    def _compose_draft_body(title: str, answer: str) -> str:
        heading = re.sub(r"\s+", " ", title or "对话提炼技能").strip() or "对话提炼技能"
        excerpt = answer[:8000]
        return (
            f"# {heading}\n\n"
            "## 适用场景\n"
            "当任务与上述标题描述的场景相似时使用本技能。\n\n"
            "## 操作步骤\n"
            f"{excerpt}\n\n"
            "## 注意事项\n"
            "- 本技能由对话内容整理，请人工确认步骤与命令的准确性。\n"
            "- 执行前确认环境依赖与权限；不要把未经审核的脚本直接投入生产。\n"
        )

    async def extract_draft(
            self, user_id: str, session_id: str, message_id: str = "",
    ) -> dict:
        """从用户拥有的会话回答生成技能草稿(不自动保存)

        提炼走轻量LLM档位链, 输出结构化JSON(名称/描述/正文)后归一校验;
        LLM全档不可用时降级为原文模板草稿(功能不中断); 回答不足以形成
        可复用方法时明确报错, 不硬编步骤。同名个人技能仅提示冲突。

        Args:
            user_id: 用户 ID
            session_id: 会话 ID
            message_id: 消息 ID
        """
        if not session_id:
            raise ValueError("session_id 不能为空")
        session = await self._load_owned_session(user_id, session_id)

        answer, resolved_message_id, question = self._find_assistant_answer(session, message_id)
        if not answer or len(answer.strip()) < _MIN_ANSWER_CHARS:
            raise ValueError("该回答内容不足，暂无法提炼出可复用方法，请选择内容更完整的回答")
        answer = _CONTROL_CHARS.sub("", answer.strip())[:_MAX_ANSWER_CHARS]
        question = _CONTROL_CHARS.sub("", question.strip())[:_MAX_QUESTION_CHARS]
        title = (session.title or "").strip()

        digest = hashlib.md5(
            f"{session_id}:{resolved_message_id}:{answer[:200]}".encode("utf-8")
        ).hexdigest()[:8]
        fallback_name = f"conv-skill-{digest}"
        fallback_description = (
            re.sub(r"[#>*`\n\r\t]+", " ", title or "从对话提炼的可复用方法").strip()
            or "从对话提炼的可复用方法"
        )[:1000]

        warnings: List[str] = []
        try:
            payload = await self._distill_draft(title, question, answer)
        except _DraftInsufficientError as e:
            raise ValueError(f"该回答缺少可复用的操作步骤，暂无法提炼为技能：{e}")
        if payload is None:
            name, description = fallback_name, fallback_description
            body = self._compose_draft_body(title, answer)
            warnings.append("AI 提炼暂不可用，已按回答原文生成草稿，请仔细确认名称、描述与步骤后保存")
        else:
            name = self._normalize_skill_name(payload.get("name"), fallback_name)
            if name == fallback_name:
                warnings.append("AI 建议的技能名不符合命名规范，已改为自动生成的名称，请手动调整")
            raw_description = re.sub(r"\s+", " ", str(payload.get("description") or "")).strip()
            description = self._normalize_description(raw_description, fallback_description)
            if not raw_description:
                warnings.append("AI 未给出技能描述，已使用会话标题，请手动调整")
            elif len(raw_description) > 1000:
                warnings.append("AI 描述超过1000字符已截断，请确认语义完整")
            body = str(payload.get("content") or "").strip()[:_MAX_BODY_CHARS]
            warnings.append("草稿由 AI 从对话整理，请确认名称、描述与步骤后再保存")

        existing = await self._find_same_name_skill(user_id, name)
        if existing is not None:
            warnings.append(
                f"你已拥有同名技能「{name}」，直接保存会因重名失败；"
                f"请改名，或到技能中心编辑该技能（编辑将生成新版本）"
            )

        return {
            "name": name,
            "description": description,
            "content": body,
            "source_session_id": session_id,
            "source_message_id": resolved_message_id,
            "source_type": SKILL_SOURCE_CONVERSATION,
            "warnings": warnings,
        }
