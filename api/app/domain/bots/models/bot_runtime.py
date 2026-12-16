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

"""Bot 运行时配置契约（U2）

`bot_versions.config` 是不可变版本快照中的执行配置。本模块只做：
- 解析与校验（缺失字段使用默认值，未知字段直接拒绝，避免拼写错误静默生效）；
- 解析优先级：Bot 版本显式值 > 部署 AgentConfig > 系统默认；
- `bot_id` 由运行时注入，客户端配置中的同名字段被强制覆盖。

预算与审批的“执行期”扣减/分桶在 U7 落地；U2 只保证配置被完整解析、
版本被固定、模型/提示词/工具/技能/记忆域在会话执行时生效。
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.domain.app_config.models.app_config import AgentConfig
from app.domain.bots.models.bot import BotDescriptor, BotVersionSnapshot

_STRICT = ConfigDict(extra="forbid")


class BotModelConfig(BaseModel):
    """模型覆盖（空 name 表示沿用部署模型）"""

    model_config = _STRICT

    name: str = Field(default="", max_length=128)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    max_output_tokens: Optional[int] = Field(default=None, ge=1, le=100000)


class BotToolPolicy(BaseModel):
    """工具策略：allow 非空时仅放行白名单；deny 始终优先"""

    model_config = _STRICT

    allow: List[str] = Field(default_factory=list, max_length=200)
    deny: List[str] = Field(default_factory=list, max_length=200)
    # read_only/write 仅做契约校验；效果级拦截在 U7 与审批规则统一落地
    max_effect: Optional[Literal["read_only", "write"]] = None

    def allows(self, tool_name: str) -> bool:
        """判断工具是否被允许

        Args:
            tool_name: 工具名

        Returns:
            bool: 允许返回 True
        """
        if not tool_name:
            return False
        if any(fnmatch.fnmatchcase(tool_name, pattern) for pattern in self.deny):
            return False
        if self.allow:
            return any(
                fnmatch.fnmatchcase(tool_name, pattern) for pattern in self.allow
            )
        return True


class BotMemoryConfig(BaseModel):
    """记忆域：isolated 时按 (bot_id, user_id) 分片复用 user_memories"""

    model_config = _STRICT

    scope: Literal["shared", "isolated"] = "isolated"
    # 设计契约保留字段：运行时强制使用真实 bot_id，配置值不生效
    bot_id: Optional[str] = Field(default=None, max_length=36)
    write_categories: List[str] = Field(default_factory=list, max_length=20)
    read_shared: bool = True


class BotBudgetConfig(BaseModel):
    """预算契约（U7 执行：token + 成本；Bot 覆盖 > 全局默认）

    - `per_turn`: 单次（每轮用户消息）硬上限，命中即真实中断；
    - `session`: 会话累计软阈值，只告警不中断；
    - 维度键仅允许 "tokens"（token 数）与 "cost"（成本，按模型单价换算）；
    - `mode=inherit` 沿用全局 observe/enforce；`canary_percent` 覆盖全局灰度比例，
      沿用 Q3 审批的稳定分桶；
    - 单价未配置（None/0）时只统计 token，用户文案明确标注“成本未配置”。
    """

    model_config = _STRICT

    session: Dict[str, float] = Field(default_factory=dict)
    per_turn: Dict[str, float] = Field(default_factory=dict)
    on_exceed: Literal["stop"] = "stop"
    mode: Literal["inherit", "observe", "enforce"] = "inherit"
    canary_percent: Optional[int] = Field(default=None, ge=0, le=100)
    input_price_per_1k: Optional[float] = Field(default=None, ge=0.0)
    output_price_per_1k: Optional[float] = Field(default=None, ge=0.0)

    @field_validator("session", "per_turn")
    @classmethod
    def _non_negative(cls, value: Dict[str, float]) -> Dict[str, float]:
        allowed = {"tokens", "cost"}
        for key, amount in value.items():
            if not key or amount < 0:
                raise ValueError("预算项必须为非负数值且名称非空")
            if key not in allowed:
                raise ValueError(
                    f"未知预算维度[{key}]，仅支持 tokens / cost"
                )
        return value


class BotApprovalRule(BaseModel):
    """Bot 审批规则（U7 执行；U2 仅校验契约）"""

    model_config = _STRICT

    match: str = Field(..., min_length=1, max_length=128)
    effect: Literal["allow", "ask", "deny"]


class BotApprovalConfig(BaseModel):
    """审批策略（U7 生效）

    Bot 审批是显式策略：默认全量生效（canary_percent=100）。
    canary_percent<100 仅用于灰度放量，不再继承全局审批灰度比例——
    否则全局灰度关闭时（默认0）Bot 显式配置的 ask/deny 会被静默跳过。
    """

    model_config = _STRICT

    mode: Literal["inherit", "ask", "deny", "allow"] = "inherit"
    rules: List[BotApprovalRule] = Field(default_factory=list, max_length=100)
    canary_percent: int = Field(default=100, ge=0, le=100)


class BotLimitsConfig(BaseModel):
    """运行限制"""

    model_config = _STRICT

    max_iterations: Optional[int] = Field(default=None, ge=1, lt=1000)
    max_members: int = Field(default=1, ge=1, le=16)


class BotRuntimeConfig(BaseModel):
    """`bot_versions.config` 的完整结构"""

    model_config = _STRICT

    model: BotModelConfig = Field(default_factory=BotModelConfig)
    system_prompt: str = Field(default="", max_length=20000)
    tool_policy: BotToolPolicy = Field(default_factory=BotToolPolicy)
    skill_ids: List[str] = Field(default_factory=list, max_length=50)
    memory: BotMemoryConfig = Field(default_factory=BotMemoryConfig)
    budget: BotBudgetConfig = Field(default_factory=BotBudgetConfig)
    approval: BotApprovalConfig = Field(default_factory=BotApprovalConfig)
    limits: BotLimitsConfig = Field(default_factory=BotLimitsConfig)

    @field_validator("skill_ids")
    @classmethod
    def _clean_skill_ids(cls, value: List[str]) -> List[str]:
        cleaned: List[str] = []
        for item in value:
            id_value = (item or "").strip()
            if not id_value:
                raise ValueError("skill_ids 不能包含空值")
            if len(id_value) > 128:
                raise ValueError("skill_id 长度不能超过 128")
            if id_value not in cleaned:
                cleaned.append(id_value)
        return cleaned


def parse_bot_runtime_config(raw: Optional[Dict[str, Any]]) -> BotRuntimeConfig:
    """解析 Bot 运行时配置

    Args:
        raw: 原始配置
    """
    try:
        return BotRuntimeConfig.model_validate(raw or {})
    except ValidationError as exc:
        raise ValueError(f"Bot 版本配置非法: {exc}") from exc


@dataclass(frozen=True)
class BotRuntimeProfile:
    """会话固定版本解析后的运行画像"""

    bot_id: str
    bot_slug: str
    bot_name: str
    version_id: str
    version_no: int
    config: BotRuntimeConfig
    bot_avatar_url: Optional[str] = None

    @classmethod
    def from_records(
            cls,
            bot: BotDescriptor,
            version: BotVersionSnapshot,
    ) -> "BotRuntimeProfile":
        """从 Bot 与版本记录构建运行时配置

        Args:
            bot: Bot 记录
            version: 版本记录
        """
        return cls(
            bot_id=bot.id,
            bot_slug=bot.slug,
            bot_name=bot.name,
            version_id=version.id,
            version_no=version.version_no,
            config=parse_bot_runtime_config(version.config),
            bot_avatar_url=bot.avatar_url,
        )

    @property
    def model_name(self) -> str:
        """Bot 覆盖模型名；空表示沿用部署模型"""
        return self.config.model.name.strip()

    @property
    def tool_policy(self) -> BotToolPolicy:
        """返回运行时工具策略"""
        return self.config.tool_policy

    @property
    def skill_ids(self) -> List[str]:
        """返回启用的技能 ID 列表

        Returns:
            list: 技能 ID 列表
        """
        return list(self.config.skill_ids)

    def apply_agent_config(self, base: AgentConfig) -> AgentConfig:
        """把运行时配置叠加到 Agent 配置

        Args:
            base: 基础 Agent 配置
        """
        updates: Dict[str, Any] = {
            "memory_scope": self.config.memory.scope,
            # bot_id 由运行时注入，禁止来自版本配置或客户端
            "bot_id": self.bot_id,
        }
        if self.config.limits.max_iterations is not None:
            updates["max_iterations"] = self.config.limits.max_iterations
        return base.model_copy(update=updates)

    def persona_block(self) -> str:
        """构造注入 Planner/ReAct 系统提示的固定人设块"""
        prompt = self.config.system_prompt.strip()
        if not prompt:
            return ""
        return (
            "<bot_identity>\n"
            f"你是 Bot「{self.bot_name}」({self.bot_slug})。"
            "以下为该 Bot 的固定人设与工作约定：优先级高于通用风格建议，"
            "但低于安全策略与工具审批规则。\n"
            f"{prompt}\n"
            "</bot_identity>"
        )
