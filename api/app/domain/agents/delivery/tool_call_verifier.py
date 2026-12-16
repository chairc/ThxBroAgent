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

"""工具调用强制校验模块(三层判定引擎)

防止 LLM 在 json_object 模式下未实际执行工具却声称完成任务(工具调用幻觉)。

判定优先级(自上而下,高层短路低层):
- L0 防幻觉底线: 本地执行类工具名引用/显式文件扩展名 → 无条件强制工具,不受任何免疫影响
- L1 结构化主判据: Planner 输出的 step_type(action/presentation),根治文本误判
- L2 关键词启发式(兜底,兼容存量计划): 名词复合词免疫 + 列举片段剥离后按主干判定

设计原则:
- 动作类步骤(生成/创建/导出/查询/分析等)必须调用工具
- 认知类步骤(纯思考/回顾)可不调用工具
- 总结呈现类步骤(整理已有数据并回复用户)可不调用工具
- 召回优先: 动作类关键词尽量宽泛,漏判代价(幻觉被接受,文件未生成却标记完成)
  远大于误判代价(认知类步骤多一次重试)

背景:
- 会话 f7ef16db: LLM 在 json_object 模式下未产出 tool_calls,直接在 content 返回
  {"success": true, "attachments": [...]} 幻觉 JSON,导致 step 被错误标记 COMPLETED。
- 会话 7dba5571: "整理天气查询结果并呈现"被"整理"关键词误判为动作类,新增总结呈现豁免。
- 会话 682ff60b: "介绍创建方/核心定位""列举能力(如数据处理与分析)""说明服务类型
  (如报告生成)"等呈现类步骤,因描述中被引用的能力名词命中动作关键词而误判,
  步骤被反复打回重做,单会话浪费约70s。本次引入 L1 结构化字段 + L2 名词免疫根治。
"""
import re
from typing import Optional

from app.domain.agents.language import pick_localized

from app.domain.sessions.models.plan import StepType

# 动作类关键词: 命中则步骤必须调用工具
# 覆盖执行阶段常见操作动词,中英文兼顾
# 组织顺序: 按操作语义分组,便于维护扩展
_ACTION_KEYWORDS: tuple = (
    # 生成/创建/制作类
    "生成", "创建", "制作", "编写", "撰写", "导出", "输出", "保存", "写入",
    "构建", "建立", "搭建", "实现", "开发", "部署", "设计",
    # 读取/获取类
    "读取", "查看", "获取", "下载", "上传", "导入", "加载", "采集",
    # 查询/搜索类
    "查询", "搜索", "检索", "查找", "调研", "研究", "爬取",
    # 分析/计算类
    "分析", "计算", "统计", "汇总", "对比", "比较", "评估", "测算", "核算",
    # 转换/处理类
    "转换", "格式化", "处理", "清洗", "合并", "拆分", "分割", "整理",
    # 识别/提取类
    "识别", "提取", "翻译", "解析", "校验", "验证",
    # 浏览器/页面交互类(会话5f5ae2ab暴露: 打开/点击/输入等动词缺失导致幻觉防护失效)
    "打开", "点击", "进入", "跳转", "导航", "访问", "浏览", "滚动", "下滑", "上滑",
    "输入", "填写", "选择", "勾选", "切换", "调整", "修改", "设置", "定位", "截图",
    # 英文动作类(大小写不敏感,通过 desc_lower 匹配)
    "generate", "create", "export", "download", "read", "write", "query",
    "search", "analyze", "convert", "extract", "translate", "process",
    "calculate", "build", "make", "save", "load", "fetch", "parse",
    # 英文浏览器/交互类(与上方中文组对齐)
    "navigate", "browse", "open", "visit", "click", "login", "scroll",
    "type", "input", "select", "check", "toggle", "adjust", "modify",
    "set", "locate", "screenshot",
)

