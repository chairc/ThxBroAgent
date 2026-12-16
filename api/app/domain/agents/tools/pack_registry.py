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

"""S3插件描述符与工具包注册表(注册层元数据,工具协议与执行器零改动)

设计要点(演进方案S3第二支柱,尊重既定收口决议):
- 描述符只增元数据: 名称/版本/适用环境/包级效果声明,不进入工具调用路径
  (架构守卫见测试: 注册前后get_tools()/has_tool()输出字节级一致)
- 工具清单静态派生: 类级@tool装饰器自省(inspect.getmembers(cls, isfunction)),
  零实例依赖零漂移——与BaseTool.get_tools()同源,新增工具自动进入清单
- effect联动校验: 逐工具以classify_tool_effect(审批分级唯一权威源)核定等级,
  "声明只读但含高危"的包标记effect_warnings(管理端可视化警示,方案风险缓解项)
- 动态清单包(mcp): 工具schema运行时从MCP服务器发现,静态清单仅标注不枚举
- 为后续技能市场/第三方工具包接入铺路(描述符+审计白名单deny-by-default模式)
"""
import inspect
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ConfigDict

from app.domain.agents.tools.loading_mode import (
    MODE_FULL,
    MODE_GROUP,
    ToolLoadingConfig,
    load_tool_loading_config,
)

from app.domain.agents.tools.a2a import A2ATool
from app.domain.agents.tools.base import BaseTool
from app.domain.agents.tools.browser import BrowserTool
from app.domain.agents.tools.drive import DriveTool
from app.domain.agents.tools.file import FileTool
from app.domain.agents.tools.knowledge import KnowledgeTool
from app.domain.agents.tools.local_shell import LocalShellTool
from app.domain.agents.tools.mcp import MCPTool
from app.domain.agents.tools.message import MessageTool
from app.domain.agents.tools.result_recall import ResultRecallTool
from app.domain.agents.tools.search import SearchTool
from app.domain.agents.tools.session_recall import SessionRecallTool
from app.domain.agents.tools.shell import ShellTool
from app.domain.agents.tools.skill import SkillTool
from app.domain.agents.tools.skill_authoring import SkillAuthoringTool
from app.domain.agents.tools.task_callback import TaskCallbackTool
from app.domain.agents.tools.tool_effect import ToolEffect, classify_tool_effect
from app.domain.agents.tools.user_memory import UserMemoryTool
from app.domain.agents.tools.worker_delegate import WorkerDelegateTool


class ToolPackEnvironment(str, Enum):
    """工具包适用环境(工具级路由元数据: local_*系=用户本机, 云端=沙箱)"""
    LOCAL = "local"
    CLOUD = "cloud"
    BOTH = "both"


# 效果等级严重度序(联动校验用: 声明低于实际最高等级即告警)
_EFFECT_RANK = {
    ToolEffect.READ: 0,
    ToolEffect.WRITE: 1,
    ToolEffect.DANGEROUS: 2,
}


class ToolManifestItem(BaseModel):
    """包内单个工具的清单条目(名称/描述/审批分级)"""
    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str
    description: str
    effect: ToolEffect  # 审批分级权威值(classify_tool_effect核定)


