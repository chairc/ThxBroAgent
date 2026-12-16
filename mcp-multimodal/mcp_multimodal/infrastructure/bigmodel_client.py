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

"""BigModel API 客户端。

封装视觉理解、视频理解、OCR、ASR 与图像生成能力，HTTP 传输与重试由
``HttpClient`` 承担，本模块只负责请求构造与响应解析。
"""
import base64
from typing import Any, Dict, List, Optional

from ..config import MultimodalConfig
from ..core.errors import BigModelAPIError
from ..core.request_context import get_request_api_key
from .http_client import DEFAULT_TIMEOUT_SECONDS, HttpClient

VIDEO_TIMEOUT_SECONDS = 110.0


class BigModelClient:
    """智谱 BigModel API 客户端。"""

    def __init__(self, config: MultimodalConfig, http_client: Optional[HttpClient] = None) -> None:
        self._config = config
        self._http = http_client or HttpClient()

    @property
    def config(self) -> MultimodalConfig:
        return self._config

    @property
    def base_url(self) -> str:
        return self._config.base_url.rstrip("/")

    @property
    def chat_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    @property
    def images_url(self) -> str:
        return f"{self.base_url}/images/generations"

    @property
    def ocr_url(self) -> str:
        return f"{self.base_url}/files/ocr"

    async def aclose(self) -> None:
        """关闭共享 HTTP 客户端，由服务关闭阶段调用。"""
        await self._http.aclose()

    def _resolve_api_key(self) -> str:
        """解析当前请求应使用的 API Key。

        优先级: 请求头/URL query（由 ApiKeyASGIMiddleware 注入 ContextVar）
                > 配置文件/环境变量中的 MULTIMODAL_API_KEY
        """
        return get_request_api_key() or self._config.api_key

    def _build_json_headers(self) -> Dict[str, str]:
        """构建 JSON 请求头，API Key 动态解析以支持 per-request 鉴权。"""
        return {
            "Authorization": f"Bearer {self._resolve_api_key()}",
            "Content-Type": "application/json",
        }

    def _build_auth_header(self) -> Dict[str, str]:
        """构建仅含 Authorization 的请求头（用于 multipart 上传等场景）。"""
        return {"Authorization": f"Bearer {self._resolve_api_key()}"}

    @staticmethod
    def build_image_content(
        image_url: Optional[str] = None, image_base64: Optional[str] = None
    ) -> Dict[str, Any]:
        if image_url:
            return {"type": "image_url", "image_url": {"url": image_url}}
        if image_base64:
            return {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{image_base64}"},
            }
        raise ValueError("image_url和image_base64至少提供一个")

    @staticmethod
    def _extract_chat_text(result: Dict[str, Any], scene: str) -> str:
        """从 chat/completions 响应中提取模型回复文本。"""
        choices = result.get("choices", [])
        if not choices:
            raise BigModelAPIError(f"{scene}API返回空结果，模型未生成内容")
        content = choices[0].get("message", {}).get("content", "")
        if not content or not content.strip():
            raise BigModelAPIError(f"{scene}API返回空内容，模型可能无法处理该输入")
        return content

    async def vl_chat(
        self,
        prompt: str,
        image_urls: Optional[List[str]] = None,
        image_base64_list: Optional[List[str]] = None,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """视觉理解对话。"""
        content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
        if image_urls:
            for url in image_urls:
                content.append(self.build_image_content(image_url=url))
        if image_base64_list:
            for b64 in image_base64_list:
                content.append(self.build_image_content(image_base64=b64))

        payload = {
            "model": model or self._config.vl_model,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": max_tokens or self._config.max_tokens,
            "temperature": self._config.temperature,
        }
        result = await self._http.post_json(
            self.chat_url,
            self._build_json_headers(),
            payload,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        return self._extract_chat_text(result, "视觉理解")

    async def video_chat(
        self,
        prompt: str,
        video_url: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """视频理解对话（video_url content 类型）。"""
        payload = {
            "model": model or self._config.vl_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "video_url", "video_url": {"url": video_url}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "max_tokens": max_tokens or self._config.max_tokens,
            "temperature": self._config.temperature,
        }
        result = await self._http.post_json(
            self.chat_url,
            self._build_json_headers(),
            payload,
            timeout=VIDEO_TIMEOUT_SECONDS,
        )
        return self._extract_chat_text(result, "视频分析")

    async def ocr_extract(
        self,
        file_bytes: bytes,
        filename: str,
        language_type: str = "CHN_ENG",
        probability: bool = False,
    ) -> str:
        """OCR 文字提取。"""
        form_fields = {
            "tool_type": "hand_write",
            "language_type": language_type,
            "probability": str(probability).lower(),
        }
        result = await self._http.post_bytes(
            self.ocr_url,
            self._build_auth_header(),
            file_bytes,
            filename,
            form_fields,
        )
        words_result = result.get("words_result", [])
        if not words_result:
            return "OCR未识别到文字内容"
        lines = [item.get("words", "") for item in words_result]
        return "\n".join(lines)

    async def asr_transcribe(self, audio_bytes: bytes, model: Optional[str] = None) -> str:
        """语音转文本。"""
        payload = {
            "model": model or self._config.asr_model,
            "file": base64.b64encode(audio_bytes).decode("utf-8"),
        }
        result = await self._http.post_json(
            f"{self.base_url}/asr",
            self._build_json_headers(),
            payload,
        )
        return result.get("text", "")

    async def image_generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        size: str = "1024x1024",
    ) -> str:
        """图像生成。"""
        payload = {
            "model": model or self._config.image_model,
            "prompt": prompt,
            "size": size,
        }
        result = await self._http.post_json(
            self.images_url,
            self._build_json_headers(),
            payload,
        )
        data_list = result.get("data", [])
        if not data_list:
            raise BigModelAPIError("图像生成失败，API未返回结果")
        return data_list[0].get("url", "")