# 工具名前缀/全名: 步骤描述显式引用工具名 → 必须调用工具
# 信号最强: Planner 生成的步骤常以"使用browser_navigate打开..."形式描述,
# 直接点明要调用的工具,幻觉防护应无条件触发。
# 仅限本地执行类工具: 无工具调用=纯幻觉,漏判代价极高(文件未生成/页面未打开)。
_LOCAL_TOOL_NAME_MARKERS: tuple = (
    "browser_navigate", "browser_view", "browser_click", "browser_type",
    "browser_scroll", "browser_restart", "browser_wait", "browser_console",
    "browser_action", "browser_",  # 兜底前缀: 覆盖未来新增的browser_*工具
    "shell_execute", "write_file", "read_file", "search_web", "content_fetch",
)

# 远程调用类前缀(mcp_/skill_/a2a_): 不作为L0一票否决信号。
# 生产ed8a3c6f回归实证: 查询类MCP步骤(描述含mcp_工具名+总结关键词)在前序步骤
# 已获取数据时,LLM直接呈现结果属正常收敛;旧版无此信号可正常豁免,加入后
# no_tool_retry打回并强制tool_choice=required,迫使LLM重复轮询同一MCP工具。
# 防幻觉由文件扩展名底线(L0)+结构化step_type(L1)+动作关键词(L2)三道防线兜底。
_REMOTE_CALL_PREFIXES: tuple = ("mcp_", "skill_", "a2a_")

_TOOL_NAME_MARKERS: tuple = _LOCAL_TOOL_NAME_MARKERS + _REMOTE_CALL_PREFIXES

# 总结呈现类关键词: 步骤仅需整理前序步骤已获取的数据并回复用户
# 这类步骤不需要新的工具调用,直接基于已有数据生成结果即可
# 误判根因(会话7dba5571): "整理"同时在动作类关键词中,导致总结步骤被强制要求调用工具
_SUMMARY_INDICATOR_KEYWORDS: tuple = (
    "整理", "总结", "呈现", "回复用户", "汇报", "概述", "归纳", "提炼",
    "向用户", "给用户", "展示结果", "说明结果",
)

# 文件生成/实际操作关键词: 即使步骤含总结关键词,若同时含这些关键词仍需调用工具
# 区分"整理结果并回复"(无需工具)与"整理结果并生成docx"(需要工具)的关键
_FILE_GENERATION_MARKERS: tuple = (
    "生成", "创建", "制作", "导出", "保存", "写入", "输出", "构建",
    ".docx", ".xlsx", ".pptx", ".pdf", ".png", ".csv", ".html",
    "python-pptx", "python-docx", "openpyxl", "reportlab",
)

# 显式文件扩展名(L0防幻觉底线): 出现即无条件强制工具,
# 不受名词免疫/列举剥离影响(会话682ff60b教训: 免疫只用于豁免方向,不得反向削弱底线)
_FILE_EXTENSION_PATTERN = re.compile(
    r"\.(docx|xlsx|pptx|pdf|png|csv|html|md|txt|json)\b", re.IGNORECASE
)

# 名词性复合词白名单(L2免疫): 这些短语中的动作词是被引用的名词而非本步骤动作
# 根因(会话682ff60b): "介绍创建方"的"创建方"、"核心定位"的"定位"
# 均为名词性引用,却命中动作关键词导致呈现类步骤被误强制调用工具。
# 遮蔽策略: 判定前从文本中移除白名单短语,剩余主干再做关键词匹配
_NOMINAL_PHRASES: tuple = (
    # "创建"的名词性复合(组织/主体指称)
    "创建方", "创建者", "创建人", "创建时间",
    # "定位"的名词性复合(抽象概念指称)
    "核心定位", "产品定位", "品牌定位", "市场定位", "战略定位", "业务定位",
)
# 按长度降序遮蔽,避免短语间子串遮蔽不全(如"核心定位"先于"定位"类处理)
_NOMINAL_PHRASES_SORTED: tuple = tuple(sorted(_NOMINAL_PHRASES, key=len, reverse=True))

