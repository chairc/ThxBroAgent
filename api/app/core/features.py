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

"""运行时功能开关

Bot 注册表按 U1 设计默认关闭：
- off: 所有 Bot 目录接口返回 404，现有会话/工具/A2A 链路完全不受影响
- shadow: 开放只读目录，并允许执行 legacy 影子差异对比
- on: 后续单元使用（U1 阶段与 shadow 行为一致）
"""
import logging
import os
from enum import Enum

logger = logging.getLogger(__name__)

_ENV_KEY = "BOT_REGISTRY_MODE"
_RUNTIME_ENV_KEY = "BOT_RUNTIME_MODE"
_INBOUND_ENV_KEY = "A2A_INBOUND_MODE"


class BotRegistryMode(str, Enum):
    """Bot 注册表运行模式"""

    OFF = "off"
    SHADOW = "shadow"
    ON = "on"


def get_bot_registry_mode() -> BotRegistryMode:
    """读取当前 Bot 注册表模式（非法值按 off 处理，避免误开启）"""
    raw = os.getenv(_ENV_KEY, BotRegistryMode.OFF.value).strip().lower()
    try:
        return BotRegistryMode(raw)
    except ValueError:
        logger.warning("invalid %s=%s, fallback to off", _ENV_KEY, raw)
        return BotRegistryMode.OFF


def is_bot_registry_enabled() -> bool:
    """Bot 注册表是否已开放只读目录"""
    return get_bot_registry_mode() is not BotRegistryMode.OFF


class BotRuntimeMode(str, Enum):
    """Bot 运行时（U2 1v1 闭环）开关"""

    OFF = "off"
    ON = "on"


def get_bot_runtime_mode() -> BotRuntimeMode:
    """读取 Bot 运行时模式（非法值按 off 处理，避免误开启）"""
    raw = os.getenv(_RUNTIME_ENV_KEY, BotRuntimeMode.OFF.value).strip().lower()
    try:
        return BotRuntimeMode(raw)
    except ValueError:
        logger.warning("invalid %s=%s, fallback to off", _RUNTIME_ENV_KEY, raw)
        return BotRuntimeMode.OFF


def is_bot_runtime_enabled() -> bool:
    """Bot 运行时是否启用（关闭时会话执行路径与现状一致）"""
    return get_bot_runtime_mode() is BotRuntimeMode.ON


class A2AInboundMode(str, Enum):
    """A2A 入站协议（U5）开关

    默认 off：入站三条路径全部 404，与 Bot 注册表/运行时的关闭语义一致。
    """

    OFF = "off"
    ON = "on"


def get_a2a_inbound_mode() -> A2AInboundMode:
    """读取入站协议模式（非法值按 off 处理，避免误开启）"""
    raw = os.getenv(_INBOUND_ENV_KEY, A2AInboundMode.OFF.value).strip().lower()
    try:
        return A2AInboundMode(raw)
    except ValueError:
        logger.warning("invalid %s=%s, fallback to off", _INBOUND_ENV_KEY, raw)
        return A2AInboundMode.OFF


def is_a2a_inbound_enabled() -> bool:
    """A2A 入站协议是否启用"""
    return get_a2a_inbound_mode() is A2AInboundMode.ON


# ==================== 交互/质量单元开关（默认全关，关闭即现状） ====================
#
# 纪律：新能力默认 off，非法值告警并回落 off，避免误开启。
# 说明：这些开关只影响"展示与信息填充"，不参与执行判定。

_ON_VALUES = {"on", "true", "1", "yes"}


def _is_on(env_key: str, default: bool = False) -> bool:
    """读取布尔开关：仅 on/true/1/yes 视为开启，缺省与非法值回落到 default"""
    raw = os.getenv(env_key, "").strip().lower()
    if not raw:
        return default
    if raw in _ON_VALUES:
        return True
    if raw not in {"off", "false", "0", "no"}:
        logger.warning("invalid %s=%s, fallback to %s", env_key, raw, default)
    return False


