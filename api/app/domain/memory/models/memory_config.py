#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""记忆系统统一配置 - 管理压缩/截断/KeyFact等阈值

将散落在 memory.py / base.py / planner_react.py 的 30+ 硬编码阈值
统一为单一配置类，支持运行时调优，避免魔法数字散落。

自动缩放: 所有绝对值根据 context_window 自动缩放,
切换模型只需修改 config.yaml 的 context_window,无需手动调整阈值。
"""
import logging
import os
from dataclasses import dataclass

import yaml

logger = logging.getLogger(__name__)

# 自动缩放基准上下文窗口: 优化的参考值,所有绝对值基于此校准
# 切换模型时,create_memory_config() 按 context_window / 128000 比例缩放绝对值
_REFERENCE_CONTEXT_WINDOW = 128000

# 配置预设: 三档百分比阈值预设,覆盖大多数调优场景(借鉴TRAE Work CN轻量化理念)
# 日常运维只需选择 profile,无需逐项调整3个百分比阈值
# - balanced(默认): 平衡压缩频率与信息保留,适用于通用智能体场景
# - lightweight: 提高阈值减少压缩,适用于简单对话场景(省计算,被动压缩为主)
# - heavy: 降低阈值提前压缩,适用于复杂多步骤任务场景(保护上下文优先)
_PROFILE_THRESHOLDS = {
    "balanced":   (0.65, 0.75, 0.88),  # (proactive, reactive, critical)
    "lightweight": (0.75, 0.82, 0.90),  # 简单场景: 延迟压缩,减少compact调用
    "heavy":       (0.55, 0.68, 0.85),  # 复杂任务: 提前压缩,保护长上下文
}


@dataclass(frozen=True)
class MemoryConfig:
    """记忆系统配置 - 统一管理所有压缩/截断阈值

    设计原则:
    - 容量管控留在代码层(基础设施职责)
    - 信息重要性判断交给提示词(LLM职责)
    - 阈值调优回到配置层(运维职责)

    自动缩放():
    - 百分比阈值(proactive/reactive/critical)天然适配任意context_window,无需缩放
    - 绝对值(消息容量/截断/保留/摘要)由create_memory_config()按比例缩放
    - 切换模型只需修改config.yaml的context_window,DEFAULT_MEMORY_CONFIG自动适配
    """

    # === 消息容量阈值 ===
    # 多步骤任务(如数据分析)消息数增长快,原40/60过小导致频繁压缩丢失上下文
    max_messages_soft: int = 60        # 常规压缩触发阈值(原40,提升至60)
    max_messages_hard: int = 90        # 紧急压缩触发阈值(原60,提升至90)
    protect_head_count: int = 3        # 紧急压缩时保护头部消息数(原2,提升至3)
    protect_tail_count: int = 8        # 紧急压缩时保护尾部消息数(原4,提升至8,保留更多近期上下文)

    # === 工具结果截断(加入memory前) ===
    # 配合context_window提升(128K),入库前截断阈值同步提升,避免过度截断丢失关键数据
    tool_result_max_length: int = 12000      # 通用工具结果截断(原8000,提升至12000)
    # 浏览器工具结果截断: 需容纳 interactive_elements + ref_map + page_state 等操作必需字段。
    # 原值3000过小,element-plus等组件库页面常有100+交互元素+50+ref引用,
    # 截断后丢弃ref_map/interactive_elements导致LLM判定"empty state"无法操作(会话9309bba7根因)。
    # _truncate_content_internal会按优先级保留操作必需字段,仅截断content/accessibility_tree等大体积辅助字段。
    browser_result_max_length: int = 12000   # 浏览器工具结果截断(保持不变,已足够)
    file_result_max_length: int = 10000      # 文件工具结果截断(原5000,提升至10000)
    shell_result_max_length: int = 6000      # Shell工具结果截断(原3000,提升至6000)
    search_result_max_length: int = 4000     # 搜索工具结果截断(保持不变)
    deep_research_result_max_length: int = 6000  # 深度研究结果截断(保持不变)

    # === 压缩阶段分工具阈值(常规压缩时使用) ===
    # 压缩保留值过小是截断问题根因,shell/file仅500字符导致关键数据丢失
    # 提升保留值确保compact()后仍保留足够信息供LLM继续多步骤任务
    browser_content_threshold: int = 500     # 浏览器内容压缩阈值(原200,提升至500)
    search_result_threshold: int = 1000      # 搜索结果压缩阈值(保持不变)
    search_result_keep: int = 1000           # 搜索结果保留长度(原500,提升至1000)
    shell_output_keep: int = 2000            # Shell输出压缩保留长度(原500,提升至2000,4倍保留脚本结果)
    file_content_keep: int = 2000            # 文件内容压缩保留长度(原500,提升至2000,4倍保留文件数据)

    # === KeyFact ===
    key_facts_max: int = 10                  # KeyFact最大保留数

    # === 会话摘要 ===
    # 会话摘要容量提升,确保emergency_compact后摘要信息更完整
    session_summary_max: int = 5000          # 会话进展摘要最大字符数(原3000,提升至5000)
    session_summary_inject_max: int = 2000   # 注入系统提示时的截断长度(原1200,提升至2000)
    compression_summary_per_op: int = 200    # 单个工具操作摘要最大字符数(原120,提升至200)

    # === Token压力预测 ===
    # 配合context_window提升(128K),压缩阈值稍作延迟,给多步骤任务更多运行空间
    # 百分比阈值天然适配任意context_window,无需缩放:
    # context_window=128K时proactive在83K触发;context_window=32K时proactive在20.8K触发
    proactive_compress_threshold: float = 0.65   # 65% 主动压缩阈值(原0.6,延迟)
    reactive_compress_threshold: float = 0.75    # 75% 被动压缩阈值(原0.7,延迟)
    critical_threshold: float = 0.88             # 88% 危险阈值(原0.85,延迟),触发紧急压缩
    high_pressure_truncate_max: int = 4000       # 高压力下工具结果预截断阈值(原2000,提升至4000)

    # === 超长工具结果外置归档(truncate-and-store, 借鉴Hermes) ===
    # 截断/预截断后原文不可恢复是会话内上下文治理的唯一缺口:
    # 超过该阈值的原始结果先归档沙箱文件(消息留引用,LLM可用read_file分页读取),
    # 再进入现有截断管线; 低于该阈值纯截断(现状, 零归档开销)。
    oversized_archive_min_chars: int = 16000  # 触发归档的最小原始字符数(大于最大截断阈值12000一档)
    oversized_archive_dir: str = "/home/ubuntu/.tool_snapshots"  # 沙箱归档目录(点前缀不进交付物扫描)
    # E4滞回防抖(避免阈值附近大小结果交替导致"归档-召回"反复抖动):
    # - 低水位 = 高水位 × ratio: 进入溢出态后,中等结果也稳定归档(与截断阈值对齐);
    # - 冷却期: 进入溢出态后至少保持该时长,期间不因小结果退出(不反复切换);
    # - 恢复条件: 冷却期后连续 N 次低于低水位才退出溢出态。
    spill_hysteresis_ratio: float = 0.75      # 低水位比例,可调范围[0.5, 1.0]
    spill_recovery_checks: int = 2            # 连续低于低水位次数,可调范围[1, 10]
    spill_cooldown_seconds: float = 60.0      # 状态最短保持时长(秒),可调范围[0, 600]

    # === 不可重试错误标记 ===
    non_retryable_error_marker: str = "迭代超过最大迭代次数"

    # === 自适应压缩策略(借鉴TRAE Work CN被动压缩理念) ===
    # auto(默认): 多步骤任务(step_description非空)主动压缩,简单对话被动压缩(省计算)
    # proactive: 始终主动预测+三级阈值(当前行为,适用于已知复杂任务场景)
    # reactive: 始终被动压缩(仅critical阈值触发,适用于已知简单场景)
    compression_strategy: str = "auto"


# ---------------------------------------------------------------------------
# 基于context_window的自动缩放
# ---------------------------------------------------------------------------

def _scaled(base_value: int, scale: float, min_value: int) -> int:
    """按context_window比例缩放绝对值,保留最小保底值

    Args:
        base_value: 基准值(对应128K上下文窗口)
        scale: 缩放比例 = actual_context_window / 128000
        min_value: 最小保底值(防止小模型过度压缩导致信息丢失)
    """
    return max(min_value, int(base_value * scale))


def _clamp_float(value, low: float, high: float, default: float) -> float:
    """浮点配置夹取: 非法/越界回退默认或边界值(配置错误不致启动失败)"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


