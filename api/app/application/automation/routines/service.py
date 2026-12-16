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

"""Q5例程应用服务: 会话轨迹蒸馏→例程库管理(CRUD/启停)→触发绑定渲染

设计要点(演进方案Q5, 对齐Grok Bot Routine"录一次→复用"):
- 蒸馏: 从既有会话末段对话经fast档LLM泛化为参数化任务模板({{槽位}}),
  首选档失败逐档升级重试(planner→main),全档失败降级"原文模板"(首条用户
  消息,零槽位)——创建永不因LLM不可用而失败
- 归属红线: 所有操作按user_id属主校验(不存在/非属主统一404,防枚举)
- 删除保护: 有定时任务绑定的例程拒绝删除(先解绑)
- 触发渲染: 供automation_service(trigger_webhook)与task_executor(定时/手动)
  共用的render_for_trigger——例程停用/缺失降级返回None,调用方回退静态message
"""
import asyncio
import json
import re
import logging
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from app.application.errors.exceptions import NotFoundError, ValidationError
from app.domain.ports.llm.llm import LLM
from app.domain.automation.models.routine import Routine, RoutineSlot
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.automation.routine_renderer import render_routine_template
from app.core.features import is_reply_language_enabled
from app.core.i18n import localized
from app.domain.agents.language import resolve_working_language
from app.domain.agents.prompts.registry.packs import localize_assistive_prompt

logger = logging.getLogger(name=__name__)

# 蒸馏送审对话规模(与记忆提取同预算护栏)
_MAX_DIALOG_TURNS = 20
_MAX_TURN_CHARS = 600
# 事件扫描窗口: 须覆盖会话首个user消息(首条用户指令是降级模板与蒸馏
# 泛化的锚点)——倒序取N条会丢弃最早事件,窗口过小致user消息被截(二十轮
# E2E实证326事件会话取300丢首条user消息→first_user_message空→降级模板
# 空落库)。送审规模由_MAX_DIALOG_TURNS/CHARS二次收敛,扫描窗口只求完整。
_RECENT_EVENT_SCAN_LIMIT = 1000
# 蒸馏LLM硬超时(秒): 手动创建为同步请求,超时走降级模板
_EXTRACTION_TIMEOUT_SECONDS = 20
# 单例程槽位上限(防LLM输出膨胀)
_MAX_SLOTS = 12
# 轨迹送审清洗: 剔除C0/C1控制字符(保留\n\t)——会话消息可能携带历史工具
# 输出残留的控制字符,直接进LLM请求体会破坏JSON序列化(二十轮E2E实证
# DeepSeek API 422 "missing field role"于content字符串中途)
_TRAJECTORY_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