def _is_projection_on(env_key: str) -> bool:
    """读取只读投影/展示类开关：缺省开启，仅显式 off/false/0/no 关闭

    默认值纪律：只读投影与文案渲染（只影响展示/聚合，不改变执行、并发或写入）
    默认开，避免"入口默认可见、内容却永远不可用"的组合；执行/并发/写入类开关
    仍用 `_is_on`（默认关），关闭态与改动前逐项一致。
    """
    raw = os.getenv(env_key, "").strip().lower()
    if not raw or raw in _ON_VALUES:
        return True
    if raw in {"off", "false", "0", "no"}:
        return False
    logger.warning("invalid %s=%s, fallback to on", env_key, raw)
    return True


def is_failure_card_enabled() -> bool:
    """U1 统一失败卡片：关闭时不填充 hint/actions，前端走旧渲染"""
    return _is_on("FAILURE_CARD_ENABLED")


def is_ask_user_options_enabled() -> bool:
    """反问候选答案列表：关闭时 message_ask_user 不暴露 options、事件不带候选

    开启后模型可随提问给出 2-6 个短候选项，前端渲染为可一键发送的选择列表；
    始终保留自定义回答入口。该能力只影响展示与工具 schema，不改变等待/恢复链路。
    """
    return _is_on("ASK_USER_OPTIONS_ENABLED")


def is_wait_reason_enabled() -> bool:
    """U2 等待原因可见化：关闭时状态条维持单行文案"""
    return _is_on("WAIT_REASON_ENABLED")


class CompletionGateMode(str, Enum):
    """U3 完成核对模式：本轮只支持 off/warn（无 enforce）"""

    OFF = "off"
    WARN = "warn"


def get_completion_gate_mode() -> CompletionGateMode:
    """读取完成核对模式（非法值按 off 处理）"""
    raw = os.getenv("COMPLETION_GATE_MODE", CompletionGateMode.OFF.value).strip().lower()
    try:
        return CompletionGateMode(raw)
    except ValueError:
        logger.warning(
            "invalid COMPLETION_GATE_MODE=%s, fallback to off", raw,
        )
        return CompletionGateMode.OFF


def is_task_notes_enabled() -> bool:
    """U5 任务工作笔记：关闭时不读不写 sessions.memories.task_state"""
    return _is_on("TASK_NOTES_ENABLED")


def is_discovery_guide_enabled() -> bool:
    """U6 可发现性引导：关闭时左栏/引导与现状一致"""
    return _is_on("DISCOVERY_GUIDE_ENABLED")


def is_group_collab_visibility_enabled() -> bool:
    """U8 群 Bot 协作可见：关闭时群消息不带来源标签"""
    return _is_on("GROUP_COLLAB_VISIBILITY_ENABLED")


# ==================== 助理层开关（默认全关，关闭即现状） ====================
#
# 对标 TRAE 宝的助理层能力：任务账本 / 并行派活 / 交付凭据。
# 关闭时: 不新增任何可见入口与接口(404)，既有会话/执行链路零影响。


def is_task_ledger_enabled() -> bool:
    """任务账本：只读聚合投影，默认开；显式关闭时 /tasks 页与接口按不存在处理"""
    return _is_projection_on("TASK_LEDGER_ENABLED")


def is_parallel_dispatch_enabled() -> bool:
    """并行派活：关闭时会话页不出现"并行新任务"入口"""
    return _is_on("PARALLEL_DISPATCH_ENABLED")


def is_delivery_evidence_enabled() -> bool:
    """交付凭据：只读展示投影，默认开；显式关闭时会话结束不渲染交付摘要卡"""
    return _is_projection_on("DELIVERY_EVIDENCE_ENABLED")


def is_project_memory_enabled() -> bool:
    """项目级记忆：关闭时忽略 project_id，记忆读写与改动前一致"""
    return _is_on("PROJECT_MEMORY_ENABLED")


def is_ledger_worker_view_enabled() -> bool:
    """账本父子视图：只读查询投影，默认开；关闭时不查询 Worker 子会话"""
    return _is_projection_on("TASK_LEDGER_WORKER_VIEW_ENABLED")