class ToolPackDescriptor(BaseModel):
    """工具包描述符(注册层元数据,管理端可视化与技能市场铺路)"""
    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str                          # 包名(=BaseTool.name约定,注册键)
    display_name: str                  # 管理端展示名
    description: str                   # 包职责描述
    version: str                       # 包版本
    environment: ToolPackEnvironment   # 适用环境
    declared_effect: ToolEffect        # 包级效果声明(主等级,展示用)
    optional: bool = False             # True=按需注入(条件注册,非全量装配)
    dynamic_manifest: bool = False     # True=工具清单运行时发现(如MCP)
    tool_class: Optional[Type[BaseTool]] = None  # 绑定工具族类(静态派生清单)

    def tool_manifest(self) -> List[ToolManifestItem]:
        """静态派生包内工具清单(类级@tool装饰器自省,零实例依赖)"""
        if self.dynamic_manifest or self.tool_class is None:
            return []
        manifest = []
        for _, func in inspect.getmembers(self.tool_class, inspect.isfunction):
            schema = getattr(func, "_tool_schema", None)
            if not schema:
                continue
            fn = schema["function"]
            manifest.append(ToolManifestItem(
                name=fn["name"],
                description=fn["description"],
                effect=classify_tool_effect(fn["name"]),
            ))
        return manifest

    def effect_warnings(self) -> List[str]:
        """效果声明联动校验: 实际分级高于包声明的工具名列表

        语义: 声明只读/常规写的包内含高危工具(如browser包的console_exec),
        提示管理端该包并非纯声明等级——审批拦截始终以classify_tool_effect
        为准,声明滞后不影响拦截行为,仅作可视化警示。
        """
        declared_rank = _EFFECT_RANK.get(self.declared_effect, 1)
        return [
            item.name for item in self.tool_manifest()
            if _EFFECT_RANK.get(item.effect, 1) > declared_rank
        ]


# ==================== 静态描述符清单(唯一权威源) ====================
# 顺序无关装配(装配顺序由Flow注册顺序决定),此处按核心→按需注入分组
TOOL_PACKS: List[ToolPackDescriptor] = [
    ToolPackDescriptor(
        name="file", display_name="文件操作", version="1.0.0",
        description="沙箱工作区文件读写/检索/查看,交付物生成核心链路",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.WRITE,
        tool_class=FileTool,
    ),
    ToolPackDescriptor(
        name="shell", display_name="沙箱终端", version="1.0.0",
        description="云端沙箱命令执行(含异步任务与后台进程管理),代码生成与数据处理主力",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.DANGEROUS,
        tool_class=ShellTool,
    ),
    ToolPackDescriptor(
        name="browser", display_name="浏览器", version="1.0.0",
        description="云端浏览器网页浏览/交互/截图与网络请求查看",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.READ,
        tool_class=BrowserTool,
    ),
    ToolPackDescriptor(
        name="search", display_name="网络检索", version="1.0.0",
        description="原生WebSearch网络检索(缓存/预算受控),信息获取首选通道",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.READ,
        tool_class=SearchTool,
    ),
    ToolPackDescriptor(
        name="message", display_name="消息交互", version="1.0.0",
        description="向用户提问与主动通知(交付红线: 交付物齐备时严禁反问)",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.READ,
        tool_class=MessageTool,
    ),
    ToolPackDescriptor(
        name="mcp", display_name="MCP 工具", version="1.0.0",
        description="MCP协议外部工具族(工具清单运行时从已配置MCP服务器发现)",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.WRITE,
        dynamic_manifest=True,
        tool_class=MCPTool,
    ),
    ToolPackDescriptor(
        name="a2a", display_name="A2A 智能体", version="1.0.0",
        description="A2A协议远端智能体调用/能力卡片查看/多智能体并行委派",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.WRITE,
        tool_class=A2ATool,
    ),
    ToolPackDescriptor(
        name="skill", display_name="技能", version="1.0.0",
        description="技能列表/匹配/指南查看(系统与个人技能统一入口)",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.READ,
        tool_class=SkillTool,
    ),
    ToolPackDescriptor(
        name="task_callback", display_name="后台任务", version="1.0.0",
        description="异步后台任务等待(task_wait)/取消,支撑E3挂起-唤醒链路",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.READ,
        tool_class=TaskCallbackTool,
    ),
    # ---- 按需注入包(optional=True,条件注册,非全量装配) ----
    ToolPackDescriptor(
        name="knowledge", display_name="知识库", version="1.0.0",
        description="知识库检索(用户有启用库时注入)",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.READ,
        optional=True,
        tool_class=KnowledgeTool,
    ),
    ToolPackDescriptor(
        name="session_recall", display_name="跨会话召回", version="1.0.0",
        description="用户属主历史会话语义检索(L3,恒为本人会话隔离)",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.READ,
        optional=True,
        tool_class=SessionRecallTool,
    ),
    ToolPackDescriptor(
        name="drive", display_name="文件库", version="1.0.0",
        description="文件库列表/检索/读取/新建/修改(修改需用户会话级授权)",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.WRITE,
        optional=True,
        tool_class=DriveTool,
    ),
    ToolPackDescriptor(
        name="local_shell", display_name="本机执行", version="1.0.0",
        description="用户本机命令执行/文件读写/应用打开(桌面连接器在线时注入)",
        environment=ToolPackEnvironment.LOCAL, declared_effect=ToolEffect.DANGEROUS,
        optional=True,
        tool_class=LocalShellTool,
    ),
    ToolPackDescriptor(
        name="user_memory", display_name="长期记忆", version="1.0.0",
        description="用户长期记忆保存与检索(L2记忆闭环)",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.WRITE,
        optional=True,
        tool_class=UserMemoryTool,
    ),
    ToolPackDescriptor(
        name="skill_authoring", display_name="技能沉淀", version="1.0.0",
        description="个人技能保存与指南管理(同名优先)",
        environment=ToolPackEnvironment.BOTH, declared_effect=ToolEffect.WRITE,
        optional=True,
        tool_class=SkillAuthoringTool,
    ),
    ToolPackDescriptor(
        name="worker", display_name="Worker 委派", version="1.0.0",
        description="S1 Coordinator-Worker子任务并行委派(concurrency>0时注入)",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.WRITE,
        optional=True,
        tool_class=WorkerDelegateTool,
    ),
    ToolPackDescriptor(
        name="result_recall", display_name="句柄召回", version="1.0.0",
        description="E4超长工具结果句柄化召回(溢出登记处注入时启用)",
        environment=ToolPackEnvironment.CLOUD, declared_effect=ToolEffect.READ,
        optional=True,
        tool_class=ResultRecallTool,
    ),
]

