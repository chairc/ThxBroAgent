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

"""PlannerAgent 计划更新编排辅助。

从 update_plan 拆出的更新 query 构建、计划 JSON 解析与判据收敛、
已完成前缀保留/步骤去重继承/ID 收敛/扩展追加合并，以及修订说明生成；
不改变提示词包、步骤状态或 PlanEvent 产出顺序。
"""
import logging
from typing import List, Optional

from app.domain.agents.delivery.deliverable_verifier import normalize_acceptance_criteria
from app.domain.agents.language import with_language_block
from app.domain.sessions.models.plan import ExecutionStatus, Plan, Step

logger = logging.getLogger(__name__)


class PlannerUpdateMixin:
    """计划更新子步骤职责"""

    def _build_update_plan_query(self, plan: Plan, step: Step, language: Optional[str], pack) -> str:
        """构建计划更新 query（前序上下文、语言块与失败恢复指令）"""
        prior_steps_context = self._build_prior_steps_context(plan, step.id)
        query = pack.update_plan.format(
            plan=plan.model_dump_json(),
            step=step.model_dump_json(),
            prior_steps_context=prior_steps_context,
        )
        query = with_language_block(query, language)

        # 失败步骤追加恢复决策指令,引导LLM选择重试/跳过/终止
        if step.status == ExecutionStatus.FAILED:
            query += self._build_recovery_directive(step)
        return query

    async def _parse_updated_plan(self, message: str, language: Optional[str]) -> Optional[Plan]:
        """解析 LLM 更新计划 JSON 并收敛判据与语言，失败返回 None"""
        try:
            parsed_obj = await self._json_parser.invoke(message)
            updated_plan = Plan.model_validate(parsed_obj)
            if language:
                updated_plan.language = language
            # 同create_plan: 更新计划时同样收敛判据格式,防止非法判据回流
            normalize_acceptance_criteria(updated_plan)
            return updated_plan
        except Exception as e:
            logger.warning(f"Plan update JSON parsing failed, keeping original plan: {str(e)}")
            return None

    def _merge_updated_steps(self, plan: Plan, updated_plan: Plan) -> Optional[str]:
        """将 LLM 更新步骤合并回原计划，返回需提示用户的修订说明（无则不返回）"""
        new_steps = [Step.model_validate(s) for s in updated_plan.steps]

        first_pending_index = None
        for idx, s in enumerate(plan.steps):
            if not s.done:
                first_pending_index = idx
                break

        if first_pending_index is not None:
            return self._merge_pending_steps(plan, updated_plan, new_steps, first_pending_index)
        return self._append_extension_steps(plan, updated_plan, new_steps)

    def _merge_pending_steps(
            self, plan: Plan, updated_plan: Plan, new_steps: List[Step],
            first_pending_index: int,
    ) -> Optional[str]:
        """保留已完成前缀并合并未完成步骤，返回修订说明"""
        # 捕获原始未完成步骤，用于变更检测（在修改plan.steps之前）
        original_remaining = plan.steps[first_pending_index:]
        original_count = len(original_remaining)

        # 提取LLM修订说明：用于判断步骤减少是否为有意行为
        # 当LLM明确说明取消原因时，应尊重其决策，不再恢复已取消的步骤
        llm_revision_message = (updated_plan.message or "").strip()

        # 批次 38: 步骤去重 — 移除与已完成步骤描述重复的新步骤
        # 根因: 批次 37 E2E 发现 LLM 在 update_plan 时返回重复步骤
        # (如步骤6和步骤11描述完全相同),导致任务进度显示混乱(已完成步骤显示⏳)
        new_steps = self._deduplicate_steps(new_steps, plan.steps[:first_pending_index])
        # step_type 继承兜底: LLM 在纯状态推进场景常省略 step_type 字段,
        # 从原计划同ID步骤继承,保持执行阶段结构化判定的连续性
        self._inherit_step_types(new_steps, plan.steps)

        updated_steps = plan.steps[:first_pending_index]
        updated_steps.extend(new_steps)
        # 步骤保护：仅当LLM未提供修订说明时才保留原步骤作为兜底
        # LLM提供修订说明表示步骤减少是有意行为（如"任务已完成，取消后续步骤"），
        # 此时恢复已取消步骤会覆盖LLM的决策，导致已取消的任务被重复执行
        steps_protected = False
        if len(new_steps) < original_count and not llm_revision_message:
            logger.warning(
                f"Step count decreased after plan update with no revision note: {original_count} → {len(new_steps)}, "
                f"possibly an abnormal response; preserving original unfinished steps as fallback"
            )
            preserved = plan.steps[first_pending_index + len(new_steps):]
            for s in preserved:
                if not s.done:
                    updated_steps.append(s)
            steps_protected = True
        # ID唯一性收敛(生产2356ed9c实锤): 已完成前缀与新步骤可能含
        # 同id不同描述的重复(描述去重无法命中),同id保留最后出现者
        updated_steps = self._collapse_duplicate_step_ids(updated_steps)
        plan.steps = updated_steps

        if steps_protected:
            return None
        steps_changed = self._detect_step_changes(original_remaining, new_steps)
        revision_message = llm_revision_message
        # 兜底机制：LLM未返回修订说明时，自动生成变更摘要
        if steps_changed and not revision_message:
            revision_message = self._build_revision_summary(original_remaining, new_steps) or ""
        if steps_changed and revision_message:
            logger.info(f"Plan revised, explaining changes to user: {revision_message[:80]}")
            return revision_message
        return None

    def _append_extension_steps(
            self, plan: Plan, updated_plan: Plan, new_steps: List[Step],
    ) -> Optional[str]:
        """全步骤完成后的任务延展：追加未完成新步骤并返回修订说明"""
        # 全步骤完成时的任务延展(初始提交延续的静默丢弃缺陷修复):
        # 最后一步完成→plan全done→first_pending=None,旧逻辑整块跳过,
        # LLM规划的后续新步骤被静默吞掉→提前总结交付缺陷结果。
        # 未完成新步骤是合法"任务延展"信号: 追加并继续执行;
        # 空/全完成步骤视为任务收尾确认,保持原计划进入总结。
        pending_new = [s for s in new_steps if not s.done]
        if not pending_new:
            logger.debug("All plan steps completed and LLM added no new steps, proceeding to summary")
            return None
        existing_ids = {s.id for s in plan.steps}
        appended = [s for s in pending_new if s.id not in existing_ids]
        if not appended:
            return None
        self._inherit_step_types(appended, plan.steps)
        plan.steps.extend(appended)
        logger.info(
            f"LLM appended extension steps after all plan steps completed: {len(appended)} "
            f"(e.g. {appended[0].description[:40]}...)"
        )
        revision_message = (updated_plan.message or "").strip()
        return revision_message or None