def is_queued_execution_enabled() -> bool:
    """同会话排队执行：关闭时抢锁失败仍返回 SESSION_BUSY，队列零读写

    仅用户路由显式开启入队；唤醒/自动化/Worker/分叉/A2A 等内部调用方
    保持 SESSION_BUSY 语义不变。
    """
    return _is_on("QUEUED_EXECUTION_ENABLED")


def is_session_lock_hardened() -> bool:
    """会话锁加固(P1-4)：owner token + 比对释放 + 续期

    关闭时逐字节等同现状(SET "locked" NX EX 300 + 无条件 DEL)。
    构造期生效(锁实例在装配层创建)，切换需重启进程。
    """
    return _is_on("SESSION_LOCK_HARDENED")


def is_ledger_signals_enabled() -> bool:
    """账本轮次信号(等待原因/失败摘要)：关闭时不写这两列且响应不含对应字段

    写入侧复用事件追加的同一条 UPDATE，关闭时两列保持 NULL，执行链路零影响。
    """
    return _is_on("TASK_LEDGER_SIGNALS_ENABLED")


def is_session_input_trigger_enabled() -> bool:
    """运行中输入触发收敛：关闭时回车行为与事件消费逐项等同现状

    开启后才做两件事：消费服务端 queued 事件给出即时位次提示；
    "队列关+派活开"时拦截注定失败的回车并指向可执行动作。
    """
    return _is_on("SESSION_INPUT_TRIGGER_ENABLED")


def is_session_draft_enabled() -> bool:
    """会话草稿：关闭时前端不读写 localStorage，输入框行为不变"""
    return _is_on("SESSION_DRAFT_ENABLED")


def is_third_party_login_enabled() -> bool:
    """第三方账号登录与绑定：默认 off

    关闭时登录页无第三方入口，用户侧 authorize/callback/bindings/unbind 一律 404，
    登录方式响应不含 `third_party`；后台 provider 配置接口仍可供超管预配置。
    属于部署级最终否决门，不能被数据库配置覆盖。
    """
    return _is_on("THIRD_PARTY_LOGIN_ENABLED")


def is_model_chat_selector_enabled() -> bool:
    """聊天模型选择器：默认开启，可经 `MODEL_CHAT_SELECTOR_ENABLED=off` 关闭

    关闭时输入区不渲染选择器、不读取本地记忆，发送请求不带 `model_id`，
    由后端按"个人默认→官方默认"解析（行为与改造前一致）。
    """
    return _is_on("MODEL_CHAT_SELECTOR_ENABLED", default=True)


def is_background_completion_notify_enabled() -> bool:
    """后台完成主动回报：关闭时无 toast/通知/未读点，只有会话内既有通知"""
    return _is_on("BACKGROUND_COMPLETION_NOTIFY_ENABLED")


def is_session_origin_labels_enabled() -> bool:
    """账本线索来源统一标签：只读派生投影，默认开

    开启后按既有 parent/bot/automation/fork 列派生来源，与列表同一套标签。
    """
    return _is_projection_on("SESSION_ORIGIN_LABELS_ENABLED")


def is_failure_approach_presets_enabled() -> bool:
    """失败后结构化"换路子"：关闭时失败卡只保留自由改写对话框

    开启后提供三个结构化分支（只读模式 / 缩小范围 / 换工具链），
    点击即预填文案与审批模式参数，不需要用户从零重写目标。
    """
    return _is_on("FAILURE_APPROACH_PRESETS_ENABLED")


def is_delivery_evidence_pointer_enabled() -> bool:
    """交付凭据证据指针：只读展示投影，默认开

    开启后每类计数可展开到具体步骤/工具/文件/未收口项，并可点击回到时间线。
    """
    return _is_projection_on("DELIVERY_EVIDENCE_POINTER_ENABLED")


def is_quick_start_enabled() -> bool:
    """首页"一动手就开始"：本机作用域折叠为高级行

    关闭时输入区渲染与改动前逐项一致（作用域双下拉直接展示）；
    开启时默认只显示输入框与"高级"摘要，展开后才出现双下拉。
    """
    return _is_on("QUICK_START_ENABLED")


# ==================== 资料库/文件库开关（默认全开，显式关闭即回退现状） ====================