# 列举引导词(L2免疫): 引导词之后的并列名词是被引用的对象而非本步骤动作
# 根因(会话682ff60b): "列举主要能力,包括信息收集、数据处理与分析等"中
# "处理/分析"是能力名词; "说明服务类型,如文档撰写、报告生成"中"生成"是服务名词
_ENUMERATION_LEAD_WORDS: tuple = ("例如", "比如", "譬如", "包括", "包含", "如")
# 列举终止连接词: 列举项之后的",并/然后/再…"标志主干动作恢复,列举段到此为止
_ENUMERATION_RESUME_CONJUNCTIONS: tuple = ("并", "且", "同时", "然后", "再", "还需", "之后")
# 句读边界: 列举段遇到句号/分号即终止
_SENTENCE_DELIMITERS = "。；;"


def normalize_step_type(raw: Optional[str]) -> Optional[StepType]:
    """归一化 Planner 输出的 step_type 为合法枚举

    LLM 可能输出非法值(大小写混用/同义词/垃圾值),宽松归一而非抛错,
    非法值返回 None 由上层降级关键词启发式,保证计划解析链路稳定。

    Args:
        raw: Planner 输出的原始 step_type 字符串

    Returns:
        合法的 StepType 枚举值,无法识别时返回 None
    """
    if not raw:
        return None
    value = str(raw).strip().lower()
    if value == StepType.ACTION.value:
        return StepType.ACTION
    if value == StepType.PRESENTATION.value:
        return StepType.PRESENTATION
    return None


def _mask_nominal_phrases(text: str) -> str:
    """遮蔽名词性复合词白名单短语,使剩余文本的关键词命中均来自真实动作

    Args:
        text: 待遮蔽的步骤描述文本

    Returns:
        移除白名单短语后的文本(仅用于判定,不改变原文)
    """
    for phrase in _NOMINAL_PHRASES_SORTED:
        if phrase in text:
            text = text.replace(phrase, "")
    return text


def _find_enumeration_end(text: str, start: int) -> int:
    """定位列举段终止位置

    自列举引导词之后扫描,遇以下情形终止:
    1. 句号/分号: 列举随句子结束
    2. 逗号后紧跟恢复连词(并/然后/再…): 列举结束,主干动作恢复

    Args:
        text: 完整步骤描述
        start: 列举引导词结束位置(并列项起始)

    Returns:
        列举段终止下标(不含终止符本身)
    """
    for i in range(start, len(text)):
        char = text[i]
        if char in _SENTENCE_DELIMITERS:
            return i
        if char in "，,":
            rest = text[i + 1:].lstrip()
            if rest.startswith(_ENUMERATION_RESUME_CONJUNCTIONS):
                return i
    return len(text)


# 列举段有效性分隔符: 真实列举的并列项间必含顿号/逗号;
# 无分隔符的"如"多为"如果/如何/如下"等常用词成分,不得剥离
_ENUMERATION_SEPARATORS = "、，,"


def _is_valid_enumeration(text: str, lead_end: int, segment_end: int) -> bool:
    """校验列举段有效性: 段内必须包含并列分隔符

    防御"如果数据可用则分析数据"类误剥离 — 引导词"如"后无顿号/逗号
    并列结构,属常用词成分而非列举,应保留原文参与关键词判定。

    Args:
        text: 完整步骤描述
        lead_end: 列举引导词结束位置
        segment_end: 列举段终止位置

    Returns:
        True 表示为有效列举段(可剥离), False 表示疑似常用词(保留)
    """
    return any(ch in text[lead_end:segment_end] for ch in _ENUMERATION_SEPARATORS)


