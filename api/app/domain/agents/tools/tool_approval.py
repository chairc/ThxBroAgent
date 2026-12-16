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

"""Q3工具治理: 工具审批门禁(ask_first)与审计留痕

三档模式(agent_config.tool_approval_mode):
- off: 门禁不构建,行为与改造前字节级一致(默认)
- observe: write/dangerous工具照常执行,旁路审计留痕(灰度观测期)
- enforce: dangerous工具首次调用拦截并引导LLM走既有message_ask_user
  征求用户批准;用户批准后以相同参数重试自动放行(跨invoke经审计表
  共享状态,多副本安全);write工具仅审计不拦截

enforce灰度: Runner按会话稳定哈希分桶(ratio)+工具白名单(enforce_tools)
决定本会话是否真正enforce,未命中者降级observe;同一会话桶位稳定。

放行判定事实源: tool_audit_logs表最新一条(会话,工具,参数指纹)记录——
审批交互经ask_user暂停/恢复会话,agent实例跨invoke重建,内存态不可靠;
用户意图识别只认用户本条消息原话(Flow入口经set_user_utterance注入),
不扫描agent记忆中的role=user文本——该角色位混有运行时注入的任务指令
(EXECUTION_PROMPT/前序步骤摘要,含"严禁重复执行""用户侧已明确拒绝"等
系统措辞),曾导致用户批准被误判为拒绝。无用户原话时才回退记忆并过滤
注入消息;扫描顺序newest优先(最新意图覆盖历史),单条消息内拒绝优先。

异常语义(不静默放行写操作):
- observe: 审计写失败仅告警,不阻断(旁路留痕非门禁);
- enforce: 审计写失败/查询失败均fail-closed,返回"审批服务不可用"拦截结果,
  明确告知LLM与用户本次未执行、且不得重试;dangerous查询失败按无待批准
  记录处理,但同样返回不可用结果(而非可批准结果),防审计不可用时
  "批准也无法落库→重试死循环"。
"""
import fnmatch
import hashlib
import json
import logging
import re
from collections import OrderedDict
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.models.tool_audit import (
    DECISION_APPROVED_BY_USER,
    DECISION_DEGRADED,
    DECISION_DENIED,
    DECISION_EXECUTED,
    DECISION_INTERCEPTED,
    DECISION_OBSERVED,
    ToolAuditLog,
)
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.agents.tools.tool_effect import ToolEffect, classify_tool_effect

logger = logging.getLogger(__name__)

# 审批意图识别: 单条用户消息内先判拒绝(否定优先于肯定),再判批准。
# 拒绝模式只收"否定词+动作"相邻语境与显式否定表达,不收裸"不要"——
# 裸关键词会把"同意,但不要跳过备份"这类附带约束吞成拒绝,使批准永不生效。
# 系统注入指令(含"严禁/拒绝")由BaseAgent只取用户原话过滤,不进入本函数。
_APPROVAL_PATTERNS = (
    # 显式肯定: 同意/批准/允许/授权/放行(中英文)
    re.compile(r"同意|批准|允许|授权|放行|approve|approved|allow|allowed"),
    re.compile(r"确认(?:执行|操作|继续|该操作|本次操作)"),
    # 祈使式: "可以执行""继续执行""按原计划执行""执行吧"
    re.compile(r"(?:可以|继续|按原计划)(?:执行|操作|运行|继续)"),
    re.compile(r"执行吧|开始执行|去执行|就这么做|照做|proceed|go ahead"),
    re.compile(r"\b(?:yes|ok|okay)\b"),
)
_REFUSAL_PATTERNS = (
    # 显式否定: 不同意/不批准/不允许/不授权/未同意
    re.compile(r"不同意|不批准|不允许|不授权|不予批准|反对"),
    re.compile(r"(?:没|未|尚未)(?:有)?(?:同意|批准|允许|授权)"),
    re.compile(r"不能(?:执行|操作|运行|继续|调用)|不可以(?:执行|操作|运行|继续|调用)"),
    re.compile(r"拒绝"),
    # 禁止/严禁只在其后紧跟执行类动作时判拒绝,避免系统提示措辞误伤
    re.compile(r"禁止(?:执行|操作|运行|调用|继续)"),
    # 否定词+动作相邻(6字以内),覆盖"不要执行/别运行/无需继续/不用重试";
    # 不收"删除/修改"类动作——"不要修改其他文件"多是附带约束而非拒绝本次操作,
    # 此类歧义应落unknown继续引导,不能误判拒绝
    re.compile(
        r"(?:不要|别|无需|不用|不必|不需)[^。！？!?]{0,6}"
        r"(?:执行|运行|做|批准|同意|允许|继续|操作|调用|放行|重试)"
    ),
    re.compile(r"取消(?:该|本次|这个|刚才)?(?:操作|执行|任务|调用|请求)?|算了|放弃|中止|终止"),
    re.compile(r"\b(?:no|deny|refuse|reject|cancel|stop|abort|don'?t|do not)\b"),
)

