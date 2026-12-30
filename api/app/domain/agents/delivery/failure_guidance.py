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

"""U1 统一失败卡片的文案与动作映射（纯函数，无 IO）

设计约束（见 docs/spec.md §4）：
- 开关关闭：`apply_guidance` 原样返回事件，前端走旧渲染（逐行为不变）；
- 只填不覆盖：调用方显式设置的 `hint` / `actions` 优先；
- 动作枚举与 `ErrorAction` 一致，单卡片最多 3 条；
- 每条失败至少一个"人类可执行"的动作，不允许只给错误码；
- A2A 入站 hint 由调用方传入本次请求语言，未传时保持中文（与改动前逐字一致）。
"""
from __future__ import annotations

import logging
from typing import List, Tuple

from app.core.features import is_failure_card_enabled
from app.domain.agents.language import (
    active_language,
    normalize_language_code,
    pick_localized,
)
from app.domain.sessions.models.event import ErrorAction, ErrorEvent

logger = logging.getLogger(__name__)

# 动作名（与 ErrorAction Literal 保持一致）
ACTION_RETRY = "retry_turn"
ACTION_RESUME = "resume_from_here"
ACTION_ADJUST_BUDGET = "adjust_budget"
ACTION_CHANGE_APPROACH = "change_approach"
ACTION_COPY_DIAGNOSTICS = "copy_diagnostics"
ACTION_OPEN_BOT_LIST = "open_bot_list"
ACTION_NEW_SESSION = "new_session"
ACTION_OPEN_PLAN_CREDITS = "open_plan_credits"

# 未知错误的兜底文案（不允许空态）
DEFAULT_HINT = "系统处理时出现异常，本轮未完成，此前已完成的结果已保留。"
DEFAULT_HINT_EN = "Something went wrong while processing; this round did not finish, and previously completed results are preserved."

_MAX_ACTIONS = 3

# Bot 不可用：按 reason 给出"为什么 + 去处"
_BOT_REASON_GUIDANCE = {
    "bot_missing": (
        "该 Bot 已被删除，当前会话无法继续。",
        [ACTION_OPEN_BOT_LIST, ACTION_NEW_SESSION, ACTION_COPY_DIAGNOSTICS],
    ),
    "bot_disabled": (
        "该 Bot 已被管理员停用，当前会话无法继续。",
        [ACTION_OPEN_BOT_LIST, ACTION_NEW_SESSION, ACTION_COPY_DIAGNOSTICS],
    ),
    "version_revoked": (
        "该会话固定的 Bot 版本已撤回，无法继续。",
        [ACTION_NEW_SESSION, ACTION_OPEN_BOT_LIST, ACTION_COPY_DIAGNOSTICS],
    ),
    "permission_revoked": (
        "你对这个 Bot 的使用权限已被收回。",
        [ACTION_OPEN_BOT_LIST, ACTION_COPY_DIAGNOSTICS],
    ),
    "config_invalid": (
        "该 Bot 版本的配置不合法，无法启动本轮任务。",
        [ACTION_OPEN_BOT_LIST, ACTION_COPY_DIAGNOSTICS],
    ),
}

_BOT_REASON_GUIDANCE_EN = {
    "bot_missing": "This Bot has been deleted, so the current session cannot continue.",
    "bot_disabled": "This Bot has been disabled by an administrator, so the current session cannot continue.",
    "version_revoked": "The Bot version pinned to this session has been revoked; it cannot continue.",
    "permission_revoked": "Your permission to use this Bot has been revoked.",
    "config_invalid": "This Bot version has an invalid configuration, so this round cannot start.",
}

