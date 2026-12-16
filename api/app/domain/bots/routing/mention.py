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

"""U4 群聊 @ 直呼解析契约

匹配优先级（确定性，不猜、不随机）：
1. slug 精确匹配（忽略大小写）；
2. 显示名精确匹配；
3. slug 唯一前缀（忽略大小写）。

多义/同名冲突必须显式报错并列出候选；未命中同样显式报错，禁止静默忽略。
仅把**能解析到群成员**的 `@token` 视为直呼；消息首位的 `@token` 即使解析
失败也视为用户的直呼意图（报错而非忽略），非首位的未知 `@token` 忽略，
避免把邮箱等普通文本误判成提及。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

_MENTION_PATTERN = re.compile(r"@([A-Za-z0-9_\-\u4e00-\u9fa5]+)")

# 解析失败原因
REASON_NOT_FOUND = "not_found"
REASON_AMBIGUOUS = "ambiguous"
REASON_NOT_MEMBER = "not_member"


@dataclass(frozen=True)
class MentionMember:
    """可被 @ 的群成员（仅需匹配所需的最小投影）"""

    bot_id: str
    slug: str
    name: str = ""


@dataclass(frozen=True)
class MentionHit:
    """一次解析成功的 @ 提及"""

    token: str
    member: MentionMember
    start: int
    end: int
    leading: bool


class MentionError(Exception):
    """@ 解析失败（调用方转为用户可见错误，不得静默忽略）"""

    def __init__(
            self,
            reason: str,
            token: str,
            message: str,
            candidates: Optional[Sequence[MentionMember]] = None,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.token = token
        self.message = message
        self.candidates: List[MentionMember] = list(candidates or [])


def format_candidates(members: Sequence[MentionMember], limit: int = 8) -> str:
    """格式化可提及的成员候选

    Args:
        members: 群成员列表
        limit: 最大返回数量

    Returns:
        str: 候选文本
    """
    parts: List[str] = []
    for member in list(members)[:limit]:
        if member.name and member.name != member.slug:
            parts.append(f"`{member.slug}`（{member.name}）")
        else:
            parts.append(f"`{member.slug}`")
    return "、".join(parts) if parts else "（空）"


def extract_mentions(text: str) -> List[tuple]:
    """提取文本中的提及令牌

    Args:
        text: 消息文本

    Returns:
        list: 提及令牌列表
    """
    return [
        (match.group(1), match.start(), match.end())
        for match in _MENTION_PATTERN.finditer(text or "")
    ]


def resolve_mention(token: str, members: Sequence[MentionMember]) -> MentionMember:
    """把提及令牌解析为成员

    Args:
        token: 提及令牌
        members: 群成员列表
    """
    normalized = (token or "").strip().lower()
    if not normalized:
        raise MentionError(
            REASON_NOT_FOUND, token, "空的 @ 提及", candidates=members,
        )

    # 1.slug 精确（忽略大小写）
    exact_slug = [m for m in members if m.slug.lower() == normalized]
    if len(exact_slug) == 1:
        return exact_slug[0]
    if len(exact_slug) > 1:
        raise MentionError(
            REASON_AMBIGUOUS, token,
            f"@{token} 匹配到多个 Bot，请使用完整 slug："
            f"{format_candidates(exact_slug)}",
            candidates=exact_slug,
        )

    # 2.显示名精确
    exact_name = [m for m in members if (m.name or "").strip().lower() == normalized]
    if len(exact_name) == 1:
        return exact_name[0]
    if len(exact_name) > 1:
        raise MentionError(
            REASON_AMBIGUOUS, token,
            f"@{token} 与多个 Bot 显示名相同，请改用 slug："
            f"{format_candidates(exact_name)}",
            candidates=exact_name,
        )

    # 3.slug 唯一前缀
    prefix = [m for m in members if m.slug.lower().startswith(normalized)]
    if len(prefix) == 1:
        return prefix[0]
    if len(prefix) > 1:
        raise MentionError(
            REASON_AMBIGUOUS, token,
            f"@{token} 是多个 Bot 的公共前缀，请补全：{format_candidates(prefix)}",
            candidates=prefix,
        )

    raise MentionError(
        REASON_NOT_MEMBER, token,
        f"@ 的 Bot「{token}」不在本群成员中，可用成员：{format_candidates(members)}",
        candidates=members,
    )


def resolve_message_mentions(
        text: str,
        members: Sequence[MentionMember],
) -> List[MentionHit]:
    """解析消息中的全部提及成员

    Args:
        text: 消息文本
        members: 群成员列表

    Returns:
        list: 命中成员列表
    """
    raw = text or ""
    leading_offset = len(raw) - len(raw.lstrip())
    hits: List[MentionHit] = []
    leading_error: Optional[MentionError] = None

    for token, start, end in extract_mentions(raw):
        leading = start == leading_offset
        try:
            member = resolve_mention(token, members)
        except MentionError as exc:
            if leading and leading_error is None:
                leading_error = exc
            continue
        hits.append(MentionHit(
            token=token, member=member, start=start, end=end, leading=leading,
        ))

    if not hits:
        if leading_error is not None:
            raise leading_error
        return []

    unique = {hit.member.bot_id: hit for hit in hits}
    if len(unique) > 1:
        raise MentionError(
            REASON_AMBIGUOUS, ",".join(hit.token for hit in hits),
            "一条消息只能 @ 一个 Bot，请拆分后分别发送",
            candidates=[hit.member for hit in hits],
        )
    return hits


def strip_mentions(text: str, member: MentionMember) -> str:
    """移除文本中的指定成员提及

    Args:
        text: 消息文本
        member: 目标成员

    Returns:
        str: 清理后的文本
    """
    raw = text or ""
    target_slug = member.slug.lower()
    target_name = (member.name or "").strip().lower()

    def _replace(match: "re.Match[str]") -> str:
        token = match.group(1).lower()
        if token == target_slug or (target_name and token == target_name):
            return ""
        if len(token) >= 2 and target_slug.startswith(token):
            return ""
        return match.group(0)

    return _MENTION_PATTERN.sub(_replace, raw).strip()