def is_library_enabled() -> bool:
    """资料库-文件库：默认开启

    `LIBRARY_ENABLED=off` 时回退现状：导航仍为“知识库”，`/api/drive/*`
    按不存在处理(404)，Agent 不注入文件库工具，既有知识库行为零变化。
    """
    return _is_on("LIBRARY_ENABLED", default=True)


def is_library_quota_enforce_enabled() -> bool:
    """文件库配额强制：默认开启

    默认超限返回 409 并阻断上传/新建；`LIBRARY_QUOTA_ENFORCE_ENABLED=off`
    时只展示用量，不阻断写入。
    """
    return _is_on("LIBRARY_QUOTA_ENFORCE_ENABLED", default=True)


def is_library_share_link_enabled() -> bool:
    """文件库外链分享：默认关闭

    关闭时前端不展示外链入口，外链接口按不存在处理。
    """
    return _is_on("LIBRARY_SHARE_LINK_ENABLED")


def is_library_agent_tools_enabled() -> bool:
    """文件库 Agent 工具：默认开启

    `LIBRARY_AGENT_TOOLS_ENABLED=off` 时不向 Agent 注入文件库读写工具，
    工具集合与改动前一致。
    """
    return _is_on("LIBRARY_AGENT_TOOLS_ENABLED", default=True)


# ==================== 用户与组织 RBAC / 订阅计划开关（订阅默认开启） ====================


def is_subscription_plan_enabled() -> bool:
    """订阅计划：默认开启

    `SUBSCRIPTION_PLAN_ENABLED=off` 时计划与订阅接口 404，前端不展示
    计划视图与计划徽标；开启后计划仅作为配额与能力上限来源，不产出权限码。
    """
    return _is_on("SUBSCRIPTION_PLAN_ENABLED", default=True)


def is_credits_enabled() -> bool:
    """积分额度链与对话扣减：默认开启（显式 off 关闭）

    默认按组织套餐 → 个人套餐 → 积分账户解析额度链，对话前校验并在无额度时阻断，
    对话后按倍率与 token_rate 扣减；`CREDITS_ENABLED=off` 时不做预检、不扣减、不阻断，
    保持旧行为。
    """
    return _is_on("CREDITS_ENABLED", default=True)


def is_credits_signup_gift_enabled() -> bool:
    """注册赠送积分：默认关闭

    `CREDITS_SIGNUP_GIFT_ENABLED=on` 时新注册用户按赠送计划发放一次性积分。
    """
    return _is_on("CREDITS_SIGNUP_GIFT_ENABLED")


def is_credits_user_subscription_enabled() -> bool:
    """用户端套餐积分面板：默认展示（只读投影类开关）

    `CREDITS_USER_SUBSCRIPTION_ENABLED=off` 时隐藏设置-套餐积分入口并关闭
    `/api/user-subscription/*`；其他值（含未配置）均展示。
    """
    return _is_projection_on("CREDITS_USER_SUBSCRIPTION_ENABLED")


def is_credits_admin_enabled() -> bool:
    """管理端计划额度配置与定价：默认关闭

    `CREDITS_ADMIN_ENABLED=on` 时管理端可编辑额度权益、启停计划、发放额度与配置换算。
    """
    return _is_on("CREDITS_ADMIN_ENABLED")


def is_turn_usage_enabled() -> bool:
    """每轮对话 token 统计落库：默认开启（显式 off 关闭）

    独立于积分计费开关：开启时每轮结束写 `llm_turn_usage` 明细（含模型/组织/token），
    关闭时不写明细；积分预检与扣减仍由 `CREDITS_ENABLED` 控制。
    """
    return _is_projection_on("TURN_USAGE_ENABLED")


def is_credits_recharge_enabled() -> bool:
    """用户自助充值/升级接口：默认开启（显式 off 关闭）

    `CREDITS_RECHARGE_ENABLED=off` 时路由按不存在处理（404）；
    其他值（含未配置）路由可用，提供充值入账与套餐升级。
    """
    return _is_projection_on("CREDITS_RECHARGE_ENABLED")