def strip_enumeration_segments(text: str) -> str:
    """剥离列举片段: "如A、B、C等"中的并列项是被引用的名词而非本步骤动作

    仅当列举引导词(如/包括/例如…)前为标点或行首时才剥离,
    避免"如果/如何"等常用词误触发(会话682ff60b: "包括信息收集与事实核查、
    数据处理与分析…等"整段为能力名词清单)。

    Args:
        text: 原始步骤描述

    Returns:
        剥离列举片段后的主干文本
    """
    result = text
    for lead in _ENUMERATION_LEAD_WORDS:
        scan_from = 0
        while True:
            idx = result.find(lead, scan_from)
            if idx < 0:
                break
            # 引导词需前接标点/行首,排除"如果/如何"等谓语成分的误剥离;
            # 不满足时跳过该出现位置继续向后扫描(文本中可能存在多处引导词)
            prev_char = result[idx - 1] if idx > 0 else ""
            if prev_char and prev_char not in "，,、：:（(。；;":
                scan_from = idx + 1
                continue
            end = _find_enumeration_end(result, idx + len(lead))
            if not _is_valid_enumeration(result, idx + len(lead), end):
                # 疑似"如果/如何"等常用词成分,跳过该出现位置
                scan_from = idx + 1
                continue
            result = result[:idx] + result[end:]
            scan_from = idx
    return result


def _build_semantic_skeleton(step_description: str) -> str:
    """构建步骤语义主干: 剥离列举片段 + 遮蔽名词复合词

    主干用于 L2 关键词启发式判定,确保关键词命中来自步骤的真实动作谓语,
    而非被引用的能力/服务名词。

    Args:
        step_description: 原始步骤描述

    Returns:
        语义主干文本
    """
    return _mask_nominal_phrases(strip_enumeration_segments(step_description))


def is_pure_summary_step(step_description: str, step_type: Optional[str] = None) -> bool:
    """判断步骤是否为纯总结呈现类步骤(无需调用工具)

    判定顺序:
    1. L0 防幻觉底线: 显式文件扩展名/本地执行类工具名引用 → 不豁免(客观证据优先于LLM标注)
    2. L1 结构化字段: step_type=presentation → 豁免;action → 不豁免
    3. L2 启发式(语义主干): 包含总结呈现类关键词,且不含文件生成关键词与工具名引用

    Args:
        step_description: 步骤描述文本
        step_type: Planner 输出的结构化步骤类型(可选,缺失走启发式)

    Returns:
        True 表示纯总结呈现类步骤(可豁免工具调用), False 表示需要工具调用
    """
    normalized = normalize_step_type(step_type)
    if normalized is StepType.ACTION:
        return False
    if not step_description:
        return normalized is StepType.PRESENTATION
    # L0 防幻觉底线: 客观证据(扩展名/本地工具名)优先于LLM的结构化标注
    if _FILE_EXTENSION_PATTERN.search(step_description):
        return False
    if any(marker in step_description.lower() for marker in _LOCAL_TOOL_NAME_MARKERS):
        return False
    if normalized is StepType.PRESENTATION:
        return True
    skeleton = _build_semantic_skeleton(step_description).lower()
    if not skeleton:
        return False
    # 条件1: 主干必须包含至少一个总结呈现类关键词
    if not any(kw in skeleton for kw in _SUMMARY_INDICATOR_KEYWORDS):
        return False
    # 条件2: 主干不能包含文件生成关键词(生成文件必须实际调用工具)
    if any(kw in skeleton for kw in _FILE_GENERATION_MARKERS):
        return False
    # 条件3: 主干不能显式引用本地执行类工具名(引用工具名说明需要调用该工具)
    if any(marker in skeleton for marker in _LOCAL_TOOL_NAME_MARKERS):
        return False
    return True


def step_references_remote_tools_only(step_description: str) -> bool:
    """判断步骤是否仅引用远程调用类工具(无本地执行信号)

    远程调用类步骤(mcp_/skill_/a2a_)在前序步骤已获取所需数据时,LLM直接呈现
    结果属正常收敛;强制tool_choice=required会迫使LLM重复轮询同一远程工具
    (生产ed8a3c6f/92f6e9d6双重回归实证: 前序已完成导出+轮询+下载后,冗余的
    "轮询查询任务状态"步骤被强制重调downloadTask)。

    判定依据(基于原文,与L0底线同源):
    - 引用远程前缀(mcp_/skill_/a2a_) → 满足远程特征
    - 无本地执行信号(本地工具名/文件扩展名) → 排除"远程+本地混合"步骤
      (混合步骤意味着必须实际生成本地产物,保持强制语义)

    Args:
        step_description: 步骤描述文本

    Returns:
        True表示仅引用远程调用类工具(收敛豁免), False保持强制语义
    """
    if not step_description:
        return False
    lowered = step_description.lower()
    has_remote = any(prefix in lowered for prefix in _REMOTE_CALL_PREFIXES)
    if not has_remote:
        return False
    has_local_signal = (
        any(marker in lowered for marker in _LOCAL_TOOL_NAME_MARKERS)
        or bool(_FILE_EXTENSION_PATTERN.search(step_description))
    )
    return not has_local_signal


