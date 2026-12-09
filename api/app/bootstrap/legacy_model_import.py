#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""旧版模型配置导入（一次性、幂等）。

启动时若 `llm_models` 为空，把 `config.yaml` 的四档模型配置
（主/规划/视觉/轻量）与四个遗留环境变量导入为官方模型记录，
保证老部署升级后模型可用性不丢失。密钥在仓储层加密落库。

本模块只服务升级路径，阶段二完成后保留一个版本，之后删除。
"""
import logging
import os
from datetime import datetime
from typing import Any, Callable, Dict, Mapping, Optional

import yaml

from app.domain.app_config.models.llm_model import (
    LLMModel,
    ModelCallAudit,
    ModelCallStatus,
    ModelHealthStatus,
    ModelProvider,
    ModelScope,
)
from app.domain.app_config.models.app_config import ThinkingMode
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

# (配置段, 派生角色标记, 是否默认模型)
_SECTIONS = (
    ("llm_config", None, True),
    ("planner_llm_config", "planner", False),
    ("fast_llm_config", "fast", False),
    ("multimodal_llm_config", "vision", False),
)

# 派生角色 → 遗留环境变量名（主模型使用 LLM_API_KEY）
_ENV_KEYS = {
    None: "LLM_API_KEY",
    "planner": "PLANNER_LLM_API_KEY",
    "fast": "FAST_LLM_API_KEY",
    "vision": "MULTIMODAL_LLM_API_KEY",
}

_ROLE_LABELS = {"planner": "planner", "fast": "fast", "vision": "vision"}


def _normalize_thinking_mode(value: Any) -> str:
    """归一化 YAML 思考模式（PyYAML 会把裸 off/on 解析为布尔）

    Args:
        value: 原始配置值
    """
    if value is False:
        return ThinkingMode.OFF.value
    if value is True:
        return ThinkingMode.ENABLED.value
    raw = str(value or ThinkingMode.ENABLED.value).strip().lower()
    if raw in {mode.value for mode in ThinkingMode}:
        return raw
    return ThinkingMode.ENABLED.value


def _display_name(model_name: str, role: Optional[str]) -> str:
    """生成唯一展示名（派生角色加后缀，避免与主模型重名）

    Args:
        model_name: 上游模型标识
        role: 派生角色
    """
    name = (model_name or "").strip() or "legacy-model"
    if role:
        name = f"{name} ({_ROLE_LABELS.get(role, role)})"
    return name[:128]


def _build_model(
        section: Dict[str, Any],
        role: Optional[str],
        is_default: bool,
        environ: Mapping[str, str],
) -> LLMModel:
    """把一段旧配置转换为官方模型领域对象

    Args:
        section: 配置段原始字典
        role: 派生角色标记
        is_default: 是否设为默认
        environ: 环境变量映射

    Raises:
        ValueError: Base URL 或模型名为空
    """
    base_url = str(section.get("base_url") or "").strip()
    model_name = str(section.get("model_name") or "").strip()
    if not base_url or not model_name:
        raise ValueError("base_url 或 model_name 缺失")

    provider_raw = str(section.get("provider") or ModelProvider.OPENAI.value).strip().lower()
    try:
        provider = ModelProvider(provider_raw)
    except ValueError:
        provider = ModelProvider.OPENAI

    env_key = _ENV_KEYS.get(role)
    api_key = str(environ.get(env_key, "") or "").strip() if env_key else ""
    if not api_key:
        api_key = str(section.get("api_key") or "").strip()

    thinking_mode = _normalize_thinking_mode(section.get("thinking_mode"))
    supports_image = section.get("supports_image_input", "auto")
    if supports_image not in ("auto",):
        supports_image = bool(supports_image)

    params: Dict[str, Any] = {}
    for key in ("temperature", "reasoning_effort", "max_retries", "timeout_seconds", "max_concurrency"):
        if section.get(key) is not None:
            params[key] = section[key]
    params["thinking_mode"] = thinking_mode
    if role:
        params["derived_role"] = role

    return LLMModel(
        scope=ModelScope.OFFICIAL,
        display_name=_display_name(model_name, role),
        provider=provider,
        base_url=base_url,
        model_name=model_name,
        api_key=api_key,
        context_window=int(section.get("context_window") or 64000),
        max_output_tokens=int(section.get("max_tokens") or 8192),
        supports_vision=supports_image,
        supports_tools=True,
        # thinking_mode=off 表示完全不注入思考参数，视为不支持思考
        supports_thinking=thinking_mode != ThinkingMode.OFF.value,
        is_default=is_default,
        enabled=True,
        health_status=ModelHealthStatus.UNKNOWN,
        params=params,
    )


async def import_legacy_models(
        config_path: str,
        uow_factory: Callable[[], IUnitOfWork],
        environ: Optional[Mapping[str, str]] = None,
) -> int:
    """导入旧版四档模型配置为官方模型（表非空时跳过）

    Args:
        config_path: `config.yaml` 路径
        uow_factory: UoW 工厂
        environ: 环境变量映射（默认为进程环境）

    Returns:
        实际导入的模型条数
    """
    env = os.environ if environ is None else environ
    if not os.path.exists(config_path):
        logger.info("Legacy model import skipped: config file not found")
        return 0

    with open(config_path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    imported = 0
    async with uow_factory() as uow:
        existing = await uow.llm_model.list_all()
        if existing:
            logger.debug("Legacy model import skipped: llm_models is not empty")
            return 0

        for section_name, role, is_default in _SECTIONS:
            section = raw.get(section_name)
            if not isinstance(section, dict) or not section:
                continue
            try:
                model = _build_model(section, role, is_default, env)
                await uow.llm_model.create(model)
                imported += 1
            except Exception as e:
                logger.warning(
                    "Legacy model import skipped section [%s]: %s", section_name, e,
                )

        if imported:
            await uow.llm_usage.add_audit(ModelCallAudit(
                model_id=None,
                model_name="legacy-import",
                scope=ModelScope.OFFICIAL,
                request_count=imported,
                status=ModelCallStatus.OK,
                created_at=datetime.now(),
            ))
            logger.info("Legacy model import completed: %s official models", imported)
    return imported
