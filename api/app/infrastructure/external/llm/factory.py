#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LLM 实例工厂，按 LLMConfig.provider 创建对应的 LLM 实现

当前项目统一使用 OpenAI 兼容协议（涵盖 DeepSeek/GLM/Qwen/Kimi 等主流国产模型），
后续如需接入非兼容协议的 Provider，在此扩展分支即可。
"""
import logging

from app.domain.ports.llm.llm import LLM
from app.domain.app_config.models.app_config import LLMConfig
from app.infrastructure.external.llm.openai_llm import OpenAILLM

logger = logging.getLogger(__name__)


def create_llm(config: LLMConfig) -> LLM:
    """按 LLMConfig.provider 创建对应的 LLM 实例

    Args:
        config: LLM 配置

    Returns:
        LLM 实例

    Raises:
        ValueError: 未知 provider
    """
    from app.domain.app_config.models.app_config import LLMProvider

    if config.provider == LLMProvider.OPENAI:
        logger.info(f"Creating OpenAI-compatible LLM instance: model={config.model_name}, base_url={config.base_url}")
        return OpenAILLM(config)

    raise ValueError(f"未知的 LLM Provider: {config.provider}")
