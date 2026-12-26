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

"""嵌入服务: 将文本转为向量(支持Ollama + 扩展接口)

设计要点:
- 通过配置支持不同嵌入提供商
- 全局默认嵌入模型 + 知识库级别覆盖
- 嵌入失败不影响主链路(降级返回None)
- 可选缓存(Cosine相似度场景下缓存高频查询)

配置方式(通过.env或config.yaml):
  EMBEDDING_PROVIDER=ollama
  EMBEDDING_OLLAMA_BASE_URL=http://ollama:11434
  EMBEDDING_OLLAMA_MODEL=bge-m3
  EMBEDDING_DIM=768
"""
import json
import logging
from typing import List, Optional

import httpx

from app.core.config import (
    DEFAULT_EMBEDDING_DIM,
    DEFAULT_EMBEDDING_OLLAMA_BASE_URL,
    DEFAULT_EMBEDDING_OLLAMA_MODEL,
)

logger = logging.getLogger(__name__)


class EmbeddingService:
    """嵌入服务(文本→向量)"""

    def __init__(
            self,
            provider: str = "ollama",
            ollama_base_url: str = DEFAULT_EMBEDDING_OLLAMA_BASE_URL,
            default_model: str = DEFAULT_EMBEDDING_OLLAMA_MODEL,
            default_dim: int = DEFAULT_EMBEDDING_DIM,
            timeout: float = 30.0,
    ) -> None:
        """
        Args:
            provider: 嵌入提供商(ollama / openai / ...)
            ollama_base_url: Ollama API基地址
            default_model: 默认嵌入模型名
            default_dim: 默认向量维度
            timeout: HTTP超时(秒)
        """
        self._provider = provider
        self._ollama_base_url = ollama_base_url.rstrip("/")
        self._default_model = default_model
        self._default_dim = default_dim
        self._timeout = timeout

    async def embed(
            self,
            text: str,
            model: Optional[str] = None,
    ) -> Optional[List[float]]:
        """将单段文本转为向量

        Args:
            text: 输入文本
            model: 嵌入模型(空=用默认)

        Returns:
            向量列表(None=嵌入失败)
        """
        if not text or not text.strip():
            return None

        try:
            if self._provider == "ollama":
                return await self._ollama_embed(text, model or self._default_model)
            elif self._provider == "openai":
                return await self._openai_embed(text, model or self._default_model)
            else:
                logger.warning(f"Unsupported embedding provider: {self._provider}")
                return None
        except Exception as e:
            logger.warning(f"Embedding failed (text={text[:50]}): {e}")
            return None

    async def embed_batch(
            self,
            texts: List[str],
            model: Optional[str] = None,
    ) -> List[Optional[List[float]]]:
        """批量嵌入

        Args:
            texts: 输入文本列表
            model: 嵌入模型

        Returns:
            向量列表(每项对应一个输入, None=该项嵌入失败)
        """
        if not texts:
            return []

        try:
            if self._provider == "ollama":
                return await self._ollama_embed_batch(texts, model or self._default_model)
            else:
                # 单条串行兜底
                results = []
                for t in texts:
                    v = await self.embed(t, model)
                    results.append(v)
                return results
        except Exception as e:
            logger.warning(f"Batch embedding failed: {e}")
            return [None] * len(texts)

    async def _ollama_embed(
            self,
            text: str,
            model: str,
    ) -> Optional[List[float]]:
        """Ollama embeddings API 单条"""
        url = f"{self._ollama_base_url}/api/embeddings"
        payload = {
            "model": model,
            "prompt": text,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data.get("embedding")

    async def _ollama_embed_batch(
            self,
            texts: List[str],
            model: str,
    ) -> List[Optional[List[float]]]:
        """Ollama embeddings API 批量"""
        # Ollama /api/embed (注意: 复数形式, 支持批量)
        url = f"{self._ollama_base_url}/api/embed"
        payload = {
            "model": model,
            "input": texts,
        }
        async with httpx.AsyncClient(timeout=self._timeout * 2) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        embeddings = data.get("embeddings", [])
        # 对齐输入顺序
        result: List[Optional[List[float]]] = []
        for i in range(len(texts)):
            if i < len(embeddings):
                result.append(embeddings[i])
            else:
                result.append(None)
        return result

    async def _openai_embed(
            self,
            text: str,
            model: str,
    ) -> Optional[List[float]]:
        """OpenAI兼容的嵌入API(如one-api/proxy)"""
        url = f"{self._ollama_base_url}/v1/embeddings"
        payload = {
            "model": model,
            "input": text,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        try:
            return data["data"][0]["embedding"]
        except (KeyError, IndexError):
            logger.warning(f"Unexpected OpenAI embedding response format: {json.dumps(data, ensure_ascii=False)[:200]}")
            return None