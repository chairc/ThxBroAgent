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

"""ReAct 执行 Agent 的执行 query 构建。

负责组装步骤执行提示词：前序步骤摘要、专业能力 MCP 引导、数量合并引导、
失败重试说明、多模态图片提示与语言块；仅依赖纯函数与提示词包。
"""
import logging
from typing import List, Optional

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import (
    language_display_name,
    pick_localized,
    with_language_block,
)
from app.domain.agents.prompts.registry.packs import get_prompt_pack
from app.domain.agents.delivery.batch_verifier import get_consolidation_guidance
from app.domain.agents.orchestration.react_agent_constants import (
    _BUILT_IN_TOOL_MARKERS,
    _DEFAULT_SPECIAL_CAPABILITY_KEYWORDS,
    _FORCE_ROUND_NARRATION_EN,
    _FORCE_ROUND_NARRATION_ZH,
    _MCP_TOOL_NAME_PREFIX,
)
from app.domain.sessions.models.message import Message
from app.domain.sessions.models.plan import Plan, Step

logger = logging.getLogger(__name__)


class ReActQueryMixin:
    """ReAct 执行 query 构建职责"""

    @staticmethod
    def _build_execution_query(
            plan: Plan, step: Step, message: Message,
            failure_error: Optional[str] = None,
            special_capability_keywords: Optional[List[str]] = None,
    ) -> str:
        """构建执行query,可选注入失败原因用于重试引导

        注入前序步骤完成结果,防止LLM重复执行已完成的操作(如重复下载)。
        对专业领域能力步骤(天气/地图/位置/多模态等),主动注入MCP工具搜索引导,
        防止LLM首调即退化到search_web而跳过MCP工具(根因)。

        Args:
            plan: 当前计划
            step: 当前步骤
            message: 用户消息
            failure_error: 上次执行的失败原因(重试时注入,引导LLM尝试替代方案)
            special_capability_keywords: 专业能力关键词(外置),
                None时使用模块默认值;生产环境由调用方传入self._agent_config.special_capability_keywords
        """
        step_description = step.description
        language = plan.language if is_reply_language_enabled() else None

        # 注入前序步骤完成情况,让LLM知晓已完成的操作和产出的文件
        prior_context = ReActQueryMixin._build_prior_steps_context(plan, step)
        if prior_context:
            label = pick_localized("当前步骤：", "Current step: ", language)
            step_description = f"{prior_context}\n\n{label}{step_description}"

        # 专业能力步骤: 主动注入MCP工具直接调用引导(预防性,首调即生效)
        # 根因: 专业能力查询步骤首调即用search_web,因search_web也是工具
        # 未触发no_tool_retry,导致MCP工具从未被调用。此处主动提示确保首调优先MCP。
        # MCP直接加载: 工具已全量加载到工具列表,按步骤关键词装配对应MCP工具schema
        # 外置: 关键词从AgentConfig注入,运维可通过config.yaml调整
        mcp_hint = ReActQueryMixin._build_mcp_capability_hint(
            step.description, special_capability_keywords, language
        )
        if mcp_hint:
            step_description = f"{step_description}\n\n{mcp_hint}"

        # Batch39 / 方向4: 事前合并引导(量化目标感知)
        # 仅当步骤含量化目标 N(>=5)时注入,引导 LLM 合并批量同类操作为单次 shell_execute
        consolidation_hint = get_consolidation_guidance(step.description, language)
        if consolidation_hint:
            step_description = f"{step_description}{consolidation_hint}"

        if failure_error:
            # 重试场景: 在步骤描述中注入失败原因,引导LLM换策略
            truncated_error = failure_error[:200]
            retry_note = pick_localized(
                f"\n\n⚠️ 上次执行失败(第{step.retry_count}次),失败原因: {truncated_error}\n"
                f"请尝试替代方案。",
                f"\n\n⚠️ The previous run failed (attempt {step.retry_count}); reason: "
                f"{truncated_error}\nTry an alternative approach.",
                language,
            )
            step_description = f"{step_description}{retry_note}"
        # 多模态直发提示: 图片已以image_url块附在本轮消息中,引导LLM直接看图分析,
        # 避免仍绕道外部视觉MCP工具(该工具路径是非多模态LLM的降级方案);
        # 并声明图片生命周期契约(首轮注入→轮内驱逐→下步重注入),防止LLM在轮内
        # 图片被驱逐后不信任首轮视觉结论,绕道浏览器重看已附带图片
        # (生产73a51f42实锤: 自建HTML+HTTP服务重看,浪费10+次工具调用)
        attachments_text = "\n".join(message.attachments)
        image_list = list(getattr(message, "images", None) or [])
        if image_list:
            attached_names = ", ".join(img.name for img in image_list if img.name)
            image_hint = pick_localized(
                f"\n[图片已附带] 以下图片已直接附在本步骤首轮消息中({attached_names}): "
                f"可直接进行视觉理解/OCR/物体识别/位置推断/场景描述,无需调用外部视觉MCP工具; "
                f"仅读取图片元数据(EXIF/GPS/尺寸)时使用shell_execute+Pillow\n"
                f"图片生命周期(重要): 图片仅在本步骤首轮消息中可见,调用工具后的后续轮次不再可见;"
                f"首轮看图结论(物体/场景/文字/光照)是可靠直接证据,后续轮次凭记忆继续执行;"
                f"需复核画面细节时等下一步骤(图片会自动重新附带);"
                f"严禁用browser_navigate/browser_view/构建本地页面等方式重新查看已附带图片"
                f"(含其OSS URL,浏览器直开纯图片URL为空白页)",
                f"\n[Images attached] The following images are attached directly to the first "
                f"message of this step ({attached_names}): you can perform visual understanding / "
                f"OCR / object recognition / location inference / scene description directly; no "
                f"external vision MCP tool is needed. Use shell_execute + Pillow only to read image "
                f"metadata (EXIF/GPS/size).\nImage lifecycle (important): images are visible only in "
                f"the first message of this step and disappear in later rounds after tool calls; "
                f"conclusions from the first look (objects/scene/text/lighting) are reliable direct "
                f"evidence and can be carried forward from memory; if you need to re-check visual "
                f"details, wait for the next step (images are attached again automatically); never "
                f"re-open attached images via browser_navigate/browser_view or by building local "
                f"pages (including their OSS URL, which renders a blank page in a browser).",
                language,
            )
            attachments_text += image_hint
        query = get_prompt_pack(language).execution.format(
            message=message.message,
            attachments=attachments_text,
            language=language_display_name(plan.language),
            step=step_description,
        )
        return with_language_block(query, language)

    @staticmethod
    def _build_prior_steps_context(plan: Plan, current_step: Step) -> str:
        """构建前序步骤完成情况摘要(DRY重构,委托共享构建器)"""
        from app.domain.agents.context.step_context_builder import build_prior_steps_context
        return build_prior_steps_context(
            plan, current_step, context_type="execution",
            language=plan.language if is_reply_language_enabled() else None,
        )

    @staticmethod
    def _is_special_capability_step(
            step_description: str,
            keywords: Optional[List[str]] = None,
    ) -> bool:
        """判断步骤是否涉及专业领域能力(需优先使用MCP工具)

        涵盖两类通用能力类别(非特定供应商或业务场景,保持通用型智能体定位):
        1. 多模态能力: 图片/OCR/语音/视频/视觉等
        2. 专业领域服务: 天气/地图/位置/翻译/汇率等(通常由MCP工具提供)

        用于触发针对性的MCP工具直接调用引导,防止LLM在json_object模式下
        直接假设专业能力工具不可用而退化到search_web。

        内置工具/能力排除(与TOOL_SELECTION_GUIDE_ZH/BUILT_IN_CAPABILITY_ZH对齐):
        步骤已指定内置工具(deep_research/search_web)、内置编程能力库
        (pandas/openpyxl/python-docx等)或已知MCP工具名(含mcp_前缀)时,
        返回False,不注入MCP调用引导。避免"使用deep_research研究...多模态方向"
        这类步骤因"多模态"命中关键词而误注入MCP引导,与已指定的
        内置工具冲突导致LLM困惑空转。

        英文关键词大小写不敏感。召回优先于精确:误判的代价仅为"多提示一次MCP",
        漏判的代价是"LLM用search_web替代MCP专业工具"。

        关键词来源(外置):
        - keywords参数显式传入时使用该列表(生产环境由AgentConfig注入)
        - keywords为None时使用模块级_DEFAULT_SPECIAL_CAPABILITY_KEYWORDS默认值(兼容旧调用)

        Args:
            step_description: 步骤描述文本
            keywords: 专业能力关键词列表,None时使用默认值

        Returns:
            True表示步骤涉及专业领域能力,应优先使用MCP工具
        """
        special_keywords = keywords if keywords is not None else _DEFAULT_SPECIAL_CAPABILITY_KEYWORDS
        desc_lower = step_description.lower()
        # 步骤已指定内置工具/能力库/已知MCP工具名时,无需MCP调用引导
        # (避免与内置工具优先原则冲突,见_BUILT_IN_TOOL_MARKERS设计动机)
        if any(marker in desc_lower for marker in _BUILT_IN_TOOL_MARKERS):
            return False
        if _MCP_TOOL_NAME_PREFIX in desc_lower:
            return False
        return any(kw in desc_lower for kw in special_keywords)

    @staticmethod
    def _build_mcp_capability_hint(
            step_description: str,
            keywords: Optional[List[str]] = None,
            language: Optional[str] = None,
    ) -> Optional[str]:
        """构建专业能力MCP工具直接调用引导(步骤开始时主动注入,预防性)

        当步骤涉及专业领域能力时,主动注入MCP工具直接调用引导,
        防止LLM直接退化到search_web而跳过MCP工具。

        MCP直接加载模式: MCP工具已全量加载到工具列表(以mcp_前缀标识),
        按步骤关键词自动装配对应MCP工具schema,LLM可直接从工具列表中
        选择匹配的MCP工具调用,无需搜索/描述中间步骤。

        与_build_no_tool_retry_guidance的区别:
        - 本方法在步骤开始时主动注入(预防性,首调即生效)
        - _build_no_tool_retry_guidance在未调用工具重试时注入(纠正性,兜底)

        根因: 天气查询步骤ReAct首调即用search_web,
        未触发no_tool_retry(因为search_web也是工具),导致MCP工具从未被调用。
        本方法在步骤开始时主动提示,确保首调即优先使用MCP工具。

        Args:
            step_description: 当前步骤的描述文本
            keywords: 专业能力关键词列表,None时使用默认值(外置)

        Returns:
            MCP工具直接调用引导文本,非专业能力步骤返回None
        """
        if not ReActQueryMixin._is_special_capability_step(step_description, keywords):
            return None
        return pick_localized(
            "【系统提示】本步骤涉及专业领域能力,"
            "**必须优先在工具列表中查找以`mcp_`前缀开头的工具直接调用**"
            "(如mcp_amap_weather查天气、视觉理解MCP工具做图片识别),"
            "工具schema已全量加载,直接传入参数调用即可。"
            "只有工具列表中无匹配的MCP工具时,才可改用search_web兜底。",
            "[System hint] This step involves a specialized capability. "
            "**You MUST first look for tools with the `mcp_` prefix in the tool list and call "
            "them directly** (e.g. mcp_amap_weather for weather, a vision MCP tool for image "
            "recognition). Tool schemas are fully loaded; just pass the arguments. Only when no "
            "matching MCP tool exists may you fall back to search_web.",
            language,
        )

    @staticmethod
    def _build_no_tool_retry_guidance(
            step_description: str,
            keywords: Optional[List[str]] = None,
            language: Optional[str] = None,
    ) -> str:
        """构建无工具调用重试引导提示

        分析步骤描述,生成针对性的工具调用引导。
        对涉及专业领域能力的步骤,额外提示优先使用MCP工具直接调用,
        防止LLM直接假设工具不可用而跳过工具调用。

        Args:
            step_description: 当前步骤的描述文本
            keywords: 专业能力关键词列表,None时使用默认值(外置)

        Returns:
            引导提示文本,追加到执行query末尾
        """
        guidance = pick_localized(
            "\n\n【系统提示】上一次执行未调用任何工具就直接返回了结果。"
            "步骤执行必须先通过工具调用获取信息或执行操作。"
            "禁止将设计思路/实现计划等叙述性文本当作步骤结果输出"
            "(如'Let me write...'/布局方案描述),此类输出会被反幻觉校验拒绝并导致步骤失败;"
            "若你正准备描述计划,请立即改为直接调用工具执行第一步。"
            "请使用合适的工具(如shell_execute/read_file/write_file/"
            "mcp_前缀MCP工具/search_web等)完成任务后,再输出最终结果。",
            "\n\n[System hint] The previous run returned a result without calling any tool. "
            "Step execution must obtain information or perform actions through tool calls first. "
            "Never output narrative text such as design ideas or implementation plans as the step "
            "result (e.g. 'Let me write...' or layout descriptions); such output is rejected by the "
            "anti-hallucination check and fails the step. If you are about to describe a plan, "
            "immediately switch to calling a tool for the first step instead. Use the appropriate "
            "tools (shell_execute / read_file / write_file / mcp_ tools / search_web, etc.) to "
            "finish the task, then output the final result.",
            language,
        )
        # 专业能力关键词检测,提示优先使用MCP工具直接调用
        if ReActQueryMixin._is_special_capability_step(step_description, keywords):
            guidance += pick_localized(
                "\n特别注意:本步骤涉及专业领域能力,"
                "**必须优先在工具列表中查找以`mcp_`前缀开头的工具直接调用**"
                "(如mcp_amap_weather/视觉理解MCP工具等),"
                "而非直接假设工具不可用或退化到search_web。",
                "\nSpecial note: this step involves a specialized capability. **You MUST first "
                "look for tools with the `mcp_` prefix in the tool list and call them directly** "
                "(e.g. mcp_amap_weather / a vision MCP tool); do not assume they are unavailable "
                "or fall back to search_web.",
                language,
            )
        # 强制轮关闭思考(启用required)后无思考流,首个调用先行简报恢复可见叙述
        guidance += "\n\n" + pick_localized(
            _FORCE_ROUND_NARRATION_ZH, _FORCE_ROUND_NARRATION_EN, language,
        )
        return guidance

    @staticmethod
    def _build_remote_convergence_guidance(language: Optional[str] = None) -> str:
        """构建远程调用类步骤条件性收敛引导提示

        专用于远程调用类步骤(mcp_/skill_/a2a_,见step_references_remote_tools_only)
        未调用工具时的重试引导。与_build_no_tool_retry_guidance的区别:
        - 本方法采用条件式语义: 数据已齐→允许直接呈现;数据不足→仍需调用远程工具
        - 不强制tool_choice=required,避免迫使LLM重复轮询同一远程工具
          (生产92f6e9d6回归实证: 下载任务已完成后仍重复执行下载MCP)

        Args:
            language: 工作语言(引导文案按此渲染;None=中文)

        Returns:
            条件性收敛引导文本,追加到执行query末尾
        """
        return pick_localized(
            "\n\n【系统提示】上一次执行未调用工具。本步骤为远程调用类步骤(MCP/Skill/A2A)。"
            "若前序步骤的执行结果已包含完成本步骤所需的全部数据"
            "(如任务状态、结果清单、下载地址等),可直接基于已有数据整理输出结果,"
            "无需重复调用远程工具;"
            "仅当前序数据不足以完成本步骤时,才必须调用步骤指定的远程工具实际执行。",
            "\n\n[System hint] The previous run did not call any tool. This step is a remote-call "
            "step (MCP/Skill/A2A). If previous step results already contain all data needed for "
            "this step (task status, result list, download URL, etc.), organize and output the "
            "result directly from that data without calling the remote tool again; only when the "
            "existing data is insufficient must you call the remote tool specified by the step.",
            language,
        )
