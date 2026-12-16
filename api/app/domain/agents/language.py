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

"""Agent 工作语言判定

按用户消息的显式语言指令与脚本分布判定本次工作语言，供提示词包选择、
语言块注入、过程状态文案与最终回复语言校验使用。判定本身为纯函数，
不读请求头，也不解析附件内容；``resolve_session_working_language`` 仅按
会话既有对话补充历史信号，是唯一读取仓储的入口。
"""
from __future__ import annotations

import logging
import re
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Iterable

from app.core.features import is_reply_language_enabled

if TYPE_CHECKING:
    from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# 当前执行的会话工作语言：由 ReAct 步骤执行入口设置，供工具层无参获取
_ACTIVE_LANGUAGE: ContextVar[str | None] = ContextVar("agent_active_language", default=None)


def set_active_language(language: str | None) -> Token:
    """设置当前执行上下文的工作语言

    Args:
        language: 工作语言；``None`` 表示开关关闭/未判定（工具文案回退中文）

    Returns:
        用于恢复的上下文令牌
    """
    return _ACTIVE_LANGUAGE.set(language)


def reset_active_language(token: Token) -> None:
    """恢复设置前的工作语言

    Args:
        token: ``set_active_language`` 返回的令牌
    """
    _ACTIVE_LANGUAGE.reset(token)


def active_language() -> str | None:
    """读取当前执行上下文的工作语言

    Returns:
        工作语言；未设置时返回 ``None``
    """
    return _ACTIVE_LANGUAGE.get()

# 未登记但可识别语种：指令走英文包，回复语言由语言块要求与用户消息一致
AUTO_LANGUAGE = "auto"
# 无法判定时的默认工作语言（与源语言一致）
DEFAULT_WORKING_LANGUAGE = "en"

# 脚本区间：用于统计文本中各书写系统的字符数量
_SCRIPT_RANGES: dict[str, tuple[tuple[int, int], ...]] = {
    "Han": ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF)),
    "Latin": ((0x0041, 0x005A), (0x0061, 0x007A), (0x00C0, 0x024F)),
    "Hiragana": ((0x3040, 0x309F),),
    "Katakana": ((0x30A0, 0x30FF), (0x31F0, 0x31FF)),
    "Hangul": ((0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F)),
    "Thai": ((0x0E00, 0x0E7F),),
    "Cyrillic": ((0x0400, 0x04FF),),
    "Arabic": ((0x0600, 0x06FF),),
    "Devanagari": ((0x0900, 0x097F),),
    "Hebrew": ((0x0590, 0x05FF),),
    "Greek": ((0x0370, 0x03FF),),
}

# 出现即说明「不是中英」的脚本（登记语言若声明了同名脚本则优先按登记判定）
_UNREGISTERED_SCRIPT_MARKERS: tuple[str, ...] = (
    "Hiragana",
    "Katakana",
    "Hangul",
    "Thai",
    "Cyrillic",
    "Arabic",
    "Devanagari",
    "Hebrew",
    "Greek",
)

# 英文高频功能词：用于区分「拉丁脚本的英文」与「其他拉丁语系」
_ENGLISH_FUNCTION_WORDS = frozenset({
    "the", "is", "are", "was", "were", "and", "or", "to", "of", "in", "on",
    "for", "with", "this", "that", "you", "your", "i", "we", "it", "please",
    "can", "could", "would", "should", "how", "what", "why", "when", "where",
})


@dataclass(frozen=True)
class LanguageProfile:
    """语言登记项：检测、语言块与回复校验所需的最小信息

    Attributes:
        code: 语言码（同时用作 ``Plan.language`` 的取值）
        aliases: 别名（含中文名与英文名），用于请求归一与显式指令识别
        english_name: 英文名（语言块与重写指令使用）
        native_name: 本地名（语言块中展示）
        scripts: 该语言使用的脚本
        distinctive_scripts: 能唯一指向该语言的脚本（日语假名、韩语谚文等）
        guard_kind: 回复校验方式，``min_ratio`` 要求主脚本占比达标，``max_cjk`` 要求汉字占比不超标
        guard_threshold: 校验阈值
        guard_min_letters: 少于该字母数不做校验（避免短句误判）
        latin_hints: 拉丁语系的特征词/重音字符，命中达到 2 个即判定为该语言
    """

    code: str
    aliases: tuple[str, ...]
    english_name: str
    native_name: str
    scripts: tuple[str, ...]
    distinctive_scripts: tuple[str, ...] = ()
    guard_kind: str = "min_ratio"
    guard_threshold: float = 0.3
    guard_min_letters: int = 10
    latin_hints: tuple[str, ...] = ()


