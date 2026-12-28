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

"""ReAct 执行 Agent 的提问与跟进询问识别辅助。

将 message_ask_user 的声明性/跟进文本过滤、候选答案规范化与反问消息事件
构造独立为纯辅助模块，避免 façade 与步骤 Mixin 循环依赖；原模块保留再导出。
"""
import logging
import re
from typing import Any, List

from app.core.features import is_ask_user_options_enabled
from app.domain.sessions.models.event import MessageEvent

logger = logging.getLogger(__name__)

# 提问文本识别: 检测文本是否为真正的提问而非声明性通知
# 防御LLM误用message_ask_user发送声明性文本(如"已完成图片识别与天气查询"),
# 导致会话永久卡在WAITING状态(用户无问题可回复)
# 中文提问标志词:疑问语气词+疑问代词+请求输入指令
_ZH_QUESTION_MARKERS: tuple = (
    "吗", "呢", "啥", "么",  # 疑问语气词
    "什么", "怎么", "怎样", "如何", "是否", "能否", "能不能",  # 疑问代词/副词
    "哪个", "哪些", "哪里", "哪儿", "多少", "为什么", "为何", "谁", "何时",  # 疑问代词
    "是不是", "对吗", "行吗", "可以吗", "好不好",  # 正反问句
    "请输入", "请提供", "请选择", "请确认", "请告诉我", "请回复", "请说明",  # 请求输入指令
    "需要您", "请问您", "麻烦您", "希望您",  # 礼貌请求输入
)
# 英文提问标志词(用词边界匹配避免误匹配如"whatever"包含"what")
_EN_QUESTION_PATTERN: re.Pattern = re.compile(
    r'\b(what|how|why|when|where|who|which|whose|whom|'
    r'could you|would you|can you|do you|are you|is it|'
    r'should|may i|shall|please enter|please provide|'
    r'please select|please confirm|please tell|please reply)\b',
    re.IGNORECASE,
)


def _is_likely_question(text: str) -> bool:
    """检测文本是否为提问而非声明性通知

    通过提问标志词和问号标点判断,覆盖中英文常见提问模式。
    用于防御LLM误用message_ask_user发送声明性通知(如"已完成xxx查询"),
    导致会话永久卡在WAITING状态(会话93b442bd根因)。

    判定逻辑(任一命中即为提问):
    1. 包含问号(最可靠信号)
    2. 包含中文提问标志词
    3. 匹配英文提问标志词模式

    Args:
        text: message_ask_user的text参数

    Returns:
        True表示文本是提问,应触发WaitEvent等待用户回复
        False表示文本是声明性通知,应跳过WaitEvent继续执行
    """
    if not text:
        return False
    text = text.strip()
    if not text:
        return False
    # 1. 问号判定(最可靠)
    if "？" in text or "?" in text:
        return True
    # 2. 中文提问标志词判定
    if any(marker in text for marker in _ZH_QUESTION_MARKERS):
        return True
    # 3. 英文提问标志词模式匹配
    if _EN_QUESTION_PATTERN.search(text):
        return True
    return False


_MAX_ASK_OPTIONS = 6


def _normalize_ask_options(raw: Any) -> List[str]:
    """规范化 message_ask_user 的候选答案

    兼容 LLM 传入单个字符串或字符串数组；去空、去重并限制数量，
    避免脏参数直接进入前端选择列表。

    Args:
        raw: 工具参数中的 options 原始值

    Returns:
        规范化后的候选答案列表（无有效项时为空列表）
    """
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    options: List[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        options.append(text)
        if len(options) >= _MAX_ASK_OPTIONS:
            break
    return options


def _build_ask_message(ask_text: str, raw_options: Any) -> MessageEvent:
    """构造反问消息事件

    Args:
        ask_text: 提问正文
        raw_options: 工具参数中的候选答案原始值

    Returns:
        带 ``is_ask`` 标记的助手消息；开关关闭时候选答案恒为空
    """
    ask_options = (
        _normalize_ask_options(raw_options) if is_ask_user_options_enabled() else []
    )
    return MessageEvent(
        role="assistant",
        message=ask_text,
        is_ask=True,
        ask_options=ask_options,
    )


# 跟进询问检测(防御message_ask_user误用导致WAITING卡死)
# LLM在任务结果获取后(如天气查询完成),偶发用message_ask_user询问
# "是否需要进一步了解?"/"还需要其他帮助吗?"等跟进问题。这类询问
# 虽然是真实的提问(含问号/疑问词),但不属于"任务无法继续除非用户回答"
# 的场景,会导致会话永久卡在WAITING状态(用户不回复则无法继续)。
# 检测到跟进询问时跳过WaitEvent,让LLM继续执行直接交付结果。
_FOLLOWUP_INQUIRY_PATTERNS: tuple = (
    # "进一步"类跟进
    "进一步了解", "进一步的信息", "进一步的查询", "进一步的分析",
    "更详细的信息", "更详细的", "更多详情", "更多信息",
    # "其他帮助"类跟进
    "其他帮助", "其他问题", "其他需求", "其他事项",
    "还有什么", "还有其他", "还需要其他",
    # "需要我"类跟进
    "需要我为您", "需要我帮", "需要我提供",
    "可以为您做", "还能帮您",
    # "是否需要"类跟进(任务完成后)
    "是否需要进一步", "是否需要更多", "是否需要更详细",
    "是否需要其他", "是否还需要",
    # 英文跟进
    "need more", "need further", "need any other",
    "anything else", "can i help you with anything",
    "would you like more",
)


def _is_followup_inquiry(text: str) -> bool:
    """检测文本是否为任务完成后的跟进询问

    跟进询问特征:任务结果已获取后,LLM追问用户"是否需要进一步了解"等。
    这类询问虽是真实提问,但不属于"任务无法继续除非用户回答"的场景,
    会导致会话永久卡在WAITING状态。

    Args:
        text: message_ask_user的text参数

    Returns:
        True表示是跟进询问,应跳过WaitEvent让LLM继续执行
        False表示不是跟进询问,可能是合法的需要用户回答的问题
    """
    if not text:
        return False
    text_lower = text.strip().lower()
    if not text_lower:
        return False
    return any(pattern in text_lower for pattern in _FOLLOWUP_INQUIRY_PATTERNS)
