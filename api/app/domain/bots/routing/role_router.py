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

"""S3 群任务角色路由: 把子任务按"岗位(role)"分配给同一群体内的远端 Bot。

设计定位:
- 群任务里主 Bot 是 Coordinator, 其余 Bot 以 Worker 形态参与; 子任务既可落到
  本地 Worker 会话, 也可路由给远端 Bot(A2A)执行。路由只做"选谁", 不做执行。
- 路由输入是 agent card(A2A 已拉取的真实身份: name/description/skills),
  不新增绑定表; 群成员 = 当前用户启用的 A2A 服务 ∩ 出站鉴权已配置(未鉴权
  的 Bot 不参与路由, 与委派阶段的硬拦截保持同一口径)。
- 匹配规则确定性优先: 显式 role 精确命中 > 指令中出现的 Bot 名称 > 指令中
  出现的岗位词; 全不命中返回 None 由调用方回落本地 Worker(不猜、不随机)。
"""
import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

logger = logging.getLogger(__name__)

# 指令文本命中权重: Bot 名称比岗位词更具体, 同名冲突时优先按名称选
_NAME_HIT_WEIGHT = 3
_ROLE_HIT_WEIGHT = 2


def _normalize_roles(raw: Any) -> Tuple[str, ...]:
    """归一岗位词集合(去空/去重/小写, 保留声明顺序)"""
    if not isinstance(raw, Iterable) or isinstance(raw, (str, bytes, dict)):
        return ()
    roles: List[str] = []
    seen = set()
    for item in raw:
        role = str(item or "").strip().lower()
        if not role or role in seen:
            continue
        seen.add(role)
        roles.append(role)
    return tuple(roles)


@dataclass(frozen=True)
class BotProfile:
    """群任务成员画像(来源: A2A agent card)"""
    agent_id: str
    name: str = ""
    description: str = ""
    roles: Tuple[str, ...] = ()

    @classmethod
    def from_agent_card(cls, agent_id: str, card: Dict[str, Any]) -> "BotProfile":
        """从 Agent Card 构建角色路由项

        Args:
            agent_id: Agent ID
            card: Agent Card
        """
        raw_roles: List[Any] = list(card.get("roles") or [])
        if not raw_roles:
            for skill in card.get("skills") or []:
                if not isinstance(skill, dict):
                    continue
                raw_roles.extend(skill.get("tags") or [])
                if skill.get("name"):
                    raw_roles.append(skill["name"])
        return cls(
            agent_id=agent_id,
            name=str(card.get("name") or agent_id),
            description=str(card.get("description") or ""),
            roles=_normalize_roles(raw_roles),
        )


class BotRoleRouter:
    """群任务成员路由器(无状态, 每次按当时成员快照构建)

    Args:
        profiles: 可参与路由的成员画像(已剔除停用/未鉴权 Bot)
    """

    def __init__(self, profiles: Iterable[BotProfile]) -> None:
        # 按 agent_id 排序, 保证同分冲突时选择结果稳定(不依赖字典/配置顺序)
        self._profiles: List[BotProfile] = sorted(profiles, key=lambda p: p.agent_id)

    @classmethod
    def from_agent_cards(
            cls,
            agent_cards: Optional[Dict[str, Any]],
            is_blocked: Optional[Callable[[str], bool]] = None,
    ) -> "BotRoleRouter":
        """从 A2A agent cards 构建路由器

        Args:
            agent_cards: {agent_id: card}; 缺失/非 dict 项跳过
            is_blocked: 委派前置判定(未鉴权/停用返回 True), 命中即排除该 Bot
        """
        profiles: List[BotProfile] = []
        for agent_id, card in (agent_cards or {}).items():
            if not isinstance(card, dict) or card.get("enabled") is False:
                continue
            if is_blocked is not None and is_blocked(agent_id):
                continue
            profiles.append(BotProfile.from_agent_card(agent_id, card))
        return cls(profiles)

    @property
    def profiles(self) -> List[BotProfile]:
        """当前参与路由的成员快照"""
        return list(self._profiles)

    def route(self, instruction: str, role: Optional[str] = None) -> Optional[str]:
        """为一条子任务选择执行 Bot

        Args:
            instruction: 子任务指令(完整自包含)
            role: 调用方显式指定的岗位(可选, 优先级最高)

        Returns:
            命中的 agent_id; 无成员/无命中返回 None(调用方回落本地 Worker)
        """
        if not self._profiles:
            return None
        text = (instruction or "").strip().lower()
        explicit = (role or "").strip().lower()
        if explicit:
            return self._route_by_role(explicit, text)
        return self._route_by_instruction(text)

    def _route_by_role(self, role: str, text: str) -> Optional[str]:
        """显式岗位路由: 岗位词精确命中, 未命中时允许把 role 当作 Bot 名称"""
        candidates = [p for p in self._profiles if role in p.roles]
        if not candidates:
            candidates = [p for p in self._profiles if p.name.lower() == role]
        if not candidates:
            return None
        return self._pick(candidates, text)

    def _route_by_instruction(self, text: str) -> Optional[str]:
        """指令文本路由: 名称命中 > 岗位词命中, 全不命中返回 None"""
        if not text:
            return None
        best: Optional[BotProfile] = None
        best_score = 0
        for profile in self._profiles:
            score = self._score(profile, text)
            # 严格大于才替换: 同分时保留 agent_id 更小者(确定性)
            if score > best_score:
                best, best_score = profile, score
        return best.agent_id if best is not None else None

    @staticmethod
    def _score(profile: BotProfile, text: str) -> int:
        """成员与指令的匹配分(Bot 名称/岗位词在指令中出现即加分)"""
        score = 0
        name = profile.name.strip().lower()
        if name and name != profile.agent_id.lower() and name in text:
            score += _NAME_HIT_WEIGHT
        if any(role in text for role in profile.roles):
            score += _ROLE_HIT_WEIGHT
        return score

    def _pick(self, candidates: List[BotProfile], text: str) -> str:
        """同岗位多成员时按指令名称命中优先, 仍同分取 agent_id 最小者"""
        ranked = sorted(
            candidates,
            key=lambda p: (-self._score(p, text), p.agent_id),
        )
        if len(ranked) > 1:
            logger.info(
                f"Group task matched {len(ranked)} bots for role, selecting deterministically by name/ID: "
                f"{[p.agent_id for p in ranked]}"
            )
        return ranked[0].agent_id