def _clamp_int(value, low: int, high: int, default: int) -> int:
    """整数配置夹取: 非法/越界回退默认或边界值"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


def create_memory_config(
        context_window: int,
        profile: str = "balanced",
        compression_strategy: str = "auto",
        spill_hysteresis_ratio: float = 0.75,
        spill_recovery_checks: int = 2,
        spill_cooldown_seconds: float = 60.0,
) -> MemoryConfig:
    """根据模型上下文窗口大小创建适配的MemoryConfig(自动缩放+配置预设)

    切换模型时只需修改config.yaml的context_window,本函数自动:
    - 按比例缩放15项绝对值(消息容量/截断/保留/摘要等)
    - 保留最小保底值防止小模型过度压缩

    配置预设(profile)调整3个百分比阈值,覆盖大多数调优场景:
    - balanced(默认): 平衡压缩频率与信息保留
    - lightweight: 延迟压缩,适用于简单对话(省计算)
    - heavy: 提前压缩,适用于复杂多步骤任务

    压缩策略(compression_strategy)控制主动/被动压缩:
    - auto(默认): 多步骤任务主动压缩,简单对话被动压缩
    - proactive: 始终主动压缩
    - reactive: 始终被动压缩(仅critical触发)

    Args:
        context_window: 模型上下文窗口大小(token数)
        profile: 配置预设名称(balanced/lightweight/heavy)
        compression_strategy: 压缩策略(auto/proactive/reactive)
        spill_hysteresis_ratio: 溢出低水位比例(高水位×比例,夹取[0.5,1.0])
        spill_recovery_checks: 连续低于低水位退出次数(夹取[1,10])
        spill_cooldown_seconds: 溢出态最短保持时长秒(夹取[0,600])

    Returns:
        适配指定context_window和profile的MemoryConfig实例
    """
    scale = context_window / _REFERENCE_CONTEXT_WINDOW

    # 根据profile选择百分比阈值(无效profile回退balanced)
    proactive_th, reactive_th, critical_th = _PROFILE_THRESHOLDS.get(
        profile, _PROFILE_THRESHOLDS["balanced"]
    )

    return MemoryConfig(
        # === 消息容量阈值(按比例缩放,保底防止过小) ===
        max_messages_soft=_scaled(60, scale, 20),       # 保底20条
        max_messages_hard=_scaled(90, scale, 30),       # 保底30条
        protect_head_count=_scaled(3, scale, 2),        # 保底2条
        protect_tail_count=_scaled(8, scale, 4),        # 保底4条

        # === 工具结果截断-入库前(按比例缩放) ===
        tool_result_max_length=_scaled(12000, scale, 4000),       # 保底4000字符
        browser_result_max_length=_scaled(12000, scale, 6000),    # 保底6000(浏览器操作必需字段最小要求)
        file_result_max_length=_scaled(10000, scale, 3000),       # 保底3000字符
        shell_result_max_length=_scaled(6000, scale, 2000),       # 保底2000字符
        search_result_max_length=_scaled(4000, scale, 1500),      # 保底1500字符
        deep_research_result_max_length=_scaled(6000, scale, 2000),  # 保底2000字符

        # === 压缩阶段保留值(按比例缩放,保底防止信息丢失) ===
        browser_content_threshold=_scaled(500, scale, 150),       # 保底150字符
        search_result_threshold=_scaled(1000, scale, 300),        # 保底300字符
        search_result_keep=_scaled(1000, scale, 300),             # 保底300字符
        shell_output_keep=_scaled(2000, scale, 500),              # 保底500字符
        file_content_keep=_scaled(2000, scale, 500),              # 保底500字符

        # === 会话摘要(按比例缩放) ===
        session_summary_max=_scaled(5000, scale, 1500),           # 保底1500字符
        session_summary_inject_max=_scaled(2000, scale, 600),     # 保底600字符
        compression_summary_per_op=_scaled(200, scale, 80),       # 保底80字符

        # === 高压截断(按比例缩放) ===
        high_pressure_truncate_max=_scaled(4000, scale, 1000),    # 保底1000字符

        # === 超长归档(按比例缩放) ===
        oversized_archive_min_chars=_scaled(16000, scale, 6000),  # 保底6000字符(高于各截断阈值保底)

        # === E4滞回阈值(非法值回退默认并夹取到可调范围) ===
        spill_hysteresis_ratio=_clamp_float(spill_hysteresis_ratio, 0.5, 1.0, 0.75),
        spill_recovery_checks=_clamp_int(spill_recovery_checks, 1, 10, 2),
        spill_cooldown_seconds=_clamp_float(spill_cooldown_seconds, 0.0, 600.0, 60.0),

        # === 百分比阈值由profile决定(不随context_window缩放) ===
        proactive_compress_threshold=proactive_th,
        reactive_compress_threshold=reactive_th,
        critical_threshold=critical_th,

        # === 压缩策略(不随context_window缩放) ===
        compression_strategy=compression_strategy,

        # 以下字段不随context_window缩放(与上下文容量无关):
        # - key_facts_max=10 (KeyFact条数,与上下文窗口无关)
        # - non_retryable_error_marker (错误标记,与上下文无关)
    )


def _load_context_window_from_config() -> int:
    """从config.yaml读取context_window(模块加载时调用)

    尝试读取config.yaml中的llm_config.context_window,
    失败时返回默认值128000(优化基准值),确保模块在任何环境下都能正常加载。

    读取顺序:
    1. 环境变量APP_CONFIG_FILEPATH指定的路径
    2. 当前目录下的config.yaml
    3. 默认值128000
    """
    config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        cw = config.get('llm_config', {}).get('context_window', _REFERENCE_CONTEXT_WINDOW)
        if isinstance(cw, int) and cw > 0:
            return cw
        logger.warning(
            f"Invalid context_window value in config.yaml ({cw}), using default {_REFERENCE_CONTEXT_WINDOW}"
        )
        return _REFERENCE_CONTEXT_WINDOW
    except FileNotFoundError:
        logger.debug(
            f"Config file not found [{config_path}], using default context_window={_REFERENCE_CONTEXT_WINDOW}"
        )
        return _REFERENCE_CONTEXT_WINDOW
    except Exception as e:
        logger.warning(
            f"Failed to read context_window from config.yaml ({e}), using default {_REFERENCE_CONTEXT_WINDOW}"
        )
        return _REFERENCE_CONTEXT_WINDOW


def _load_memory_profile_from_config() -> str:
    """从config.yaml读取memory_config.profile(配置预设)

    读取config.yaml中的memory_config.profile(balanced/lightweight/heavy),
    失败时返回默认值"balanced"。

    示例config.yaml:
        memory_config:
          profile: lightweight  # 简单场景用轻量预设
    """
    config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        profile = config.get('memory_config', {}).get('profile', 'balanced')
        if profile in _PROFILE_THRESHOLDS:
            return profile
        logger.warning(
            f"Invalid memory_config.profile value in config.yaml ({profile}), using default balanced"
        )
        return 'balanced'
    except Exception:
        return 'balanced'


def _load_compression_strategy_from_config() -> str:
    """从config.yaml读取memory_config.compression_strategy(压缩策略)

    读取config.yaml中的memory_config.compression_strategy(auto/proactive/reactive),
    失败时返回默认值"auto"。

    示例config.yaml:
        memory_config:
          compression_strategy: reactive  # 已知简单场景用被动压缩
    """
    config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
    valid_strategies = {"auto", "proactive", "reactive"}
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        strategy = config.get('memory_config', {}).get('compression_strategy', 'auto')
        if strategy in valid_strategies:
            return strategy
        logger.warning(
            f"Invalid compression_strategy value in config.yaml ({strategy}), using default auto"
        )
        return 'auto'
    except Exception:
        return 'auto'


def _load_spill_policy_from_config() -> dict:
    """从config.yaml读取memory_config.spill_*(E4滞回阈值)

    读取失败/字段缺失时返回空dict(create_memory_config使用默认值),
    非法值由create_memory_config夹取,配置错误不影响启动。

    示例config.yaml:
        memory_config:
          spill_hysteresis_ratio: 0.75
          spill_recovery_checks: 2
          spill_cooldown_seconds: 60
    """
    config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}
        memory_config = config.get('memory_config', {}) or {}
        policy = {}
        for key in ("spill_hysteresis_ratio", "spill_recovery_checks", "spill_cooldown_seconds"):
            if key in memory_config:
                policy[key] = memory_config[key]
        return policy
    except Exception:
        return {}


# 模块级单例 - //根据 config.yaml 自动配置
# 切换模型时只需修改 config.yaml 的 context_window,所有阈值自动适配:
#   - 百分比阈值由 profile 决定(balanced/lightweight/heavy)
#   - 绝对值按 context_window/128K 比例缩放,保底值兜底
#   - 压缩策略 auto 下: 多步骤任务主动压缩,简单对话被动压缩(省计算)
_CONTEXT_WINDOW = _load_context_window_from_config()
_PROFILE = _load_memory_profile_from_config()
_COMPRESSION_STRATEGY = _load_compression_strategy_from_config()
DEFAULT_MEMORY_CONFIG = create_memory_config(
    _CONTEXT_WINDOW, _PROFILE, _COMPRESSION_STRATEGY,
    **_load_spill_policy_from_config(),
)


# ---------------------------------------------------------------------------
# U4 阶段切换压缩与状态块
# ---------------------------------------------------------------------------

_STATE_BLOCK_MAX_CHARS_LIMIT = 8000
_ON_VALUES = {"on", "true", "1", "yes"}


@dataclass(frozen=True)
class ContextStateBlockConfig:
    """阶段切换压缩与状态块配置（默认关闭 = 与现状逐行为一致）"""

    enabled: bool = False
    max_chars: int = _STATE_BLOCK_MAX_CHARS_LIMIT


def load_context_state_block_config() -> ContextStateBlockConfig:
    """读取阶段切换压缩配置（config.yaml 打底，环境变量覆盖）

    - config.yaml: memory_config.context_state_block.{enabled,max_chars}
    - 环境变量: CONTEXT_STATE_BLOCK_ENABLED / CONTEXT_STATE_BLOCK_MAX_CHARS
    - 非法值/读取失败一律回落默认（关闭、8000），配置错误不影响启动
    - max_chars 夹取到 [200, 8000]（状态块硬上限）
    """
    file_conf = {}
    try:
        config_path = os.environ.get("APP_CONFIG_FILEPATH", "config.yaml")
        with open(config_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}
        file_conf = (loaded.get("memory_config", {}) or {}).get("context_state_block", {}) or {}
        if not isinstance(file_conf, dict):
            file_conf = {}
    except Exception:
        file_conf = {}

    raw_enabled = file_conf.get("enabled", False)
    if isinstance(raw_enabled, str):
        enabled = raw_enabled.strip().lower() in _ON_VALUES
    else:
        enabled = bool(raw_enabled)
    max_chars = _clamp_int(file_conf.get("max_chars", _STATE_BLOCK_MAX_CHARS_LIMIT),
                          200, _STATE_BLOCK_MAX_CHARS_LIMIT, _STATE_BLOCK_MAX_CHARS_LIMIT)

    env_enabled = os.environ.get("CONTEXT_STATE_BLOCK_ENABLED", "").strip().lower()
    if env_enabled:
        enabled = env_enabled in _ON_VALUES
    env_max = os.environ.get("CONTEXT_STATE_BLOCK_MAX_CHARS", "").strip()
    if env_max:
        max_chars = _clamp_int(env_max, 200, _STATE_BLOCK_MAX_CHARS_LIMIT,
                              _STATE_BLOCK_MAX_CHARS_LIMIT)

    return ContextStateBlockConfig(enabled=enabled, max_chars=max_chars)