# 入站（A2A）错误：给调用方的机器可读建议
# (中文提示, 英文提示, suggested_action) —— suggested_action 与语言无关，取值见
# 测试与文档：retry_later / fix_request / retry_with_new_key / contact_admin
_INBOUND_SUGGESTIONS = {
    "A2A_MESSAGE_INVALID": (
        "检查 message.messageId 与 text 是否填写完整",
        "Check that message.messageId and text are both filled in",
        "fix_request",
    ),
    "A2A_BODY_TOO_LARGE": (
        "缩小请求体后重试",
        "Shrink the request body and retry",
        "fix_request",
    ),
    "A2A_RATE_LIMITED": (
        "等待约 1 分钟后重试，或降低调用频率",
        "Wait about 1 minute and retry, or lower the call rate",
        "retry_later",
    ),
    "A2A_BOT_OVERLOADED": (
        "该 Bot 并发已满，稍后重试或联系管理员扩容",
        "This Bot is at its concurrency limit; retry later or contact the administrator to scale it",
        "retry_later",
    ),
    "A2A_IDEMPOTENCY_CONFLICT": (
        "换一个新的 messageId 重新提交",
        "Resubmit with a new messageId",
        "retry_with_new_key",
    ),
    "A2A_TEMPORARILY_UNAVAILABLE": (
        "服务繁忙，指数退避后重试",
        "The service is busy; retry with exponential backoff",
        "retry_later",
    ),
    "A2A_AUTH_MISSING": (
        "缺少调用凭证，请在 Authorization 头携带 access key",
        "Missing credentials; send the access key in the Authorization header",
        "fix_request",
    ),
    "A2A_AUTH_EXPIRED": (
        "调用凭证已过期，请重新签发后重试",
        "Credentials have expired; reissue them and retry",
        "retry_with_new_key",
    ),
    "A2A_AUTH_INVALID": (
        "核对 access key / 签名与时间戳，或联系管理员",
        "Verify the access key, signature, and timestamp, or contact the administrator",
        "contact_admin",
    ),
    "A2A_CREDENTIAL_REVOKED": (
        "凭证已撤销，请联系 Bot 管理员重新签发",
        "The credential has been revoked; contact the Bot administrator to reissue it",
        "contact_admin",
    ),
    "A2A_BAD_REQUEST": (
        "请求体不是合法的 A2A 消息，请核对后重试",
        "The request body is not a valid A2A message; fix it and retry",
        "fix_request",
    ),
    "A2A_FORBIDDEN": (
        "调用方无权访问该 Bot，请联系 Bot 管理员授权",
        "The caller is not authorized for this Bot; contact the Bot administrator for access",
        "contact_admin",
    ),
    "A2A_BOT_NOT_FOUND": (
        "Bot 不存在或未发布，请核对 slug",
        "The Bot does not exist or is not published; verify the slug",
        "fix_request",
    ),
    "A2A_BOT_UNAVAILABLE": (
        "目标 Bot 当前不可用，稍后重试或联系管理员",
        "The target Bot is currently unavailable; retry later or contact the administrator",
        "retry_later",
    ),
    "A2A_DELEGATION_BLOCKED": (
        "该 Bot 未被授权向目标 Bot 委派，请联系管理员",
        "This Bot is not authorized to delegate to the target Bot; contact the administrator",
        "contact_admin",
    ),
    "A2A_TASK_NOT_FOUND": (
        "核对 taskId 与调用身份是否一致",
        "Verify that the taskId matches the calling identity",
        "fix_request",
    ),
    "A2A_TASK_FAILED": (
        "任务执行失败，请稍后重试；持续失败请联系管理员",
        "The task failed; retry later, and contact the administrator if it keeps failing",
        "retry_later",
    ),
    "A2A_TASK_TIMED_OUT": (
        "任务执行超时，建议缩小任务范围后重试",
        "The task timed out; narrow the task scope and retry",
        "retry_later",
    ),
    "A2A_INIT_TIMEOUT": (
        "Bot 初始化超时，请稍后重试",
        "Bot initialization timed out; retry later",
        "retry_later",
    ),
    "A2A_INTERNAL": (
        "Bot 内部处理异常，请稍后重试；持续失败请联系管理员",
        "The Bot hit an internal error; retry later, and contact the administrator if it keeps failing",
        "retry_later",
    ),
    "A2A_INBOUND_DISABLED": (
        "该 Bot 未开启对外接入，请联系管理员",
        "Inbound access is disabled for this Bot; contact the administrator",
        "contact_admin",
    ),
}
_INBOUND_DEFAULT = (
    "稍后重试；若持续失败请联系管理员",
    "Retry later; contact the administrator if it keeps failing",
    "retry_later",
)


def _action(action: str, label: str = "", target: str = "") -> ErrorAction:
    return ErrorAction(action=action, label=label, target=target)


def _cap(actions: List[ErrorAction]) -> List[ErrorAction]:
    return actions[:_MAX_ACTIONS]