# 包名→描述符索引(注册与查询O(1))
TOOL_PACK_INDEX: Dict[str, ToolPackDescriptor] = {p.name: p for p in TOOL_PACKS}

logger = logging.getLogger(__name__)


# ==================== U7 工具加载模式（默认 full） ====================

@dataclass(frozen=True)
class ToolLoadingSnapshot:
    """一次装配的加载视图（只读观测，不参与工具执行）"""

    mode: str
    requested_groups: Tuple[str, ...]
    loaded_packs: Dict[str, int]
    total_tools: int
    degraded_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """把加载快照转换为字典

        Returns:
            dict: 快照字典
        """
        return {
            "mode": self.mode,
            "requested_groups": list(self.requested_groups),
            "loaded_packs": dict(self.loaded_packs),
            "total_tools": self.total_tools,
            "degraded_reason": self.degraded_reason,
        }


# 进程内最近一次真实装配快照（管理端可观测；多副本各看各的，不跨进程聚合）
_LATEST_LOADING_SNAPSHOT: Optional[ToolLoadingSnapshot] = None


def get_latest_tool_loading_snapshot() -> Optional[ToolLoadingSnapshot]:
    """最近一次真实装配快照（未运行过任务时为 None）"""
    return _LATEST_LOADING_SNAPSHOT


def describe_tool_loading(
        config: Optional[ToolLoadingConfig] = None,
) -> ToolLoadingSnapshot:
    """按配置静态推导工具加载视图

    Args:
        config: 加载配置；None 表示读取当前配置

    Returns:
        ToolLoadingSnapshot: 静态加载视图
    """
    if config is None:
        config = load_tool_loading_config()

    all_packs = {p.name: len(p.tool_manifest()) for p in TOOL_PACKS}
    degraded = config.warning or None
    packs = all_packs
    if config.mode == MODE_GROUP:
        if not config.groups:
            degraded = degraded or "no_groups_configured"
        else:
            allowed = set(config.groups)
            filtered = {name: count for name, count in all_packs.items() if name in allowed}
            unknown = [g for g in config.groups if g not in all_packs]
            if filtered:
                packs = filtered
                if unknown:
                    degraded = degraded or ("unknown_groups:" + ",".join(unknown))
            else:
                degraded = "empty_toolset_fallback_full"

    return ToolLoadingSnapshot(
        mode=config.mode,
        requested_groups=config.groups,
        loaded_packs=dict(packs),
        total_tools=sum(packs.values()),
        degraded_reason=degraded,
    )