# 语言登记表：本轮只登记中英，新增语言按 spec §11 追加条目
LANGUAGE_PROFILES: dict[str, LanguageProfile] = {
    "zh": LanguageProfile(
        code="zh",
        aliases=("zh", "zh-cn", "zh-hans", "zh-tw", "中文", "汉语", "简体", "繁体", "chinese", "mandarin"),
        english_name="Chinese",
        native_name="中文",
        scripts=("Han",),
        guard_kind="min_ratio",
        guard_threshold=0.1,
        guard_min_letters=40,
    ),
    "en": LanguageProfile(
        code="en",
        aliases=("en", "en-us", "en-gb", "英文", "英语", "english"),
        english_name="English",
        native_name="English",
        scripts=("Latin",),
        guard_kind="max_cjk",
        guard_threshold=0.2,
        guard_min_letters=10,
    ),
}

# 显式指令模板：{aliases} 由登记表别名填充
_EXPLICIT_PATTERNS: tuple[str, ...] = (
    r"(?:用|使用|以|改成|换成|切换到|请用|请以)\s*(?:{aliases})",
    r"(?:翻译|转|改|换)(?:成|为)\s*(?:{aliases})",
    r"(?:{aliases})\s*(?:回答|回复|输出|作答)",
    r"(?:reply|respond|answer|output)\s+in\s+(?:{aliases})",
    r"(?:in|into)\s+(?:{aliases})",
    r"(?:{aliases})\s*(?:で|으로|로)\s*(?:答えて|回答|답변|답해|reply|respond)",
)

# 剥离噪声：代码块、行内代码、URL、文件名，避免代码与路径干扰脚本统计
_FENCED_CODE = re.compile(r"```.*?```", re.S)
_INLINE_CODE = re.compile(r"`[^`]*`")
_URL = re.compile(r"https?://\S+|www\.\S+")
_FILE_PATH = re.compile(
    r"(?:[\w./-]+/)?[\w.-]+\.(?:py|js|jsx|ts|tsx|json|md|txt|csv|xlsx|xls|docx|doc|pptx|ppt|pdf|zip|png|jpg|jpeg|gif|yaml|yml|toml|sh|html|css)\b",
    re.I,
)
_ACCENT_CHAR = re.compile(r"[À-ÖØ-öø-ÿ¿¡]")
# 模板占位符（{{slot}} / {slot}）：属结构标记，不参与语言判定
_PLACEHOLDER = re.compile(r"\{\{[^{}]*\}\}|\{[^{}]*\}")

# 续接/确认类短句：本身带有语种字符，但不构成语言偏好，应继承上一条用户消息
_CONTINUATION_WORDS = frozenset({
    "继续", "继续吧", "再来", "开始", "好的", "好吧", "好", "可以", "行", "没问题",
    "谢谢", "感谢", "嗯", "收到", "明白", "了解",
    "ok", "okay", "yes", "no", "yep", "nope", "sure", "go", "on", "continue",
    "thanks", "thank", "you", "please",
})

# 运行时注入的伪用户消息前缀：出现在会话事件里但不代表用户的语言偏好
INJECTED_USER_PREFIXES = ("你正在执行任务", "当前步骤", "<working_language>", "[系统提示]")