def build_guidance(
        error_code: str, *, bot_reason: str = "", language: str | None = None,
) -> Tuple[str, List[ErrorAction]]:
    """按错误码返回 (一句话为什么, 可执行动作列表)

    纯映射，不做 IO，不读开关（开关由 apply_guidance 判定）。

    Args:
        error_code: 错误码
        bot_reason: 机器人原因
        language: 工作语言（文案按此渲染；None=中文）
    """
    code = (error_code or "").strip().upper()

    if code == "BOT_UNAVAILABLE":
        reason = (bot_reason or "").strip()
        hint, actions = _BOT_REASON_GUIDANCE.get(
            reason,
            ("该 Bot 当前不可用，当前会话无法继续。",
             [ACTION_OPEN_BOT_LIST, ACTION_COPY_DIAGNOSTICS]),
        )
        hint = pick_localized(
            hint,
            _BOT_REASON_GUIDANCE_EN.get(
                reason, "This Bot is currently unavailable; the current session cannot continue.",
            ),
            language,
        )
        return hint, _cap([_action(a) for a in actions])

    if code == "BOT_PERMISSION_REVOKED":
        # 与"工具级权限拒绝"分开：这里只表示用户对该 Bot 的使用授权被撤回，
        # 现有代码无法在不改工具结构的前提下识别工具级权限拒绝（见 U1 汇报说明）
        return (
            pick_localized(
                "你对该 Bot 的使用授权已被撤回，当前会话无法继续。",
                "Your authorization to use this Bot has been revoked; the current session cannot continue.",
                language,
            ),
            _cap([_action(ACTION_OPEN_BOT_LIST), _action(ACTION_COPY_DIAGNOSTICS)]),
        )

    if code == "WATCHDOG_TERMINATED":
        # 卡住自动终止：换一种说法/缩小范围比原样重试更有效
        return (
            pick_localized(
                "任务长时间没有实质进展，已提前停止，此前结果已保留。",
                "The task made no substantive progress for a long time and was stopped early; previous results are preserved.",
                language,
            ),
            _cap([
                _action(ACTION_CHANGE_APPROACH),
                _action(ACTION_RETRY),
                _action(ACTION_COPY_DIAGNOSTICS),
            ]),
        )

    if code == "BOT_MENTION_INVALID":
        # @ 目标不存在/停用/无权：原因文案已由后端给出，系统内没有对应修复页
        return (
            pick_localized(
                "本轮 @ 的 Bot 不可用，本轮未开始执行。",
                "The Bot mentioned with @ is unavailable this turn, so execution did not start.",
                language,
            ),
            _cap([_action(ACTION_COPY_DIAGNOSTICS)]),
        )

    if code == "CREDITS_EXHAUSTED":
        return (
            pick_localized(
                "套餐额度与积分已用尽，请升级套餐或充值积分后继续。",
                "Your plan and credit quota have been used up. Please upgrade your plan or top up credits to continue.",
                language,
            ),
            _cap([
                _action(ACTION_OPEN_PLAN_CREDITS),
                _action(ACTION_COPY_DIAGNOSTICS),
            ]),
        )

    if code == "CREDITS_UNAVAILABLE":
        return (
            pick_localized(
                "当前没有可用额度，请升级套餐或充值积分后继续。",
                "No credit quota is available. Please upgrade your plan or top up credits to continue.",
                language,
            ),
            _cap([
                _action(ACTION_OPEN_PLAN_CREDITS),
                _action(ACTION_COPY_DIAGNOSTICS),
            ]),
        )

    if code == "BOT_BUDGET_EXCEEDED":
        return (
            pick_localized(
                "Bot 本轮消耗达到配置上限，任务在断点处停止，已完成部分保留。",
                "This Bot reached its configured usage limit for this round; the task stopped at the breakpoint and completed parts are preserved.",
                language,
            ),
            _cap([
                _action(ACTION_ADJUST_BUDGET, target="/admin"),
                _action(ACTION_RESUME),
                _action(ACTION_COPY_DIAGNOSTICS),
            ]),
        )

    if code == "TASK_TIMEOUT":
        return (
            pick_localized(
                "连续 300 秒没有任何进展事件，通常是网络或服务波动。",
                "No progress event arrived for 300 seconds, usually due to network or service fluctuations.",
                language,
            ),
            _cap([
                _action(ACTION_RETRY),
                _action(ACTION_RESUME),
                _action(ACTION_COPY_DIAGNOSTICS),
            ]),
        )

    if code == "SESSION_BUSY":
        return (
            pick_localized(
                "上一轮还在运行，本轮的请求没有开始执行。",
                "The previous round is still running, so this round did not start.",
                language,
            ),
            _cap([_action(ACTION_RETRY), _action(ACTION_COPY_DIAGNOSTICS)]),
        )

    # INTERNAL / ROUND_INTERRUPTED / 未知错误
    return (
        pick_localized(DEFAULT_HINT, DEFAULT_HINT_EN, language),
        _cap([
            _action(ACTION_RETRY),
            _action(ACTION_RESUME),
            _action(ACTION_COPY_DIAGNOSTICS),
        ]),
    )


def apply_guidance(
        event: ErrorEvent, *, bot_reason: str = "", language: str | None = None,
) -> ErrorEvent:
    """开关开启时为错误事件填充 hint/actions（不覆盖显式值）

    开关关闭或已填充时原样返回同一对象，调用方无需分支。

    Args:
        event: 事件对象
        bot_reason: 机器人原因
        language: 工作语言；缺省取当前执行上下文语言（无则中文）
    """
    if event is None or not is_failure_card_enabled():
        return event
    if event.hint and event.actions:
        return event
    resolved = language if language is not None else active_language()
    hint, actions = build_guidance(event.error_code, bot_reason=bot_reason, language=resolved)
    if not event.hint:
        event.hint = hint
    if not event.actions:
        event.actions = actions
    return event


def inbound_suggestion(
        error_code: str, *, language: str | None = None,
) -> Tuple[str, str]:
    """入站错误码 → (提示文案, suggested_action)；未知码走可重试兜底

    Args:
        error_code: 错误码
        language: 请求语言（`zh-CN` / `en-US` 等）；`None`、未登记语言或中文返回中文文案

    Returns:
        (按语言渲染的提示文案, 与语言无关的机器可读动作)
    """
    hint_cn, hint_en, suggested_action = _INBOUND_SUGGESTIONS.get(
        (error_code or "").strip().upper(), _INBOUND_DEFAULT,
    )
    return (
        pick_localized(hint_cn, hint_en, normalize_language_code(language)),
        suggested_action,
    )