#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LLM 实例工厂，按 LLMConfig.provider 创建对应的 LLM 实现

支持 OpenAI 兼容协议（DeepSeek/GLM/Qwen/Kimi 等）、Anthropic Messages
协议与 Google Gemini 协议；未知 Provider 直接报错。
"""
import logging

from app.domain.ports.llm.llm import LLM
from app.domain.app_config.models.app_config import LLMConfig, LLMProvider
from app.infrastructure.external.llm.anthropic_llm import AnthropicLLM
from app.infrastructure.external.llm.gemini_llm import GeminiLLM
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
    if config.provider == LLMProvider.OPENAI:
        logger.info(f"Creating OpenAI-compatible LLM instance: model={config.model_name}, base_url={config.base_url}")
        return OpenAILLM(config)
    if config.provider == LLMProvider.ANTHROPIC:
        logger.info(f"Creating Anthropic LLM instance: model={config.model_name}, base_url={config.base_url}")
        return AnthropicLLM(config)
    if config.provider == LLMProvider.GEMINI:
        logger.info(f"Creating Gemini LLM instance: model={config.model_name}, base_url={config.base_url}")
        return GeminiLLM(config)

    raise ValueError(f"未知的 LLM Provider: {config.provider}")