def is_organization_console_enabled() -> bool:
    """组织控制台：默认关闭

    `ORGANIZATION_CONSOLE_ENABLED=on` 时开放 `/api/organization/**` 独立控制台；
    关闭时该前缀下全部接口按不存在处理(404)，前端保持现有 `/admin?tab=users`。
    """
    return _is_on("ORGANIZATION_CONSOLE_ENABLED")


def is_authz_audit_required() -> bool:
    """授权审计强制落库：默认关闭

    `AUTHZ_AUDIT_REQUIRED=on` 时审计写入失败将回滚业务变更；
    关闭时按 best-effort 处理并记录结构化日志。
    """
    return _is_on("AUTHZ_AUDIT_REQUIRED")


def is_authz_redis_cache_enabled() -> bool:
    """授权权限快照 Redis 缓存：默认关闭

    `AUTHZ_REDIS_CACHE_ENABLED=on` 时接口鉴权优先读取按 `authz_version`
    版本化的权限快照，Redis 异常自动回源数据库；关闭时与改造前一致，
    每次请求直接查询授予表。
    """
    return _is_on("AUTHZ_REDIS_CACHE_ENABLED")


# ==================== 国际化开关（默认开启，显式关闭即回退） ====================


def is_i18n_enabled() -> bool:
    """国际化：默认开启，按 `X-Locale` > `Accept-Language` > 默认 `en-US` 解析请求语言

    只影响文案渲染，不改变执行、并发与写入，按展示类开关纪律缺省开启；
    显式设置 `I18N_MODE=off` 时接口文案恒为 legacy 中文，与改造前逐字节一致。
    """
    return _is_projection_on("I18N_MODE")


# ==================== 回复语言与提示词包开关 ====================


def is_reply_language_enabled() -> bool:
    """回复语言统一：按用户消息语言选择中英提示词包并注入语言块

    只影响提示词与文案渲染，不改变执行、并发与写入，按展示类开关纪律缺省开启；
    显式设置 `REPLY_LANGUAGE_MODE=off` 时固定中文提示词包、不注入语言块，
    与改造前逐字一致。
    """
    return _is_projection_on("REPLY_LANGUAGE_MODE")


def is_reply_language_guard_enabled() -> bool:
    """最终回复语言纠偏：默认关闭，开启后语言不符时重写一次（额外一次 LLM 调用）

    属于行为增强而非展示投影，按执行类开关纪律缺省关闭。
    """
    return _is_on("REPLY_LANGUAGE_GUARD_ENABLED")


# ==================== 接口 RBAC 鉴权开关（默认关闭） ====================


class PermissionEnforceMode(str, Enum):
    """权限码执行模式

    SHADOW: 只记录"本应拒绝"，不改变响应（灰度观察）
    ON: 未命中权限码即拒绝（默认，fail-closed）
    """

    SHADOW = "shadow"
    ON = "on"


_invalid_permission_mode_warned = False


def get_permission_enforce_mode() -> PermissionEnforceMode:
    """读取接口 RBAC 鉴权模式（缺省 on；非法值同样按 on 处理）

    `off` 已退役：灰度观察只保留 `shadow`，配置错误一律 fail-closed。
    """
    global _invalid_permission_mode_warned

    raw = os.getenv(
        "PERMISSION_ENFORCE_MODE", PermissionEnforceMode.ON.value,
    ).strip().lower()
    try:
        return PermissionEnforceMode(raw)
    except ValueError:
        if not _invalid_permission_mode_warned:
            logger.warning(
                "invalid PERMISSION_ENFORCE_MODE=%s, fallback to on", raw,
            )
            _invalid_permission_mode_warned = True
        return PermissionEnforceMode.ON


def is_authz_admin_route_default_deny_enabled() -> bool:
    """管理前缀路由默认拒绝：默认关闭

    `AUTHZ_ADMIN_ROUTE_DEFAULT_DENY=on` 时，`/admin/**` 与 `/app-config/**`
    下未登记策略且不在豁免清单内的路由按未授权拒绝；关闭时保持
    "未登记策略即放行"的现状。仅服务端生效，不影响前端渲染。
    """
    return _is_on("AUTHZ_ADMIN_ROUTE_DEFAULT_DENY")
