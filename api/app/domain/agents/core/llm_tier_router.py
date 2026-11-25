#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LLM快慢分级路由(E1): 轻量任务的模型档位解析

将意图分类/任务类型分类/检索重排等小输出、高频LLM调用路由到廉价快档
(fast_llm_config),主模型专注规划与复杂工具编排,降低单步延迟与token成本。
档位缺失时按 fast → planner → main 逐级回退,全部未配置时返回None,
由调用方按既有语义降级(关键词快路径/规则兜底),不引入新异常路径。
"""
from typing import Optional, Tuple

from app.domain.ports.llm.llm import LLM
from app.domain.app_config.models.app_config import LLMConfig

# 档位名与resolve_llm_tier入参顺序严格对应(指标标签值)
_TIER_NAMES: Tuple[str, ...] = ("fast", "planner", "main")


def resolve_llm_tier(*candidates: Optional[LLM]) -> Tuple[Optional[LLM], str]:
    """按优先级解析轻量任务LLM档位,并记录命中档位指标

    Args:
        candidates: 按优先级排列的候选LLM(fast/planner/main),None表示该档未配置

    Returns:
        (首个非None候选, 命中档位名);全部未配置时返回(None, "none"),
        调用方按既有语义降级(关键词快路径/规则兜底)
    """
    for tier, candidate in zip(_TIER_NAMES, candidates):
        if candidate is not None:
            _record_tier(tier)
            return candidate, tier
    _record_tier("none")
    return None, "none"


def resolve_fast_llm(*candidates: Optional[LLM]) -> Optional[LLM]:
    """按优先级返回首个可用的轻量任务LLM实例(档位指标随解析记录)"""
    return resolve_llm_tier(*candidates)[0]


def fast_tier_warning(main_config: LLMConfig, fast_config: Optional[LLMConfig]) -> Optional[str]:
    """快档配置健康检查: 返回需告警的降级说明,配置健康时返回None

    分级路由不允许静默退化为单模型,故启动期由装配方记录本函数的告警:
    - 快档未配置: 分类/重排全部回退planner→主模型,分级收益为0(明确降级路径);
    - 快档与主模型同名: 只有思考/推理参数差异,属"参数级分级"而非模型级分级,
      成本下降有限,提示运维在网关支持时换更廉价模型。

    Args:
        main_config: 主配置
        fast_config: 快速档配置
    """
    if fast_config is None:
        return (
            "轻量任务快档(fast_llm_config)未配置: 意图分类/任务分类/检索重排将回退"
            "planner→主模型,分级路由退化为单模型(收益为0);请在管理端「模型与供应商-轻量LLM」配置后重启"
        )
    if fast_config.model_name == main_config.model_name:
        return (
            f"快档与主模型同名({fast_config.model_name}): 当前仅以 thinking/reasoning 参数分级,"
            "非模型级分级;网关提供更廉价模型时请更新 fast_llm_config.model_name"
        )
    return None


def _record_tier(tier: str) -> None:
    """记录档位命中计数(指标不可用不影响主链路)"""
    try:
        from app.core.metrics import AGENT_LLM_TIER_RESOLVED

        AGENT_LLM_TIER_RESOLVED.labels(tier=tier).inc()
    except Exception:  # pragma: no cover - 指标初始化异常不应影响LLM调用
        pass