class ToolPackRegistry:
    """Flow装配用工具包注册表(描述符+实例绑定,注册顺序=工具装配顺序)

    行为零变化契约: registry.tools与原手工列表逐项等价(顺序一致),
    注册动作不触碰工具实例的任何方法/schema(架构守卫测试覆盖)。
    """

    def __init__(self) -> None:
        self._packs: List[Tuple[ToolPackDescriptor, BaseTool]] = []

    def register(self, pack_name: str, tool_instance: BaseTool) -> None:
        """按包名注册工具实例

        Args:
            pack_name: 工具包名
            tool_instance: 工具实例
        """
        descriptor = TOOL_PACK_INDEX.get(pack_name)
        if descriptor is None:
            raise ValueError(f"未注册的工具包描述符: {pack_name}")
        self._packs.append((descriptor, tool_instance))

    @property
    def tools(self) -> List[BaseTool]:
        """装配后的工具实例列表(注册顺序,传给Agent即原tools语义)"""
        return [tool for _, tool in self._packs]

    def snapshot(self) -> List[Dict[str, Any]]:
        """本次装配视图(包名/实例工具清单,调试与管理端会话级观测用)"""
        view = []
        for descriptor, tool in self._packs:
            view.append({
                "name": descriptor.name,
                "display_name": descriptor.display_name,
                "tools": [t["function"]["name"] for t in tool.get_tools()],
            })
        return view

    def apply_loading_policy(
            self, config: Optional[ToolLoadingConfig] = None,
    ) -> ToolLoadingSnapshot:
        """按加载模式裁剪已注册的工具包

        Args:
            config: 加载配置；None 表示读取当前配置

        Returns:
            ToolLoadingSnapshot: 本次装配快照
        """
        if config is None:
            config = load_tool_loading_config()

        degraded = config.warning or None
        kept = list(self._packs)

        if config.mode == MODE_GROUP:
            if not config.groups:
                # 配了按组模式却没给组名：主动回退 full，避免空工具集
                degraded = degraded or "no_groups_configured"
            else:
                allowed = set(config.groups)
                filtered = [
                    (descriptor, tool)
                    for descriptor, tool in self._packs
                    if descriptor.name in allowed
                ]
                unknown = [
                    name for name in config.groups
                    if name not in {d.name for d, _ in self._packs}
                ]
                if filtered:
                    kept = filtered
                    if unknown:
                        degraded = degraded or ("unknown_groups:" + ",".join(unknown))
                else:
                    degraded = "empty_toolset_fallback_full"
            self._packs = kept

        loaded_packs = {
            descriptor.name: len(tool.get_tools())
            for descriptor, tool in kept
        }
        snapshot = ToolLoadingSnapshot(
            mode=config.mode,
            requested_groups=config.groups,
            loaded_packs=loaded_packs,
            total_tools=sum(loaded_packs.values()),
            degraded_reason=degraded,
        )

        global _LATEST_LOADING_SNAPSHOT
        _LATEST_LOADING_SNAPSHOT = snapshot

        log = logger.info if (config.mode != MODE_FULL or degraded) else logger.debug
        log(
            "工具加载: mode=%s packs=%s tools=%d groups=%s degraded=%s",
            snapshot.mode, ",".join(loaded_packs) or "-", snapshot.total_tools,
            ",".join(config.groups) or "-", snapshot.degraded_reason or "-",
        )
        return snapshot