# 用户可见过程状态文案：按工作语言取用，中文保留改造前原文以保证关闭态逐字一致
_STATUS_TEXTS: dict[str, dict[str, str]] = {
    "zh": {
        "prepare_env": "正在准备运行环境，请稍候...",
        "task_running": "任务执行中，请稍候...",
        "direct_reply_waiting": "正在思考，请稍候...",
        "summarize_heartbeat": "正在整理最终结果...",
        "deliverable_retry": "检测到尚未生成交付物文件,正在补充生成最终报告...",
        "deliverable_step": (
            "根据前序步骤已收集的数据与分析结论,使用 python-docx/openpyxl 生成最终交付物文件"
            "(保存到 /home/ubuntu/ 目录,文件名用英文或拼音避免编码问题),"
            "并在步骤结果 attachments 字段显式声明文件完整路径。"
        ),
        "verification_retry": "检测到部分交付验收判据未达成,正在补充修复...",
        "verification_retry_step": (
            "交付验收未通过,补齐以下判据后重新交付: {criteria}。"
            "基于既有数据与工具生成缺失内容,完成后在步骤结果中声明实际产出文件路径。"
        ),
        "verification_degraded": "部分验收判据未达成,已按现状交付。未达项: {criteria}",
        "verification_unverifiable": "已按现状交付:{note}",
        "unverifiable_note": "另有{count}条判据无法判定: {criteria}",
        "watchdog_aborted_step": "Watchdog介入提前结束执行",
        "watchdog_terminated": "Watchdog终止执行: {reason}",
        "watchdog_degrade_notice": (
            "执行监督: 多次纠偏后仍未取得实质进展({reason}),"
            "将停止扩张执行,基于已完成部分产出阶段性结果并说明未完成项。"
        ),
        "watchdog_terminate_notice": (
            "执行监督: 连续多次纠偏无效({reason}),本次执行已终止以避免继续消耗资源。"
            "已完成部分的结果会保留,可调整需求后重试。"
        ),
        "watchdog_reason_step_repetition": "连续步骤描述相似度{ratio:.2f}(疑似重复执行同类动作)",
        "watchdog_reason_tool_repetition": "最近{count}次工具调用完全相同(工具[{name}]疑似空转)",
        "watchdog_reason_consecutive_failures": "连续2个步骤失败(疑似陷入不可恢复路径)",
    },
    "en": {
        "prepare_env": "Preparing the execution environment, please wait...",
        "task_running": "Task is running, please wait...",
        "direct_reply_waiting": "Thinking, please wait...",
        "summarize_heartbeat": "Compiling the final result...",
        "deliverable_retry": (
            "No deliverable file has been generated yet; supplementing the final report..."
        ),
        "deliverable_step": (
            "Using the data and conclusions collected in previous steps, generate the final "
            "deliverable file with python-docx/openpyxl (save it under /home/ubuntu/ and use "
            "English or pinyin file names to avoid encoding issues), then declare the exact "
            "output file paths in the step result's attachments field."
        ),
        "verification_retry": (
            "Some delivery acceptance criteria are not met yet; supplementing fixes..."
        ),
        "verification_retry_step": (
            "Delivery verification failed. Re-deliver after satisfying these criteria: {criteria}. "
            "Generate the missing content from existing data and tools, then declare the actual "
            "output file paths in the step result."
        ),
        "verification_degraded": (
            "Some acceptance criteria are not met; delivering as-is. Unmet: {criteria}"
        ),
        "verification_unverifiable": "Delivered as-is: {note}",
        "unverifiable_note": "{count} criteria could not be verified: {criteria}",
        "watchdog_aborted_step": "Execution ended early by watchdog intervention",
        "watchdog_terminated": "Execution terminated by watchdog: {reason}",
        "watchdog_degrade_notice": (
            "Execution supervision: no substantive progress after repeated corrections "
            "({reason}). Stopping further expansion and delivering partial results with "
            "unfinished items noted."
        ),
        "watchdog_terminate_notice": (
            "Execution supervision: repeated corrections were ineffective ({reason}); "
            "this run has been terminated to avoid further resource use. Completed partial "
            "results are preserved; adjust the request and retry."
        ),
        "watchdog_reason_step_repetition": (
            "Consecutive step descriptions are {ratio:.2f} similar (possible repeated action)"
        ),
        "watchdog_reason_tool_repetition": (
            "The last {count} tool calls are identical ({name} appears stuck)"
        ),
        "watchdog_reason_consecutive_failures": (
            "Two consecutive steps failed (possibly an unrecoverable path)"
        ),
    },
}