class RoutineService:
    """例程应用服务(蒸馏/管理/触发渲染)"""

    def __init__(
            self, uow_factory: Callable[[], IUnitOfWork],
            llm: Optional[LLM] = None, fallback_llms: Optional[List[LLM]] = None,
    ) -> None:
        """构造函数

        Args:
            uow_factory: 工作单元工厂
            llm: 蒸馏首选LLM(fast档,由DI解析);None时蒸馏降级原文模板
            fallback_llms: 逐档升级回退链(planner→main,同配置已在DI层去重):
                首选档调用/解析失败时依次升级重试(二十一轮: fast档API 422等故障韧性)
        """
        self._uow_factory = uow_factory
        self._llm_chain = [l for l in [llm, *(fallback_llms or [])] if l is not None]

    # ==================== 蒸馏创建 ====================

    async def create_from_session(
            self, user_id: str, session_id: str, name: str,
    ) -> Routine:
        """从既有会话蒸馏创建例程(属主校验→轨迹加载→LLM蒸馏→落库)

        蒸馏失败(无LLM/超时/解析失败)降级为原文模板(首条用户消息),创建不失败。

        Args:
            user_id: 用户 ID
            session_id: 会话 ID
            name: 名称
        """
        name = (name or "").strip()
        if not name:
            raise ValidationError("Routine name cannot be empty")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
            if session is None or session.user_id != user_id:
                raise NotFoundError(localized("Session [{session_id}] not found", session_id=session_id))
            dialog_events = await uow.session.get_recent_dialog_messages(
                session_id, limit=_RECENT_EVENT_SCAN_LIMIT,
            )
        trajectory, first_user_message = self._build_trajectory(dialog_events)
        if not trajectory:
            raise ValidationError("The session has no usable conversation history, so a routine cannot be created")

        template, slots, steps_digest, description = await self._distill(
            trajectory, fallback_message=first_user_message,
        )
        routine = Routine(
            user_id=user_id,
            name=name[:50],
            description=description[:200],
            template=template,
            slots=slots,
            steps_digest=steps_digest,
            source_session_id=session_id,
        )
        async with self._uow_factory() as uow:
            await uow.routine.save(routine)
        logger.info(
            f"user[{user_id}] from session[{session_id}] created routine[{routine.id}]: {name}"
            f" (slots={len(slots)})"
        )
        return routine

    @staticmethod
    def _build_trajectory(events: List[Dict]) -> Tuple[str, str]:
        """把对话事件拼装为蒸馏送审文本(返回(轨迹文本, 首条用户消息))"""
        lines = []
        first_user_message = ""
        for event in events:
            role = event.get("role")
            message = str(event.get("message") or "").strip()
            if role not in ("user", "assistant") or not message:
                continue
            if role == "assistant" and not event.get("is_final"):
                continue  # 中间轮噪音
            if role == "user" and not first_user_message:
                first_user_message = message
            lines.append(f"[{role}] {message[:_MAX_TURN_CHARS]}")
        dialog = "\n".join(lines[-_MAX_DIALOG_TURNS:])
        # 控制字符清洗(保留\n\t): 防历史工具输出残留字符破坏LLM请求JSON
        dialog = _TRAJECTORY_CONTROL_CHARS.sub("", dialog)
        return dialog, first_user_message

    async def _distill(
            self, trajectory: str, fallback_message: str,
    ) -> Tuple[str, List[RoutineSlot], str, str]:
        """LLM蒸馏(轨迹→模板+槽位+步骤摘要);逐档升级重试,全档失败降级原文模板"""
        if not self._llm_chain:
            return fallback_message, [], "", ""
        from app.domain.agents.prompts.fragments import (
            ROUTINE_EXTRACTION_PROMPT_ZH,
            ROUTINE_EXTRACTION_PROMPT_EN,
        )
        # 蒸馏提示词按轨迹语言选择；开关关闭或中文轨迹沿用中文母版
        language = resolve_working_language(trajectory) if is_reply_language_enabled() else None
        template = (
            ROUTINE_EXTRACTION_PROMPT_ZH
            if language in (None, "zh")
            else ROUTINE_EXTRACTION_PROMPT_EN
        )
        # replace渲染(二十轮E2E实证教训,与P11 wrapper同构): format的
        # {{}}转义会把"双花括号占位"渲染成单花括号展示给LLM——LLM照
        # 单花括号输出致槽位全被过滤;replace保持{{槽位}}原样到达
        prompt = template.replace("{trajectory}", trajectory)
        prompt = localize_assistive_prompt(prompt, trajectory)
        last_error: Optional[Exception] = None
        for tier, llm in enumerate(self._llm_chain):
            try:
                response = await asyncio.wait_for(
                    llm.invoke(
                        # role必填(二十一轮E2E实锤二十轮"422观察项"根因): DeepSeek
                        # 严格校验messages[].role,缺字段确定性422"missing field
                        # role"曾误判网关侧——与全库其余调用方对齐补齐role
                        messages=[{"role": "user", "content": prompt}],
                        tools=None,
                        response_format=None,
                    ),
                    timeout=_EXTRACTION_TIMEOUT_SECONDS,
                )
                raw = str((response or {}).get("content", "") or "")
                return self._parse_distill_payload(raw)
            except Exception as e:
                last_error = e
                logger.warning(f"routine distillation tier {tier + 1}/{len(self._llm_chain)} failed: {e}")
        logger.warning(f"routine distillation all tiers failed, degraded to original template: {last_error}")
        return fallback_message, [], "", ""

    @staticmethod
    def _parse_distill_payload(raw: str) -> Tuple[str, List[RoutineSlot], str, str]:
        """解析蒸馏输出(模板+槽位+步骤摘要+描述);输出无效抛异常由调用方逐档重试"""
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("蒸馏输出无JSON体")
        payload = json.loads(raw[start:end + 1])
        template = str(payload.get("template") or "").strip()
        if not template:
            raise ValueError("蒸馏模板为空")
        slots = []
        for item in (payload.get("slots") or [])[:_MAX_SLOTS]:
            slot_name = str(item.get("name") or "").strip()
            if not slot_name:
                continue
            canonical = "{{" + slot_name + "}}"
            if canonical not in template and "{" + slot_name + "}" in template:
                # 槽位锚定归一: 小模型蒸馏高频漏写双花括号(二十轮E2E实证
                # 单花括号模板致槽位定义被过滤清零,参数化语义全失)——按
                # 声明的槽位名把单花括号占位升级为渲染器约定的双花括号
                template = template.replace("{" + slot_name + "}", canonical)
            if canonical in template:
                slots.append(RoutineSlot(
                    name=slot_name[:50],
                    description=str(item.get("description") or "")[:200],
                    default_value=str(item.get("default_value") or "")[:200],
                ))
        steps_digest = str(payload.get("steps_digest") or "")[:1000]
        description = str(payload.get("description") or "")[:200]
        return template, slots, steps_digest, description

    # ==================== 管理 ====================

    async def list_routines(self, user_id: str) -> List[Routine]:
        """查询用户的所有例程

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.routine.get_by_user(user_id)

    async def count_task_bindings(self, user_id: str, routine_id: str) -> int:
        """统计绑定该例程的定时任务数(归属校验后委托仓储)

        Args:
            user_id: 用户 ID
            routine_id: 例行任务 ID
        """
        await self._get_owned(user_id, routine_id)
        async with self._uow_factory() as uow:
            return await uow.routine.count_task_bindings(routine_id)

    async def get_routine(self, user_id: str, routine_id: str) -> Routine:
        """获取例程详情(含归属校验)

        Args:
            user_id: 用户 ID
            routine_id: 例行任务 ID
        """
        return await self._get_owned(user_id, routine_id)

    async def update_routine(self, user_id: str, routine_id: str, **updates) -> Routine:
        """更新例程(名称/描述/模板/槽位/启停;模板或槽位变更递增version)

        Args:
            user_id: 用户 ID
            routine_id: 例行任务 ID
        """
        routine = await self._get_owned(user_id, routine_id)
        changed_semantics = False
        if "name" in updates and str(updates["name"] or "").strip():
            routine.name = str(updates["name"]).strip()[:50]
        if "description" in updates:
            routine.description = str(updates["description"] or "")[:200]
        if "template" in updates and str(updates["template"] or "").strip():
            new_template = str(updates["template"]).strip()
            changed_semantics = changed_semantics or new_template != routine.template
            routine.template = new_template
        if "slots" in updates and isinstance(updates["slots"], list):
            new_slots = [RoutineSlot.model_validate(s) for s in updates["slots"][:_MAX_SLOTS]]
            changed_semantics = changed_semantics or new_slots != routine.slots
            routine.slots = new_slots
        if "enabled" in updates and updates["enabled"] is not None:
            routine.enabled = bool(updates["enabled"])
        if changed_semantics:
            routine.version += 1
        routine.updated_at = datetime.now()
        async with self._uow_factory() as uow:
            await uow.routine.save(routine)
        return routine

    async def delete_routine(self, user_id: str, routine_id: str) -> None:
        """删除例程(有任务绑定时拒绝,先解绑)

        Args:
            user_id: 用户 ID
            routine_id: 例行任务 ID
        """
        await self._get_owned(user_id, routine_id)
        async with self._uow_factory() as uow:
            bindings = await uow.routine.count_task_bindings(routine_id)
        if bindings > 0:
            raise ValidationError(
                localized("Routine [{routine_id}] is still bound to {bindings} scheduled tasks, unbind them first", routine_id=routine_id, bindings=bindings)
            )
        async with self._uow_factory() as uow:
            await uow.routine.delete_by_id(routine_id)
        logger.info(f"user[{user_id}] deleted routine[{routine_id}]")

    async def _get_owned(self, user_id: str, routine_id: str) -> Routine:
        """加载属主例程(不存在/非属主统一404,防枚举)"""
        async with self._uow_factory() as uow:
            routine = await uow.routine.get_by_id(routine_id)
        if routine is None or routine.user_id != user_id:
            raise NotFoundError(localized("Routine [{routine_id}] not found", routine_id=routine_id))
        return routine

    # ==================== 触发渲染(automation/executor共用) ====================

    async def render_for_trigger(
            self, routine_id: str, context: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """渲染例程模板为触发消息(供定时/webhook/手动触发统一调用)

        Returns:
            渲染后消息;例程缺失/停用/渲染异常返回None(调用方降级用任务静态message)
        """
        try:
            async with self._uow_factory() as uow:
                routine = await uow.routine.get_by_id(routine_id)
            if routine is None or not routine.enabled:
                logger.info(f"routine[{routine_id}] missing or disabled, triggering fallback static instruction")
                return None
            slot_defaults = {s.name: s.default_value for s in routine.slots}
            message, _unfilled = render_routine_template(
                routine.template, slot_defaults, context or {}, datetime.now(),
            )
            return message
        except Exception as e:
            logger.warning(f"routine[{routine_id}] trigger rendering error (degraded to static instruction): {e}")
            return None