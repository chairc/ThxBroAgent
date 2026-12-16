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

"""轮次信号派生(纯函数, 无 IO)

任务账本是跨会话的只读标量投影, 不加载 events 大字段, 因此"在等什么/为什么失败"
必须在写入侧固化成标量。这里只做事件语义到两列信号的收敛:

- 用户消息 = 新一轮开始 → 两列清空
- WaitEvent = 本轮进入等待 → wait_reason 取事件自带原因, 失败摘要清空
- ErrorEvent = 本轮失败收尾 → failure_summary 取用户可见文案, 等待原因清空
- 最终答案 = 本轮成功收尾 → 两列清空

语义互斥: 同一轮次最多一列非空。取不到就留 None(不推断、不造文案)。
"""
from dataclasses import dataclass
from typing import Optional

from app.domain.sessions.models.event import ErrorEvent, MessageEvent, WaitEvent

# 单列文案上限: 账本只展示摘要, 超长截断避免把整段问答写进列表行
SIGNAL_TEXT_LIMIT = 200


@dataclass(frozen=True)
class TurnSignals:
    """一次事件的信号落库值(None 表示清空)"""

    wait_reason: Optional[str] = None
    failure_summary: Optional[str] = None


def normalize_signal_text(
        text: Optional[str], limit: int = SIGNAL_TEXT_LIMIT,
) -> Optional[str]:
    """空白归一 + 超长截断; 空文本返回 None(落库为 NULL, 前端不渲染)

    Args:
        text: 文本内容
        limit: 数量上限
    """
    if not text:
        return None
    value = " ".join(str(text).split())
    if not value:
        return None
    if limit > 0 and len(value) > limit:
        return value[:limit].rstrip() + "…"
    return value


def derive_turn_signals(event: object) -> Optional[TurnSignals]:
    """事件 → 信号落库值; 与该两列无关的事件返回 None(调用方不写列)

    Args:
        event: 事件对象
    """
    if isinstance(event, WaitEvent):
        return TurnSignals(
            wait_reason=normalize_signal_text(getattr(event, "reason", "")),
        )
    if isinstance(event, ErrorEvent):
        return TurnSignals(
            failure_summary=normalize_signal_text(event.user_message or event.error),
        )
    if isinstance(event, MessageEvent):
        if event.role == "user":
            return TurnSignals()
        # 思考聚合(is_thinking=True)不代表本轮收口, 不清失败摘要
        if event.is_final and not event.is_thinking:
            return TurnSignals()
    return None