def is_injected_user_text(text: str | None) -> bool:
    """判断文本是否为运行时注入的伪用户消息

    Args:
        text: 会话事件中的用户侧文本

    Returns:
        ``True`` 表示由运行时注入，不应作为语言偏好来源
    """
    return bool(text) and text.lstrip().startswith(INJECTED_USER_PREFIXES)


def normalize_language_code(raw: str | None) -> str | None:
    """把任意语言标记归一化为登记语言码

    Args:
        raw: 语言标记，如 ``zh-CN``、``中文``、``en``、``English``

    Returns:
        登记语言码；未登记或为空时返回 ``None``
    """
    if not raw:
        return None
    tag = str(raw).strip().lower().replace("_", "-")
    if not tag:
        return None
    for code, profile in LANGUAGE_PROFILES.items():
        if tag == code:
            return code
        for alias in profile.aliases:
            if tag == alias.lower().replace("_", "-"):
                return code
        if tag.startswith(f"{code}-"):
            return code
    return None


def detect_message_language(text: str | None) -> str | None:
    """判定一条用户消息的语言

    判定顺序：显式语言指令 > 登记语言的专属脚本 > 拉丁语系特征 > 汉字/拉丁占比。
    汉字与拉丁之外的未登记脚本返回 ``AUTO_LANGUAGE``，由英文提示词包 + 通用语言块兜底。

    Args:
        text: 用户消息原文

    Returns:
        登记语言码、``AUTO_LANGUAGE``，或无语言信号时返回 ``None``
    """
    if not text or not text.strip():
        return None

    explicit = _detect_explicit_language(text)
    if explicit:
        return explicit

    prose = _strip_noise(text)
    if _is_continuation_only(prose):
        return None
    counts = _count_scripts(prose)
    if not counts:
        return None

    distinctive = _detect_distinctive_language(counts)
    if distinctive:
        return distinctive

    latin = counts.get("Latin", 0)
    han = counts.get("Han", 0)

    hinted = _detect_latin_hinted_language(prose, counts)
    if hinted:
        return hinted

    for script in _UNREGISTERED_SCRIPT_MARKERS:
        if counts.get(script, 0) > 0:
            return AUTO_LANGUAGE

    if latin == 0 and han == 0:
        return None
    if han == 0:
        return "en" if _looks_like_english(prose) else AUTO_LANGUAGE
    if latin == 0:
        return "zh"
    # 中英混排：汉字权重按 2 倍计，避免文件名/专有名词把中文句判成英文
    return "zh" if han * 2 >= latin else "en"


def resolve_working_language(
    current_text: str | None,
    history_texts: Iterable[str] | None = None,
    default: str = DEFAULT_WORKING_LANGUAGE,
) -> str:
    """按「本次消息 > 历史消息 > 默认」解析本次工作语言

    Args:
        current_text: 本次用户消息
        history_texts: 历史用户消息（按时间正序传入，内部从最新往回找）
        default: 全部无语言信号时的兜底语言

    Returns:
        登记语言码或 ``AUTO_LANGUAGE``
    """
    candidates: list[str | None] = [current_text]
    if history_texts:
        candidates.extend(reversed([item for item in history_texts if item]))

    for candidate in candidates:
        detected = detect_message_language(candidate)
        if detected:
            return detected
    return default


async def resolve_session_working_language(
        uow_factory: Callable[[], "IUnitOfWork"],
        session_id: str,
        current_text: str | None = None,
        limit: int = 40,
) -> str | None:
    """按当前消息与会话最近对话解析工作语言

    供心跳/过程状态等无计划上下文的链路使用：续接类消息（如「继续」）本身
    没有语言信号，需回溯会话内真实用户消息。

    Args:
        uow_factory: UoW 工厂
        session_id: 会话 ID
        current_text: 本次用户消息；为空时仅按历史判定
        limit: 回溯的对话消息条数

    Returns:
        工作语言；开关关闭时返回 ``None``（调用方保持中文文案）
    """
    if not is_reply_language_enabled():
        return None
    history: list[str] = []
    try:
        async with uow_factory() as uow:
            events = await uow.session.get_recent_dialog_messages(session_id, limit=limit)
        history = [
            item["message"]
            for item in events
            if item.get("role") == "user"
            and isinstance(item.get("message"), str)
            and not is_injected_user_text(item["message"])
        ]
    except Exception as exc:
        logger.debug(f"Session [{session_id}] failed to read history messages, determining language from current message only: {exc}")
    return resolve_working_language(current_text, history)