# 参与意图识别的最近用户消息条数(覆盖wake/修正消息穿插场景;BaseAgent提取时引用)
APPROVAL_INTENT_TEXT_WINDOW = 3

# 参数摘要截断长度(审计人工排查够用即可)
_ARGS_SUMMARY_MAX_LEN = 500

# 内存决策缓存上限(FIFO,仅供ToolEvent附注查询)
_DECISION_CACHE_MAX = 128

# 意图判定结果
_INTENT_APPROVED = "approved"
_INTENT_REFUSED = "refused"
_INTENT_UNKNOWN = "unknown"


def build_call_digest(arguments: Dict[str, Any]) -> str:
    """构建工具调用的参数指纹

    Args:
        arguments: 工具调用参数

    Returns:
        str: 规范化参数的短哈希
    """
    canonical = json.dumps(arguments, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def is_enforce_canary(session_id: str, ratio: int) -> bool:
    """判断会话是否命中 enforce 灰度

    Args:
        session_id: 会话 ID
        ratio: 灰度比例 0-100

    Returns:
        bool: 命中返回 True
    """
    if ratio <= 0:
        return False
    if ratio >= 100:
        return True
    digest = hashlib.sha256((session_id or "").encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100 < ratio


def resolve_bot_approval_ratio(bot_approval: Any) -> int:
    """解析 Bot 审批灰度比例

    Args:
        bot_approval: Bot 审批配置

    Returns:
        int: 灰度比例 0-100
    """
    return int(getattr(bot_approval, "canary_percent", 100) or 0)


def detect_approval_intent(recent_user_texts: List[str]) -> str:
    """从最近用户消息(新→旧)识别审批意图,首条命中消息即返回

    扫描顺序: 新消息优先(最新意图覆盖历史)。单条消息内先判拒绝后判批准,
    使"不同意/不批准"等否定表达不被"同意/批准"子串吞掉;拒绝模式限定
    "否定词+执行类动作"相邻语境,"同意,但不要跳过备份"仍判批准。
    无任何命中返回unknown——调用方继续引导用户表态,绝不默认放行写操作。

    Args:
        recent_user_texts: 用户消息文本(新→旧);必须是用户原话,
            不得传入运行时注入的任务指令/系统提示(由调用方负责过滤)
    """
    for text in recent_user_texts:
        if not text:
            continue
        lowered = text.lower()
        if any(pattern.search(lowered) for pattern in _REFUSAL_PATTERNS):
            return _INTENT_REFUSED
        if any(pattern.search(lowered) for pattern in _APPROVAL_PATTERNS):
            return _INTENT_APPROVED
    return _INTENT_UNKNOWN


def _summarize_args(arguments: Dict[str, Any]) -> str:
    """参数摘要(截断JSON文本,审计人工排查用)"""
    try:
        return json.dumps(arguments, ensure_ascii=False, default=str)[:_ARGS_SUMMARY_MAX_LEN]
    except (TypeError, ValueError):
        return ""


class ToolApprovalGate:
    """工具审批门禁(会话级,由Runner在tool_approval_mode≠off时构建)"""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        session_id: str,
        user_id: str,
        mode: str,
        effect_overrides: Optional[Dict[str, str]] = None,
        enforce_tools: Optional[Iterable[str]] = None,
        bot_approval: Optional[Any] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._session_id = session_id
        self._user_id = user_id
        self._observe_only = mode != "enforce"  # observe语义(enforce才拦截)
        self._effect_overrides = dict(effect_overrides or {})
        # enforce工具白名单(空=所有dangerous);非白名单工具即使enforce也旁路审计
        self._enforce_tools = {str(name) for name in (enforce_tools or []) if str(name)}
        # U7 Bot 审批策略(None=未命中灰度/未配置,零行为变化)
        # 叠加顺序: Bot deny(不执行) → Bot ask(强制拦截) → Bot allow(回落全局)
        #          → 全局 Q3 门禁(observe/enforce)。deny 在前，审批不能绕过 deny。
        self._bot_approval = bot_approval
        self._bot_rules = list(getattr(bot_approval, "rules", []) or [])
        self._bot_default = getattr(bot_approval, "mode", "inherit")
        # 本invoke内已批准指纹缓存(跨invoke由审计表承担)
        self._approved_digests: set = set()
        # 决策缓存(指纹键→decision,供ToolEvent附注,FIFO限量)
        self._decisions: "OrderedDict[str, str]" = OrderedDict()

    def _bot_effect(self, tool_name: str) -> Optional[str]:
        """Bot 审批策略命中结果：deny / ask / allow / None(回落全局)

        deny 优先于一切：任意一条 deny 规则命中即否决，不受规则书写顺序
        影响（否则 allow 写在前面就能把后续 deny 静默吃掉）。其余情况按
        配置顺序首条命中；未命中时用 Bot 的 mode 兜底，mode=inherit
        表示不介入（完全交给全局门禁）。
        """
        if self._bot_approval is None:
            return None
        matched: Optional[str] = None
        for rule in self._bot_rules:
            pattern = getattr(rule, "match", "") or ""
            effect = getattr(rule, "effect", "") or ""
            if not pattern or not effect:
                continue
            if not fnmatch.fnmatchcase(tool_name, pattern):
                continue
            if effect == "deny":
                return "deny"
            if matched is None:
                matched = effect
        if matched is not None:
            return matched
        if self._bot_default in ("ask", "deny", "allow"):
            return self._bot_default
        return None

    async def check_and_audit(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        recent_user_texts: Optional[List[str]] = None,
    ) -> Tuple[bool, Optional[ToolResult]]:
        """调用前门禁检查+审计留痕

        Returns:
            (allowed, intercept_result): allowed=False时intercept_result为
            引导LLM征求用户批准的拦截结果(未执行原工具),调用方直接返回
        """
        effect = classify_tool_effect(tool_name, self._effect_overrides)
        digest = build_call_digest(arguments)
        bot_effect = self._bot_effect(tool_name)
        # 1) Bot deny 优先于一切：工具不执行、不进审批（deny 不可被审批绕过）
        if bot_effect == "deny":
            await self._audit(tool_name, effect, DECISION_DENIED, digest, arguments)
            return False, self._denied_result(tool_name)
        # 2) Bot ask 强制走审批，即使全局为 off/observe 或不在白名单
        bot_ask = bot_effect == "ask"
        # read直通零开销(无副作用不审计);Bot 显式 ask 的只读工具同样尊重
        if effect == ToolEffect.READ and not bot_ask:
            return True, None

        # 3) 全局 observe 且 Bot 未要求审批 → 旁路审计
        if self._observe_only and not bot_ask:
            await self._audit(tool_name, effect, DECISION_OBSERVED, digest, arguments)
            return True, None

        # enforce工具白名单: 未列入的工具本次仍按observe旁路,不拦截
        # (Bot ask 属于显式策略，优先于全局白名单)
        if self._enforce_tools and tool_name not in self._enforce_tools and not bot_ask:
            await self._audit(tool_name, effect, DECISION_OBSERVED, digest, arguments)
            return True, None

        if effect == ToolEffect.WRITE and not bot_ask:
            audited = await self._audit(
                tool_name, effect, DECISION_EXECUTED, digest, arguments,
            )
            if not audited:
                # 写操作不留痕即不放行(不静默放行写操作)
                return False, self._unavailable_result(tool_name)
            return True, None

        # dangerous(enforce): 已批准指纹直通(本invoke内重复调用)
        if digest in self._approved_digests:
            return True, None
        latest, query_ok = await self._query_latest(tool_name, digest)
        if not query_ok:
            # 状态不可查: 既无法判定已批准,也无法记录待批准 → 明确拦截并告知不可用
            return False, self._unavailable_result(tool_name)
        if latest is not None and latest.decision == DECISION_APPROVED_BY_USER:
            self._approved_digests.add(digest)
            return True, None
        if latest is not None and latest.decision == DECISION_INTERCEPTED:
            intent = detect_approval_intent(recent_user_texts or [])
            if intent == _INTENT_APPROVED:
                audited = await self._audit(
                    tool_name, effect, DECISION_APPROVED_BY_USER, digest, arguments,
                )
                if not audited:
                    return False, self._unavailable_result(tool_name)
                self._approved_digests.add(digest)
                return True, None
            if intent == _INTENT_REFUSED:
                # 拒绝留痕(写失败不影响拒绝判定: 本次仍拦截且不重试)
                await self._audit(tool_name, effect, DECISION_INTERCEPTED, digest, arguments)
                return False, self._refused_result(tool_name)
            return False, self._ambiguous_result(tool_name)
        # 首次拦截(无历史记录): 待批准状态必须可落库,否则用户批准也无法生效
        audited = await self._audit(
            tool_name, effect, DECISION_INTERCEPTED, digest, arguments,
        )
        if not audited:
            return False, self._unavailable_result(tool_name)
        return False, self._intercept_result(tool_name)

    def get_decision(self, tool_name: str, arguments: Dict[str, Any]) -> Optional[str]:
        """查询工具调用最近一次审批决策

        Args:
            tool_name: 工具名
            arguments: 工具调用参数

        Returns:
            str | None: 审批决策；无记录返回 None
        """
        return self._decisions.get(f"{tool_name}:{build_call_digest(arguments)}")

    async def _query_latest(self, tool_name: str, digest: str) -> Tuple[Optional[ToolAuditLog], bool]:
        """查询最新审计记录; 异常降级(None, False)由调用方fail-closed处理"""
        try:
            async with self._uow_factory() as uow:
                return await uow.tool_audit.get_latest(self._session_id, tool_name, digest), True
        except Exception as e:
            logger.warning(
                f"Session [{self._session_id}] approval status query failed (treated as unavailable and blocked): {e}"
            )
            return None, False

    async def _audit(
        self,
        tool_name: str,
        effect: ToolEffect,
        decision: str,
        digest: str,
        arguments: Dict[str, Any],
    ) -> bool:
        """审计留痕+指标埋点; 返回是否落库成功(enforce据此fail-closed)"""
        from app.core.metrics import observe_tool_approval
        observe_tool_approval(decision)
        self._cache_decision(tool_name, digest, decision)
        try:
            async with self._uow_factory() as uow:
                await uow.tool_audit.add(ToolAuditLog(
                    session_id=self._session_id,
                    user_id=self._user_id,
                    tool_name=tool_name,
                    effect=effect.value,
                    decision=decision,
                    args_digest=digest,
                    args_summary=_summarize_args(arguments),
                ))
            return True
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] tool [{tool_name}] audit write failed: {e}")
            if not self._observe_only:
                observe_tool_approval(DECISION_DEGRADED)
            return False

    def _cache_decision(self, tool_name: str, digest: str, decision: str) -> None:
        """决策缓存FIFO限量(仅附注查询,丢失无影响)"""
        key = f"{tool_name}:{digest}"
        self._decisions[key] = decision
        self._decisions.move_to_end(key)
        while len(self._decisions) > _DECISION_CACHE_MAX:
            self._decisions.popitem(last=False)

    # ---- 拦截引导文案(success=True避免污染连续失败熔断计数,正文显式声明未执行) ----

    @staticmethod
    def _denied_result(tool_name: str) -> ToolResult:
        """Bot 策略 deny：不执行、不进入审批，也不允许换工具绕过"""
        return ToolResult(success=True, message=pick_localized(
            f"[Bot 策略拦截] 工具({tool_name})已被该 Bot 的审批策略禁止调用，本次未执行。"
            "该拒绝不可通过审批放行，请勿重试或以其他工具绕过；"
            "如确需该能力，请向用户说明并建议管理员调整 Bot 版本审批配置。",
            f"[Bot policy block] Tool ({tool_name}) is forbidden by this Bot's approval policy "
            "and was not executed. This denial cannot be overridden by approval; do not retry or "
            "bypass it with other tools. If the capability is genuinely needed, explain this to the "
            "user and suggest that an administrator adjust the Bot version's approval settings.",
            active_language(),
        ))

    @staticmethod
    def _intercept_result(tool_name: str) -> ToolResult:
        return ToolResult(success=True, message=pick_localized(
            f"[审批拦截] 该操作属高危工具({tool_name}),已被安全策略拦截,本次未执行。"
            "请立即使用 message_ask_user 向用户说明:①将执行的具体操作与关键参数 ②可能的影响,"
            "并明确请求批准。用户明确批准(回复包含\"同意/批准/允许\")后,"
            "以完全相同的参数重新发起本工具调用,系统将自动放行;"
            "用户拒绝或未答复时严禁重试,应按用户意愿调整方案。",
            f"[Approval blocked] This is a high-risk tool ({tool_name}) and was blocked by the "
            "security policy; it was not executed. Immediately use message_ask_user to explain "
            "(1) the exact operation and key parameters and (2) the possible impact, and explicitly "
            "request approval. After the user explicitly approves (reply contains "
            "\"agree/approve/allow\"), call this tool again with exactly the same arguments and the "
            "system will let it through. If the user refuses or does not answer, do not retry; "
            "adjust the plan to the user's wishes.",
            active_language(),
        ))

    @staticmethod
    def _refused_result(tool_name: str) -> ToolResult:
        return ToolResult(success=True, message=pick_localized(
            f"[审批拦截] 用户已明确拒绝该高危操作({tool_name}),本次未执行。"
            "严禁再次以相同或变体参数发起本调用;请向用户确认替代方案或调整任务计划。",
            f"[Approval blocked] The user explicitly refused this high-risk operation ({tool_name}); "
            "it was not executed. Do not call it again with the same or variant arguments; confirm an "
            "alternative with the user or adjust the task plan.",
            active_language(),
        ))

    @staticmethod
    def _ambiguous_result(tool_name: str) -> ToolResult:
        return ToolResult(success=True, message=pick_localized(
            f"[审批拦截] 未在用户最新回复中检测到对本次高危操作({tool_name})的明确批准"
            "(需包含\"同意/批准/允许\")。请再次使用 message_ask_user 明确请求用户批准本操作;"
            "用户明确同意后以完全相同的参数重试。",
            f"[Approval blocked] No explicit approval for this high-risk operation ({tool_name}) was "
            "found in the user's latest reply (it must contain \"agree/approve/allow\"). Use "
            "message_ask_user again to explicitly request approval; after the user agrees, retry with "
            "exactly the same arguments.",
            active_language(),
        ))

    @staticmethod
    def _unavailable_result(tool_name: str) -> ToolResult:
        """审批服务不可用: fail-closed明确拦截,禁止重试(不静默放行)"""
        return ToolResult(success=True, message=pick_localized(
            f"[审批拦截] 工具({tool_name})的审批服务暂时不可用,本次操作未执行。"
            "严禁重试或改用其他工具绕过审批;请使用 message_ask_user 告知用户"
            "系统审批服务异常、本次操作已安全拦截,待服务恢复后再继续。",
            f"[Approval blocked] The approval service for tool ({tool_name}) is temporarily "
            "unavailable; this operation was not executed. Do not retry or bypass approval with other "
            "tools. Use message_ask_user to tell the user that the approval service is failing, this "
            "operation was safely blocked, and work can continue once the service recovers.",
            active_language(),
        ))
