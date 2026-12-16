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

"""U7 Bot 预算：token + 成本（单价换算）的执行期追踪与判定

边界与语义：
- 预算归属 = 会话（Bot 会话；群成员子任务记成员自身 Worker 子会话），
  不做跨会话聚合，沿用 U4/U6 已定的归属边界；
- 维度 = token 与成本。成本 = 输入/输出 token × 模型单价（每 1K token）；
  单价未配置（0）时只统计 token，并在用户文案中明确标注“成本未配置”；
- 单次（每轮用户消息）硬上限：命中后真实中断，并给出用户可见说明
  （已消耗 / 上限 / 停止位置 / 如何调整）；
- 会话软阈值：按会话累计消耗（Redis 跨轮基线 + 本轮增量）判定，
  只告警/metrics，不中断；
- observe / enforce 可配，默认 observe；enforce 复用 Q3 审批的
  `is_enforce_canary` 稳定分桶，按会话哈希取桶，跨副本/跨轮稳定；
- 全局默认来自 Settings，Bot 版本 `bot_versions.config.budget` 覆盖
  （Bot 覆盖 > 全局默认）。
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional, Tuple

from app.domain.ports.llm.usage import LLMUsageStats
from app.domain.bots.models.bot_runtime import BotBudgetConfig, BotRuntimeProfile
from app.domain.agents.tools.tool_approval import is_enforce_canary

logger = logging.getLogger(__name__)

# 会话累计消耗在 Redis 的保留时长（与终态任务保留天数解耦，按预算治理需要）
_SESSION_USAGE_TTL_SECONDS = 7 * 24 * 3600

_DIM_TOKENS = "tokens"
_DIM_COST = "cost"


@dataclass(frozen=True)
class BotBudgetLimits:
    """解析后的预算上限（0/0.0 表示该维度不限额）"""

    turn_tokens: int = 0
    turn_cost: float = 0.0
    session_tokens: int = 0
    session_cost: float = 0.0
    input_price_per_1k: float = 0.0
    output_price_per_1k: float = 0.0
    soft_ratio: float = 0.75
    mode: str = "observe"
    # 稳定分桶结果：mode=enforce 且本会话命中灰度才为 True
    enforce: bool = False

    @property
    def active(self) -> bool:
        """是否存在任何上限（无上限时不应构建追踪器）"""
        return bool(
            self.turn_tokens or self.turn_cost
            or self.session_tokens or self.session_cost
        )

    @property
    def cost_configured(self) -> bool:
        """是否配置了费用预算

        Returns:
            bool: 已配置返回 True
        """
        return self.input_price_per_1k > 0 or self.output_price_per_1k > 0


@dataclass(frozen=True)
class BotBudgetVerdict:
    """一次阈值命中结果（供 metrics/日志/用户文案使用）"""

    level: str  # soft / hard
    dimension: str  # tokens / cost
    used: float
    limit: float
    turn_tokens: int
    turn_cost: float
    session_tokens: int
    session_cost: int
    cost_configured: bool


def _positive_int(value: Optional[float]) -> int:
    try:
        amount = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return max(amount, 0)


def _positive_float(value: Optional[float]) -> float:
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return max(amount, 0.0)


def resolve_bot_budget_limits(
        bot_config: Optional[BotBudgetConfig],
        settings: Any,
        session_id: str,
) -> Optional[BotBudgetLimits]:
    """解析 Bot 预算上限

    Args:
        bot_config: Bot 版本配置
        settings: 进程配置
        session_id: 会话 ID
    """
    bot_config = bot_config or BotBudgetConfig()
    turn = bot_config.per_turn or {}
    session = bot_config.session or {}

    turn_tokens = (
        _positive_int(turn.get(_DIM_TOKENS))
        if _DIM_TOKENS in turn
        else _positive_int(getattr(settings, "bot_budget_turn_tokens", 0))
    )
    turn_cost = (
        _positive_float(turn.get(_DIM_COST))
        if _DIM_COST in turn
        else _positive_float(getattr(settings, "bot_budget_turn_cost", 0.0))
    )
    session_tokens = (
        _positive_int(session.get(_DIM_TOKENS))
        if _DIM_TOKENS in session
        else _positive_int(getattr(settings, "bot_budget_session_tokens", 0))
    )
    session_cost = (
        _positive_float(session.get(_DIM_COST))
        if _DIM_COST in session
        else _positive_float(getattr(settings, "bot_budget_session_cost", 0.0))
    )
    input_price = (
        _positive_float(bot_config.input_price_per_1k)
        if bot_config.input_price_per_1k is not None
        else _positive_float(
            getattr(settings, "bot_budget_input_price_per_1k", 0.0),
        )
    )
    output_price = (
        _positive_float(bot_config.output_price_per_1k)
        if bot_config.output_price_per_1k is not None
        else _positive_float(
            getattr(settings, "bot_budget_output_price_per_1k", 0.0),
        )
    )
    mode = (
        bot_config.mode
        if bot_config.mode != "inherit"
        else str(getattr(settings, "bot_budget_mode", "observe") or "observe")
    )
    if mode not in ("observe", "enforce"):
        mode = "observe"
    ratio = (
        bot_config.canary_percent
        if bot_config.canary_percent is not None
        else int(getattr(settings, "bot_budget_enforce_ratio", 0) or 0)
    )
    soft_ratio = _positive_float(
        getattr(settings, "bot_budget_soft_ratio", 0.75) or 0.75,
    )
    if soft_ratio <= 0 or soft_ratio >= 1:
        soft_ratio = 0.75

    limits = BotBudgetLimits(
        turn_tokens=turn_tokens,
        turn_cost=turn_cost,
        session_tokens=session_tokens,
        session_cost=session_cost,
        input_price_per_1k=input_price,
        output_price_per_1k=output_price,
        soft_ratio=soft_ratio,
        mode=mode,
        enforce=mode == "enforce" and is_enforce_canary(session_id, int(ratio)),
    )
    return limits if limits.active else None


class BotBudgetTracker:
    """会话级 Bot 预算追踪器（单实例只服务一个会话/一轮执行）

    状态分两层：
    - 本轮（turn）：硬上限判定，纯进程内，执行副本内确定；
    - 会话（session）：跨轮累计，启动时从 Redis 读取基线，之后增量写回；
      Redis 不可用时退化为仅本轮累计（软阈值只告警，不阻断执行）。
    """

    def __init__(
            self,
            limits: BotBudgetLimits,
            session_id: str,
            bot_name: str = "",
            redis_client: Any = None,
            bot_key: str = "",
    ) -> None:
        self._limits = limits
        self._session_id = session_id
        self._bot_name = bot_name or ""
        self._bot_key = bot_key or "unknown"
        self._redis = redis_client
        self._key = f"bot:budget:{session_id}"
        self._turn_tokens = 0
        self._turn_cost = 0.0
        self._session_tokens = 0
        self._session_cost = 0.0
        self._loaded = False
        self._soft_reported = False
        self._hard_reported = False
        # 持有写回任务的强引用，避免 fire-and-forget 任务被事件循环提前回收
        self._pending_writes: set = set()

    # ---- 只读属性 ----

    @property
    def limits(self) -> BotBudgetLimits:
        """返回预算上限配置"""
        return self._limits

    @property
    def bot_key(self) -> str:
        """指标聚合键（Bot slug；未知时 unknown）"""
        return self._bot_key

    @property
    def enforcing(self) -> bool:
        """本会话是否真正执行硬中断（mode=enforce 且命中稳定分桶）"""
        return bool(self._limits.enforce)

    @property
    def mode(self) -> str:
        """返回预算执行模式

        Returns:
            str: 执行模式
        """
        return self._limits.mode

    @property
    def turn_tokens(self) -> int:
        """返回单轮 token 上限

        Returns:
            int | None: 上限值
        """
        return self._turn_tokens

    @property
    def turn_cost(self) -> float:
        """返回单轮费用上限

        Returns:
            float | None: 上限值
        """
        return self._turn_cost

    @property
    def session_tokens(self) -> int:
        """返回会话 token 上限

        Returns:
            int | None: 上限值
        """
        return self._session_tokens

    @property
    def session_cost(self) -> float:
        """返回会话费用上限

        Returns:
            float | None: 上限值
        """
        return self._session_cost

    # ---- 会话累计：Redis 基线读写（失败静默降级） ----

    async def load_session_usage(self, timeout: float = 0.5) -> None:
        """读取会话累计用量

        Args:
            timeout: 读取超时秒数
        """
        if self._loaded:
            return
        self._loaded = True
        if self._redis is None:
            return
        try:
            values = await asyncio.wait_for(
                self._redis.hgetall(self._key), timeout=timeout,
            )
        except Exception as exc:
            logger.debug("Bot budget[%s] session baseline read failed (using 0 baseline): %s", self._session_id, exc)
            return
        if not values:
            return
        try:
            self._session_tokens = int(float(values.get(_DIM_TOKENS, 0) or 0))
            self._session_cost = float(values.get(_DIM_COST, 0) or 0)
        except (TypeError, ValueError) as exc:
            logger.debug("Bot budget[%s] session baseline parse failed (using 0 baseline): %s", self._session_id, exc)

    # ---- 用量累计（由 llm_usage_scope 的 sink 同步调用） ----

    def record_usage(self, stats: LLMUsageStats) -> None:
        """累计一次用量

        Args:
            stats: 用量统计
        """
        try:
            prompt = int(getattr(stats, "prompt_tokens", 0) or 0)
            completion = int(getattr(stats, "completion_tokens", 0) or 0)
            tokens = max(prompt, 0) + max(completion, 0)
            if tokens <= 0 and not self._limits.cost_configured:
                return
            cost = 0.0
            if self._limits.cost_configured:
                cost = (
                    max(prompt, 0) / 1000.0 * self._limits.input_price_per_1k
                    + max(completion, 0) / 1000.0 * self._limits.output_price_per_1k
                )
            self._turn_tokens += tokens
            self._turn_cost += cost
            self._session_tokens += tokens
            self._session_cost += cost
            from app.core.metrics import observe_bot_budget_consumed

            observe_bot_budget_consumed(self._bot_key, tokens, cost)
            self._persist_delta(tokens, cost)
        except Exception as exc:  # 用量统计绝不影响LLM主流程
            logger.debug("Bot budget[%s] usage recording failed (degraded, ignored): %s", self._session_id, exc)

    def _persist_delta(self, tokens: int, cost: float) -> None:
        """增量写回会话累计（fire-and-forget，失败静默）"""
        if self._redis is None or (tokens <= 0 and cost <= 0):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _write() -> None:
            try:
                await self._redis.hincrbyfloat(self._key, _DIM_TOKENS, tokens)
                if cost > 0:
                    await self._redis.hincrbyfloat(self._key, _DIM_COST, cost)
                await self._redis.expire(self._key, _SESSION_USAGE_TTL_SECONDS)
            except Exception as exc:
                logger.debug(
                    "Bot budget[%s] session usage write-back failed (degraded, ignored): %s",
                    self._session_id, exc,
                )

        task = loop.create_task(_write())
        self._pending_writes.add(task)
        task.add_done_callback(self._pending_writes.discard)

    # ---- 阈值判定 ----

    def hard_breach(self) -> Optional[BotBudgetVerdict]:
        """单次（本轮）硬上限命中；同一轮只报告一次"""
        if self._hard_reported:
            return None
        if self._limits.turn_tokens and self._turn_tokens >= self._limits.turn_tokens:
            self._hard_reported = True
            return self._verdict(
                "hard", _DIM_TOKENS, self._turn_tokens, self._limits.turn_tokens,
            )
        if self._limits.turn_cost and self._turn_cost >= self._limits.turn_cost:
            self._hard_reported = True
            return self._verdict(
                "hard", _DIM_COST, self._turn_cost, self._limits.turn_cost,
            )
        return None

    def soft_breach(self) -> Optional[BotBudgetVerdict]:
        """会话软阈值命中（会话累计 ≥ soft_ratio × 上限）；只告警一次"""
        if self._soft_reported:
            return None
        if self._limits.session_tokens:
            threshold = self._limits.session_tokens * self._limits.soft_ratio
            if self._session_tokens >= threshold:
                self._soft_reported = True
                return self._verdict(
                    "soft", _DIM_TOKENS, self._session_tokens,
                    self._limits.session_tokens,
                )
        if self._limits.session_cost:
            threshold = self._limits.session_cost * self._limits.soft_ratio
            if self._session_cost >= threshold:
                self._soft_reported = True
                return self._verdict(
                    "soft", _DIM_COST, self._session_cost,
                    self._limits.session_cost,
                )
        return None

    def _verdict(
            self, level: str, dimension: str, used: float, limit: float,
    ) -> BotBudgetVerdict:
        return BotBudgetVerdict(
            level=level,
            dimension=dimension,
            used=used,
            limit=limit,
            turn_tokens=self._turn_tokens,
            turn_cost=self._turn_cost,
            session_tokens=self._session_tokens,
            session_cost=self._session_cost,
            cost_configured=self._limits.cost_configured,
        )

    # ---- 用户可见文案 ----

    def build_notice(
            self, verdict: BotBudgetVerdict, step_no: int, step_desc: str,
    ) -> str:
        """构建预算硬阻断提示

        Args:
            verdict: 预算判定结果
            step_no: 步骤序号
            step_desc: 步骤描述

        Returns:
            str: 提示文案
        """
        used, limit = self._format_dimension(verdict)
        bot_part = f"Bot「{self._bot_name}」" if self._bot_name else "该 Bot"
        cost_part = (
            f"（成本约 {self._session_cost:.4f}，按模型单价估算）"
            if verdict.cost_configured
            else "（成本未配置：未设置模型单价，仅按 token 计量）"
        )
        position = (
            f"第 {step_no} 步「{step_desc}」之后" if step_no > 0 else "规划阶段"
        )
        return (
            f"[Bot 预算] 任务已停止：{bot_part}本次执行已消耗 {self._turn_tokens} "
            f"tokens{cost_part}，达到单次上限（{used} / {limit}）。\n"
            f"停止位置：{position}。\n"
            "如何调整：请管理员在 Bot 版本配置 budget.per_turn（token/成本）中"
            "调整上限（Bot 覆盖优先于全局默认），或缩短输入后重试。"
        )

    def build_soft_notice(self, verdict: BotBudgetVerdict) -> str:
        """构建预算软阈值提示

        Args:
            verdict: 预算判定结果

        Returns:
            str: 提示文案
        """
        used, limit = self._format_dimension(verdict)
        return (
            f"Bot[{self._bot_name or self._session_id}]会话累计消耗 {used}"
            f"（上限 {limit}，阈值 {self._limits.soft_ratio:.0%}）"
        )

    @staticmethod
    def _format_dimension(verdict: BotBudgetVerdict) -> Tuple[str, str]:
        if verdict.dimension == _DIM_COST:
            return f"{float(verdict.used):.4f}", f"{float(verdict.limit):.4f}"
        return f"{int(verdict.used)} tokens", f"{int(verdict.limit)} tokens"


def build_bot_budget_tracker(
        profile: Optional[BotRuntimeProfile],
        session_id: str,
        settings: Any,
        redis_client: Any = None,
) -> Optional[BotBudgetTracker]:
    """构建 Bot 预算追踪器

    Args:
        profile: Bot 配置快照
        session_id: 会话 ID
        settings: 进程配置
        redis_client: Redis 客户端
    """
    if profile is None or not bool(getattr(settings, "bot_budget_enabled", False)):
        return None
    limits = resolve_bot_budget_limits(profile.config.budget, settings, session_id)
    if limits is None:
        return None
    return BotBudgetTracker(
        limits=limits,
        session_id=session_id,
        bot_name=profile.bot_name,
        redis_client=redis_client,
        bot_key=profile.bot_slug,
    )