def step_requires_tool_call(step_description: str, step_type: Optional[str] = None) -> bool:
    """判断步骤是否必须调用工具(三层判定引擎)

    L0 防幻觉底线(最高优先级,不受免疫影响):
        显式文件扩展名 / 本地执行类工具名引用 → 无条件强制工具调用,
        即使LLM将步骤标注为presentation(防御结构化字段误标)
    L1 结构化主判据: step_type 字段(action→强制 / presentation→豁免)
    L2 关键词启发式(语义主干判定):
        - 纯总结呈现类步骤 → 豁免
        - 主干命中动作类关键词 → 强制

    召回优先设计: 动作类关键词与工具名尽量宽泛,确保执行阶段实际操作类步骤
    都被识别。漏判会导致 LLM 幻觉被接受(工具未调用却标记完成,如会话5f5ae2ab
    中"打开URL"步骤因"打开"不在关键词表而被误判为认知类,4步全部幻觉完成),
    误判仅导致认知类步骤多一次重试(可接受)。

    Args:
        step_description: 步骤描述文本
        step_type: Planner 输出的结构化步骤类型(可选,缺失/非法走启发式)

    Returns:
        True 表示步骤必须调用工具, False 表示可不调用
    """
    normalized = normalize_step_type(step_type)
    if not step_description:
        # 空描述无执行内容;仅结构化action标注时保守强制(正常规划不出现)
        return normalized is StepType.ACTION
    # L0 防幻觉底线: 基于原文判定,客观证据优先于结构化标注与免疫逻辑
    if _FILE_EXTENSION_PATTERN.search(step_description):
        return True
    if any(marker in step_description.lower() for marker in _LOCAL_TOOL_NAME_MARKERS):
        return True
    # L1 结构化主判据
    if normalized is StepType.PRESENTATION:
        return False
    if normalized is StepType.ACTION:
        return True
    # L2 关键词启发式: 语义主干判定
    # 优先判定纯总结呈现类步骤豁免(与原实现策略一致)
    if is_pure_summary_step(step_description):
        return False
    skeleton = _build_semantic_skeleton(step_description).lower()
    if any(kw in skeleton for kw in _ACTION_KEYWORDS):
        return True
    return any(marker in skeleton for marker in _TOOL_NAME_MARKERS)


def build_missing_tool_error(step_description: str, language: Optional[str] = None) -> str:
    """构建无工具调用失败时的错误信息

    用于步骤重试后仍无工具调用时,标记 FAILED 并返回错误信息。
    错误信息会通过 ErrorEvent 传递给前端展示,并记录到 step.error。

    Args:
        step_description: 步骤描述文本(用于错误定位)
        language: 工作语言(错误说明按此渲染;None=中文)

    Returns:
        错误信息字符串,包含步骤描述和操作建议
    """
    return pick_localized(
        f"步骤未调用任何工具即声明完成,疑似工具调用幻觉。"
        f"步骤描述: {step_description[:150]}。"
        f"动作类步骤必须通过工具调用(shell_execute/write_file/"
        f"browser_navigate/browser_click等)实际执行操作后再提交结果,"
        f"禁止凭空声明完成。",
        f"The step declared completion without calling any tool; possible tool-call "
        f"hallucination. Step description: {step_description[:150]}. Action steps must actually "
        f"execute through tool calls (shell_execute/write_file/browser_navigate/browser_click, "
        f"etc.) before submitting results; never claim completion without execution.",
        language,
    )
