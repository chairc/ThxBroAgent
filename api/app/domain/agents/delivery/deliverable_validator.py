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

"""最终交付验收器——交付防线单一入口(从补丁式到设计式)

背景: 历史交付事故(21503702/9843490e短命令漂移、24008e50/10ea58f0
schema泄漏、69f627ac超长heredoc混合体)均按"生产实锚→逐点补丁"演进,
防线散落且新形态必然漏防。本模块将全部判据收敛为单一验收入口:
- 判据分级: 确定性判据判废拦截(零误伤原则),概率性倾向仅作观测信号
  (计数不拦截)——新漂移形态先可观测、再依数据决定是否升级为拦截;
- 清洗与判定一体: heredoc命令段剥离后对残留验收,叙述正文保留交付;
- 指标化: 每次验收经metrics上报判定结果与信号,防线效果可度量。

验收链(summarize最终文本与flow兜底步骤result共用):
strip_command_blocks → 空文本/短命令/命令污染/超长内联脚本/失控重复判废
→ 观测信号(代码围栏/base64/英文轨迹密度) → 返回(清洗后文本, 判定)。
"""
import logging
import re
from dataclasses import dataclass, field
from typing import Tuple

from app.domain.agents.delivery.delivery_json_sanitizer import (
    looks_like_command_blob,
    looks_like_shell_command,
    strip_command_blocks,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 确定性判废判据(盲区A: 超长单行内联脚本)
# 形态: python3 -c "..."/bash -c '...'等单行内联脚本超过常规叙述长度,
# 在最终交付正文中出现即为泄漏(正常总结至多引用短命令)。
# 双条件防误伤: 行首解释器+-c+引号开头 且 行长≥阈值。
# ---------------------------------------------------------------------------
_INLINE_SCRIPT_LINE_RE = re.compile(
    r"(?:python3?|node|bash|sh|zsh|php|ruby|perl)\s+(?:-{1,2}[A-Za-z]+\s+)*-c\s+[\"']"
)
_INLINE_SCRIPT_LINE_MIN_LENGTH = 300

# ---------------------------------------------------------------------------
# 失控重复判据(借鉴Hermes repetition_guard): LLM退化循环输出判废
# 形态: ①同一行高频复读(行频次与占比双阈值) ②尾部短单元循环
# ("完成完成完成..."/"。。。..."等退化尾部)。判据保守防误伤列表型
# 正常总结(各行内容互不相同)与常规省略号(循环次数低于阈值)。
# ---------------------------------------------------------------------------
_REPETITION_LINE_MIN_REPEATS = 5
_REPETITION_LINE_MIN_RATIO = 0.4
_REPETITION_TAIL_WINDOW = 200
_REPETITION_MAX_UNIT_LENGTH = 20
_REPETITION_MIN_LOOPS = 8

# ---------------------------------------------------------------------------
# 观测信号(仅计数不拦截): 密度阈值偏保守,命中即上报供新形态预警
# ---------------------------------------------------------------------------
# 代码围栏(```)内容占比(且含代码标记,排除大段引用文本)
_CODE_FENCE_MARKER_RE = re.compile(
    r"(?:^|\n)\s*(?:import\s|from\s+\w+\s+import|def\s|class\s|</|function\s|SELECT\s|#include)"
)
_CODE_FENCE_MIN_RATIO = 0.5
# base64长串占比(工具二进制结果泄漏特征)
_BASE64_RUN_RE = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
_BASE64_MIN_RATIO = 0.2
# 英文执行轨迹行占比("Let me..."等思考文本混入交付正文)
_TRACE_LINE_RE = re.compile(
    r"^(?:Let me|I(?:'ll| will| need to| should| have to| can)|Now I|First,|Then I|OK[,!]|Done[.!])"
)
_TRACE_MIN_RATIO = 0.3

# 观测信号名(指标label,有界集合)
SIGNAL_CODE_FENCE_HEAVY = "code_fence_heavy"
SIGNAL_BASE64_HEAVY = "base64_heavy"
SIGNAL_TRACE_HEAVY = "trace_heavy"


@dataclass(frozen=True)
class DeliveryVerdict:
    """交付验收判定

    Attributes:
        accepted: 是否通过验收(True=照常交付,False=判废走步骤结果兜底)
        reason: 判废原因码(空串=通过; empty/shell_command/command_blob/
            inline_script/repetition)
        command_stripped: 验收前是否剥离过命令段(空文本判废时的归因依据)
        signals: 观测信号集合(通过时检测,仅计数不拦截)
    """
    accepted: bool
    reason: str = ""
    command_stripped: bool = False
    signals: Tuple[str, ...] = field(default_factory=tuple)


def evaluate_final_message(message: str, stage: str = "summarize") -> Tuple[str, DeliveryVerdict]:
    """清洗并验收最终交付文本(防线单一入口)

    Args:
        message: 待验收文本(summarize最终message或flow兜底步骤result)
        stage: 验收阶段(指标label: summarize/fallback)

    Returns:
        (清洗后文本, 判定)。判废时调用方走ErrorEvent→步骤结果兜底,
        清洗后文本仅供日志定位,不得交付
    """
    cleaned = strip_command_blocks(message)
    command_stripped = cleaned != message
    stripped = cleaned.strip()

    if not stripped:
        verdict = DeliveryVerdict(False, "empty", command_stripped)
    elif looks_like_shell_command(stripped):
        verdict = DeliveryVerdict(False, "shell_command", command_stripped)
    elif looks_like_command_blob(stripped):
        verdict = DeliveryVerdict(False, "command_blob", command_stripped)
    elif _has_long_inline_script(stripped):
        verdict = DeliveryVerdict(False, "inline_script", command_stripped)
    elif _has_runaway_repetition(stripped):
        verdict = DeliveryVerdict(False, "repetition", command_stripped)
    else:
        verdict = DeliveryVerdict(True, "", command_stripped, _detect_drift_signals(stripped))

    _emit_metrics(stage, verdict)
    if not verdict.accepted:
        logger.warning(f"Delivery acceptance failed (stage={stage}, reason={verdict.reason}): {stripped[:120]}")
    elif verdict.signals:
        logger.info(f"Delivery acceptance passed but drift signals detected (stage={stage}, signals={verdict.signals})")
    return cleaned, verdict


def _has_long_inline_script(text: str) -> bool:
    """超长单行内联脚本判定(盲区A): 任一行命中解释器-c开头且行长≥阈值"""
    return any(
        len(line) >= _INLINE_SCRIPT_LINE_MIN_LENGTH and _INLINE_SCRIPT_LINE_RE.search(line)
        for line in text.splitlines()
    )


def _has_runaway_repetition(text: str) -> bool:
    """失控重复判定(借鉴Hermes repetition_guard): 行级高频复读或尾部单元循环"""
    lines = [line for line in (ln.strip() for ln in text.splitlines()) if line]
    if lines:
        counts: dict = {}
        for line in lines:
            counts[line] = counts.get(line, 0) + 1
        max_count = max(counts.values())
        if (
            max_count >= _REPETITION_LINE_MIN_REPEATS
            and max_count / len(lines) >= _REPETITION_LINE_MIN_RATIO
        ):
            return True
    return _has_trailing_unit_loop(text)


def _has_trailing_unit_loop(text: str) -> bool:
    """尾部短单元循环判定: 文本尾部由≤20字符单元连续重复≥阈值次构成"""
    tail = text.rstrip()[-_REPETITION_TAIL_WINDOW:]
    for unit_len in range(1, min(_REPETITION_MAX_UNIT_LENGTH, len(tail)) + 1):
        unit = tail[-unit_len:]
        loops = 0
        end = len(tail)
        while end >= unit_len and tail[end - unit_len:end] == unit:
            loops += 1
            end -= unit_len
        if loops >= _REPETITION_MIN_LOOPS:
            return True
    return False


def _detect_drift_signals(text: str) -> Tuple[str, ...]:
    """观测信号检测(不拦截): 代码围栏/base64/英文轨迹密度超阈值即上报"""
    signals = []
    total_chars = len(text)
    if total_chars > 0:
        if _fenced_code_ratio(text) >= _CODE_FENCE_MIN_RATIO:
            signals.append(SIGNAL_CODE_FENCE_HEAVY)
        base64_chars = sum(len(run) for run in _BASE64_RUN_RE.findall(text))
        if base64_chars / total_chars >= _BASE64_MIN_RATIO:
            signals.append(SIGNAL_BASE64_HEAVY)
    non_empty_lines = [line for line in text.splitlines() if line.strip()]
    if non_empty_lines:
        trace_lines = sum(1 for line in non_empty_lines if _TRACE_LINE_RE.match(line.strip()))
        if trace_lines / len(non_empty_lines) >= _TRACE_MIN_RATIO:
            signals.append(SIGNAL_TRACE_HEAVY)
    return tuple(signals)


def _fenced_code_ratio(text: str) -> float:
    """代码围栏内容占非空白字符比例(围栏内须含代码标记,排除大段引用文本)"""
    parts = text.split("```")
    # 偶数下标为围栏外,奇数下标为围栏内(以```分隔的交替片段)
    fenced_parts = parts[1::2]
    if not fenced_parts:
        return 0.0
    fenced_text = "\n".join(fenced_parts)
    if not _CODE_FENCE_MARKER_RE.search(fenced_text):
        return 0.0
    total = sum(len(part.strip()) for part in parts)
    if total == 0:
        return 0.0
    return sum(len(part.strip()) for part in fenced_parts) / total


def _emit_metrics(stage: str, verdict: DeliveryVerdict) -> None:
    """上报验收判定与观测信号(指标绝不阻断交付)"""
    try:
        # 局部导入: 可观测性为共享横切模块, 指标异常绝不阻断交付
        from app.core.metrics import (
            observe_delivery_guard,
            observe_delivery_signal,
        )

        observe_delivery_guard(stage, verdict.reason or "delivered")
        for signal in verdict.signals:
            observe_delivery_signal(stage, signal)
    except Exception as e:
        logger.debug(f"Failed to report delivery acceptance metrics (ignored): {e}")
