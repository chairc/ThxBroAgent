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

"""Planner→ReAct 流程：技能提示与技能指南注入。

负责本轮显式选择技能、附件自动匹配技能的提示词装配与脚本路径提示；
仅读写原流程实例状态，不修改技能安装或权限。
"""
import logging
import os

from app.domain.agents.language import pick_localized
from app.domain.ports.sandbox.contract import SANDBOX_WORKDIR
from app.domain.sessions.models.message import Message
from app.domain.skills.models.skill import Skill
from app.domain.skills.services.skill_service import SkillService

logger = logging.getLogger(__name__)


class PlannerFlowSkillMixin:
    """Planner→ReAct 流程的技能注入职责"""

    async def _inject_selected_skills(self) -> list[str]:
        """注入本轮 / 选择的技能指南(仅本轮上下文)

        - 服务端已在任务创建时校验权限/状态, 此处只负责提示词装配
        - 不代表安装, 也不自动执行技能脚本

        Returns:
            实际注入指南的技能名列表(供 SkillEvent 回执前端打标)
        """
        if not self._selected_skills:
            return []
        names = [s.get("name", "") for s in self._selected_skills if s.get("name")]
        marker = f"[本轮指定技能: {', '.join(names)}]"
        if self._selected_skills_injected and marker in getattr(self.react, "_system_prompt", ""):
            return names

        guide_blocks = []
        injected_names: list[str] = []
        for skill in self._selected_skills:
            name = skill.get("name", "")
            guide = skill.get("guide", "") or ""
            if not name or not guide:
                continue
            truncated = SkillService.truncate_guide_for_injection(guide)
            guide_blocks.append(pick_localized(
                f"\n\n[技能指南: {name}]\n"
                f"用户本轮通过 / 选择了技能\"{name}\"。请优先按以下指南执行，"
                f"无需再次调用get_skill_guide；不要自行安装替代工具。\n\n{truncated}",
                f"\n\n[技能指南: {name}]\n"
                f"The user selected the skill \"{name}\" via / this turn. Follow the guide below "
                f"first; no need to call get_skill_guide again, and do not install substitute "
                f"tools on your own.\n\n{truncated}",
                self._language(),
            ))
            injected_names.append(name)
        if not guide_blocks:
            return []

        planner_hint = pick_localized(
            f"\n\n{marker}\n用户本轮显式选择了技能: {', '.join(names)}。"
            f"请在规划步骤中优先按对应技能指南安排执行。",
            f"\n\n{marker}\nThe user explicitly selected skills this turn: {', '.join(names)}. "
            f"Plan steps to follow the corresponding skill guides first.",
            self._language(),
        )
        react_hint = pick_localized(
            f"\n\n{marker}\n用户本轮显式选择了技能: {', '.join(names)}。",
            f"\n\n{marker}\nThe user explicitly selected skills this turn: {', '.join(names)}. ",
            self._language(),
        ) + "".join(guide_blocks)
        if marker not in self.planner._system_prompt:
            self.planner._system_prompt += planner_hint
        if marker not in self.react._system_prompt:
            self.react._system_prompt += react_hint
        await self._append_to_system_prompt(self.planner, marker, planner_hint)
        await self._append_to_system_prompt(self.react, marker, react_hint)
        self._selected_skills_injected = True
        return injected_names

    async def _detect_and_inject_attachment_skills(self, message: Message) -> list[str]:
        """根据用户附件自动检测相关技能，主动注入技能提示和操作指南

        双通道注入策略:
        1. _system_prompt通道: 首次会话时Agent从_system_prompt初始化memory，必须注入
        2. memory通道: 续接会话时memory已存在，需通过_append_to_system_prompt回填
        两个通道均做marker幂等检查，防止重复注入

        注入内容:
        - PlannerAgent: 技能名称+描述+附件路径（用于规划步骤时引用技能）
        - ReActAgent: 技能指南全文+附件路径+脚本路径+强制约束（用于执行时参考操作步骤）

        Returns:
            附件匹配到的技能名列表(供 SkillEvent 回执前端打标)
        """
        if not message.attachments:
            return []
        try:
            valid_paths = [fp for fp in message.attachments if fp and "." in fp]
            if not valid_paths:
                logger.warning(f"Attachment skill detection: all attachment paths invalid or missing extension: {message.attachments}")
                return []

            matched_skills = await self._skill_service.detect_skills_from_attachments(valid_paths)
            if not matched_skills:
                logger.info(f"Attachment skill detection: no matching skills, attachments: {valid_paths}")
                return []

            attachment_list = "\n".join(f"  - {fp}" for fp in message.attachments)
            for skill in matched_skills:
                skill_marker = f"[附件技能提示: {skill.name}]"
                guide_marker = f"[技能指南: {skill.name}]"

                # 向Planner注入技能提示（名称+描述，用于规划步骤引用）
                planner_hint = pick_localized(
                    f"\n\n{skill_marker}\n"
                    f"用户附件涉及技能\"{skill.name}\"({skill.description})。"
                    f"请在步骤描述中引用此技能，例如\"使用{skill.name}技能读取文件\"。\n"
                    f"用户附件文件:\n{attachment_list}",
                    f"\n\n{skill_marker}\n"
                    f"The user's attachments relate to the skill \"{skill.name}\" "
                    f"({skill.description}). Reference this skill in the step description, e.g. "
                    f"\"use the {skill.name} skill to read the file\".\n"
                    f"User attachments:\n{attachment_list}",
                    self._language(),
                )
                if skill_marker not in self.planner._system_prompt:
                    self.planner._system_prompt += planner_hint
                await self._append_to_system_prompt(self.planner, skill_marker, planner_hint)

                # 构建技能脚本路径提示
                scripts_hint = await self._build_scripts_path_hint(skill)

                # 向ReAct注入技能指南（全文+脚本路径+强制约束，用于执行时参考）
                guide = await self._skill_service.get_skill_guide(skill.name)
                if guide:
                    truncated_guide = SkillService.truncate_guide_for_injection(guide)
                    guide_block = pick_localized(
                        f"\n\n{guide_marker}\n"
                        f"⚠️ 此指南已注入上下文，必须按指南操作，无需再调用get_skill_guide。\n\n"
                        f"{truncated_guide}",
                        f"\n\n{guide_marker}\n"
                        f"⚠️ This guide is already injected into the context; follow it strictly "
                        f"and do not call get_skill_guide again.\n\n{truncated_guide}",
                        self._language(),
                    )
                    if guide_marker not in self.react._system_prompt:
                        self.react._system_prompt += guide_block
                    await self._append_to_system_prompt(self.react, guide_marker, guide_block)
                    react_hint = pick_localized(
                        f"\n\n{skill_marker}\n"
                        f"⚠️ 用户附件涉及技能\"{skill.name}\"，相关指南已注入上下文{guide_marker}。\n"
                        f"**必须优先按指南中的方法操作，禁止自行安装替代工具(如pip install/apt-get install)。**\n"
                        f"{scripts_hint}\n"
                        f"用户附件文件:\n{attachment_list}",
                        f"\n\n{skill_marker}\n"
                        f"⚠️ The user's attachments relate to the skill \"{skill.name}\"; its guide "
                        f"is injected into the context{guide_marker}.\n"
                        f"**You MUST follow the guide's method first; do not install substitute "
                        f"tools (e.g. pip install / apt-get install).**\n"
                        f"{scripts_hint}\n"
                        f"User attachments:\n{attachment_list}",
                        self._language(),
                    )
                else:
                    react_hint = pick_localized(
                        f"\n\n{skill_marker}\n"
                        f"用户附件涉及技能\"{skill.name}\"({skill.description})，请调用get_skill_guide获取操作指南后执行。\n"
                        f"{scripts_hint}\n"
                        f"用户附件文件:\n{attachment_list}",
                        f"\n\n{skill_marker}\n"
                        f"The user's attachments relate to the skill \"{skill.name}\" "
                        f"({skill.description}); call get_skill_guide for the operation guide, "
                        f"then execute.\n"
                        f"{scripts_hint}\n"
                        f"User attachments:\n{attachment_list}",
                        self._language(),
                    )
                if skill_marker not in self.react._system_prompt:
                    self.react._system_prompt += react_hint
                await self._append_to_system_prompt(self.react, skill_marker, react_hint)

            logger.info(f"Attachment skill detection: matched {len(matched_skills)} skills: {[s.name for s in matched_skills]}")
            return [s.name for s in matched_skills if s.name]
        except Exception as e:
            logger.warning(f"Attachment skill detection and injection failed (non-blocking): {e}")
            return []

    async def _build_scripts_path_hint(self, skill: Skill) -> str:
        """构建技能脚本在沙箱中的路径提示，引导Agent使用技能脚本而非自行安装工具"""
        scripts_dir = os.path.join(skill.path, "scripts")
        if not os.path.isdir(scripts_dir):
            return ""
        script_paths = []
        for root, _dirs, files in os.walk(scripts_dir):
            for filename in files:
                local_path = os.path.join(root, filename)
                rel_path = os.path.relpath(local_path, skill.path).replace("\\", "/")
                sandbox_path = f"{SANDBOX_WORKDIR}/{rel_path}"
                script_paths.append(sandbox_path)
        if not script_paths:
            return ""
        path_list = "\n".join(f"  - {p}" for p in script_paths)
        return pick_localized(
            f"技能脚本(已在沙箱中可用，直接执行即可):\n{path_list}\n"
            f"示例: `python3 {script_paths[0]}`",
            f"Skill scripts (already available in the sandbox; run them directly):\n{path_list}\n"
            f"Example: `python3 {script_paths[0]}`",
            self._language(),
        )