def build_language_block(language: str | None) -> str:
    """生成注入提示词的语言指令块

    Args:
        language: 工作语言（登记语言码 / ``AUTO_LANGUAGE`` / ``None``）

    Returns:
        ``<working_language>`` 包裹的语言块；``None`` 视为英文
    """
    if language == AUTO_LANGUAGE:
        return (
            "<working_language>\n"
            "The user's message is written in a language other than Chinese or English. "
            "Reply in the same language as the user's message; do not switch to English "
            "or Chinese unless the user asks.\n"
            "</working_language>"
        )

    profile = LANGUAGE_PROFILES.get(normalize_language_code(language) or "en")
    if profile is None or profile.code == "en":
        return (
            "<working_language>\n"
            "Working language: English. Think, reply, and write every plan step, summary, "
            "deliverable, and tool argument in English.\n"
            "</working_language>"
        )
    if profile.code == "zh":
        return (
            "<working_language>\n"
            "本次工作语言：中文（Chinese）。思考过程、正文回复、计划与步骤描述、交付总结、"
            "交付物正文以及工具调用中的自然语言参数，必须全部使用中文。\n"
            "</working_language>"
        )
    return (
        "<working_language>\n"
        f"Working language: {profile.english_name} ({profile.native_name}). Think, reply, and write "
        f"every plan step, summary, deliverable, and tool argument in {profile.english_name}.\n"
        "</working_language>"
    )


def with_language_block(text: str, language: str | None) -> str:
    """在文本前追加语言块

    Args:
        text: 原始文本（用户消息或模板渲染结果）
        language: 工作语言；为空时不追加

    Returns:
        带语言块前缀的文本；``language`` 为空时原样返回
    """
    if not language:
        return text
    return f"{build_language_block(language)}\n\n{text}"


def status_text(key: str, language: str | None = None, **params: object) -> str:
    """取用户可见过程状态文案

    Args:
        key: 文案键（见 ``_STATUS_TEXTS``）
        language: 工作语言；``None`` 表示开关关闭，固定中文以保证关闭态逐字一致
        **params: 文案占位符取值

    Returns:
        目标语言文案
    """
    if language is None:
        code = "zh"
    else:
        code = normalize_language_code(language) or DEFAULT_WORKING_LANGUAGE
    template = _STATUS_TEXTS.get(code, _STATUS_TEXTS[DEFAULT_WORKING_LANGUAGE])[key]
    return template.format(**params) if params else template


def pick_localized(cn: str, en: str, language: str | None = None) -> str:
    """按工作语言在中文母版与英文版本之间选择

    Args:
        cn: 中文母版文本
        en: 英文版本文本
        language: 工作语言；``None``（开关关闭）或中文返回 ``cn``，其余返回 ``en``

    Returns:
        选中的文本
    """
    return cn if language in (None, "zh") else en


def language_display_name(language: str | None) -> str:
    """返回语言的英文展示名（供模板中的 ``{language}`` 使用）

    Args:
        language: 工作语言

    Returns:
        英文名；未登记时回退原值
    """
    profile = LANGUAGE_PROFILES.get(normalize_language_code(language) or "")
    if profile is None:
        return language or ""
    return profile.english_name


def check_reply_language(language: str | None, text: str | None) -> bool:
    """校验回复文本是否符合目标语言

    Args:
        language: 目标工作语言
        text: 回复正文

    Returns:
        ``True`` 表示匹配或无法判定（未登记语言 / 极短文本）；``False`` 表示明显不匹配
    """
    if not text:
        return True
    if language == AUTO_LANGUAGE:
        return True

    profile = LANGUAGE_PROFILES.get(normalize_language_code(language) or "")
    if profile is None:
        return True

    counts = _count_scripts(_strip_noise(text))
    letters = sum(counts.values())
    if letters < profile.guard_min_letters:
        return True

    if profile.guard_kind == "max_cjk":
        han = counts.get("Han", 0)
        latin = counts.get("Latin", 0)
        return han < max(profile.guard_min_letters, latin * profile.guard_threshold)

    primary = sum(counts.get(script, 0) for script in profile.scripts)
    return primary / letters >= profile.guard_threshold


def _strip_noise(text: str) -> str:
    """剥离代码块、行内代码、URL、文件名与模板占位符，只保留自然语言片段"""
    cleaned = _FENCED_CODE.sub(" ", text)
    cleaned = _INLINE_CODE.sub(" ", cleaned)
    cleaned = _URL.sub(" ", cleaned)
    cleaned = _FILE_PATH.sub(" ", cleaned)
    cleaned = _PLACEHOLDER.sub(" ", cleaned)
    return cleaned


def _count_scripts(text: str) -> dict[str, int]:
    """统计文本中各脚本的字符数量（值为 0 的脚本不返回）"""
    counts: dict[str, int] = {}
    for char in text:
        codepoint = ord(char)
        for script, ranges in _SCRIPT_RANGES.items():
            if any(start <= codepoint <= end for start, end in ranges):
                counts[script] = counts.get(script, 0) + 1
                break
    return counts


def _is_continuation_only(text: str) -> bool:
    """是否只包含续接/确认类短句（不构成语言偏好）"""
    stripped = re.sub(r"[\s\W_]+", "", text)
    if not stripped:
        return True
    tokens = re.findall(r"[\u4e00-\u9fff]+|[a-z']+", text.lower())
    if not tokens or "".join(tokens) != stripped:
        return False
    return all(token in _CONTINUATION_WORDS for token in tokens)


def _explicit_patterns(profile: LanguageProfile) -> tuple[re.Pattern[str], ...]:
    """按登记语言别名生成显式指令正则"""
    aliases = "|".join(re.escape(alias) for alias in sorted(profile.aliases, key=len, reverse=True))
    return tuple(re.compile(pattern.format(aliases=aliases), re.I) for pattern in _EXPLICIT_PATTERNS)


def _detect_explicit_language(text: str) -> str | None:
    """识别显式语言指令，取最后一次出现的语言（后出现的指令覆盖前文）"""
    best: tuple[int, str] | None = None
    for code, profile in LANGUAGE_PROFILES.items():
        for pattern in _explicit_patterns(profile):
            for match in pattern.finditer(text):
                if best is None or match.start() > best[0]:
                    best = (match.start(), code)
    return best[1] if best else None


def _detect_distinctive_language(counts: dict[str, int]) -> str | None:
    """按登记语言的专属脚本判定（日语假名、韩语谚文等）"""
    best: tuple[int, str] | None = None
    for code, profile in LANGUAGE_PROFILES.items():
        if not profile.distinctive_scripts:
            continue
        score = sum(counts.get(script, 0) for script in profile.distinctive_scripts)
        if score <= 0:
            continue
        if best is None or score > best[0]:
            best = (score, code)
    return best[1] if best else None


def _detect_latin_hinted_language(text: str, counts: dict[str, int]) -> str | None:
    """按拉丁语系特征词/重音字符判定（西班牙语等后续登记语言使用）"""
    if counts.get("Latin", 0) == 0 or counts.get("Han", 0) > 0:
        return None
    lowered = text.lower()
    best: tuple[int, str] | None = None
    for code, profile in LANGUAGE_PROFILES.items():
        if not profile.latin_hints:
            continue
        hits = sum(1 for hint in profile.latin_hints if hint.lower() in lowered)
        if hits < 2:
            continue
        if best is None or hits > best[0]:
            best = (hits, code)
    return best[1] if best else None


def _looks_like_english(text: str) -> bool:
    """拉丁脚本文本是否更像英文（有英文功能词，或无重音字符）"""
    tokens = re.findall(r"[A-Za-z']+", text.lower())
    if not tokens:
        return False
    english_hits = sum(1 for token in tokens if token in _ENGLISH_FUNCTION_WORDS)
    if english_hits / len(tokens) >= 0.2:
        return True
    return not _ACCENT_CHAR.search(text)
