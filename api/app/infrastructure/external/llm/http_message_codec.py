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

"""LLM HTTP 适配器共用工具。

用于 OpenAI / Anthropic / Gemini 适配器的消息内容解析：文本拼接、图片拆解、
工具参数 JSON 解析，以及图片被网关拒绝时的降档与剥离兜底，
避免各套实现分别处理 OpenAI 格式细节。
"""
import base64
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def extract_text(content: Any) -> str:
    """提取 OpenAI content 中的纯文本

    Args:
        content: 字符串或内容块列表
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    texts: List[str] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get("type") in ("text", "input_text"):
            texts.append(str(part.get("text") or ""))
    return "\n".join(text for text in texts if text)


def extract_images(content: Any) -> List[Tuple[str, Any]]:
    """提取 OpenAI content 中的图片

    支持 data URL（base64 内联）与 http(s) URL 两种形态。

    Args:
        content: 字符串或内容块列表

    Returns:
        (media_type, payload) 列表；base64 形态 payload 为原始字节，URL 形态为字符串
    """
    if not isinstance(content, list):
        return []
    images: List[Tuple[str, Any]] = []
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "image_url":
            continue
        url_value = part.get("image_url")
        url = url_value.get("url") if isinstance(url_value, dict) else str(url_value or "")
        if not url:
            continue
        if url.startswith("data:") and ";base64," in url:
            header, encoded = url.split(";base64,", 1)
            media_type = header[5:] or "image/png"
            try:
                images.append((media_type, base64.b64decode(encoded)))
            except (ValueError, TypeError) as e:
                logger.warning("Failed to decode inline image, skipped: %s", e)
        else:
            images.append(("", url))
    return images


def tool_arguments_dict(raw_arguments: Any) -> Dict[str, Any]:
    """把工具调用参数字符串解析为字典

    Args:
        raw_arguments: JSON 字符串或已是字典的参数
    """
    if isinstance(raw_arguments, dict):
        return raw_arguments
    text = str(raw_arguments or "").strip()
    if not text:
        return {}
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        logger.warning("Tool call arguments are not valid JSON, wrapped as raw text")
        return {"raw": text}
    return value if isinstance(value, dict) else {"value": value}


# 图片被网关拒绝的语义标记：体积/解码类优先判定，
# 避免把传输/体积问题误判为“模型不支持图片”而永久剥离会话能力
_IMAGE_SIZE_REJECT_MARKERS = (
    "invalid base64", "too large", "max allowed size", "image size",
    "request too large", "payload too large", "invalid image",
    "could not process image", "unable to process image", "image too large",
)

_IMAGE_CAPABILITY_REJECT_MARKERS = (
    "image_url", "image data", "image input", "not support image",
    "images are not supported", "image is not supported", "multimodal",
)

_IMAGE_DOWNSCALE_MAX_BYTES = 256 * 1024

_IMAGE_DOWNSCALE_MAX_WIDTH = 640


def contains_image_url(messages: List[Dict[str, Any]]) -> bool:
    """请求中是否存在 image_url 块

    Args:
        messages: OpenAI 格式消息列表

    Returns:
        存在图片块返回 True
    """
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list):
            continue
        if any(isinstance(item, dict) and item.get("type") == "image_url" for item in content):
            return True
    return False


def classify_image_rejection(error_message: str) -> Optional[str]:
    """判定 image_url 被拒的语义档位

    Args:
        error_message: 网关错误消息

    Returns:
        "size"：体积/解码类（先降档重压缩）；
        "capability"：模型/路由不支持图片（剥离图片）；
        None：非图片侧错误
    """
    message = (error_message or "").lower()
    if any(marker in message for marker in _IMAGE_SIZE_REJECT_MARKERS):
        return "size"
    if any(marker in message for marker in _IMAGE_CAPABILITY_REJECT_MARKERS):
        return "capability"
    return None


def strip_image_url_blocks(
        messages: List[Dict[str, Any]],
        replacement_text: str = "[image removed: rejected by gateway, retrying without images]",
) -> List[Dict[str, Any]]:
    """把消息中的 image_url 块替换为文本标记，供图片被拒后的降级重发

    浅拷贝修改，不污染调用方记忆本体；纯字符串 content 原样保留。

    Args:
        messages: OpenAI 格式消息列表
        replacement_text: 图片块被替换后的文本

    Returns:
        替换后的消息列表；无图片块时返回原列表
    """
    stripped: Optional[List[Dict[str, Any]]] = None
    for idx, message in enumerate(messages):
        content = message.get("content")
        if not isinstance(content, list):
            continue
        new_content = []
        modified = False
        for item in content:
            if isinstance(item, dict) and item.get("type") == "image_url":
                modified = True
                new_content.append({"type": "text", "text": replacement_text})
                continue
            new_content.append(item)
        if modified:
            if stripped is None:
                stripped = list(messages)
            patched = dict(message)
            patched["content"] = new_content
            stripped[idx] = patched
    return stripped if stripped is not None else messages


def _try_downscale_data_url(url: str, max_bytes: int, max_width: int) -> Optional[str]:
    """单张 data URL 图片降档重压缩；无法处理（非图/无 PIL/解码失败）返回 None

    Args:
        url: data URL 图片
        max_bytes: 压缩后体积上限
        max_width: 压缩后最大宽度
    """
    import io as _io

    try:
        from PIL import Image

        from app.infrastructure.external.image.image_compressor import (
            jpeg_bytes_within_budget,
        )
        _, _, b64 = url.partition(",")
        image = Image.open(_io.BytesIO(base64.b64decode(b64)))
        compressed = jpeg_bytes_within_budget(image, max_bytes=max_bytes, max_width=max_width)
        return "data:image/jpeg;base64," + base64.b64encode(compressed).decode("ascii")
    except Exception:
        return None


def downscale_image_url_blocks(
        messages: List[Dict[str, Any]],
        max_bytes: int = _IMAGE_DOWNSCALE_MAX_BYTES,
        max_width: int = _IMAGE_DOWNSCALE_MAX_WIDTH,
        replacement_text: str = "[image removed: size rejected by gateway, downscale unavailable]",
) -> List[Dict[str, Any]]:
    """请求副本内图片降档重压缩（体积类拒图的中间档）

    可压缩图→半预算/半宽 JPEG 重编码；无法降档图→剥离为文本标记。
    浅拷贝修改，不污染调用方记忆本体。

    Args:
        messages: OpenAI 格式消息列表
        max_bytes: 压缩后体积上限
        max_width: 压缩后最大宽度
        replacement_text: 无法降档时的文本标记

    Returns:
        处理后的消息列表；无图片块时返回原列表
    """
    downscaled: Optional[List[Dict[str, Any]]] = None
    for idx, message in enumerate(messages):
        content = message.get("content")
        if not isinstance(content, list):
            continue
        new_content = []
        modified = False
        for item in content:
            if isinstance(item, dict) and item.get("type") == "image_url":
                url = item.get("image_url", {}).get("url", "")
                rebuilt = _try_downscale_data_url(url, max_bytes, max_width) \
                    if url.startswith("data:image/") else None
                if rebuilt:
                    new_content.append({"type": "image_url", "image_url": {"url": rebuilt}})
                else:
                    new_content.append({"type": "text", "text": replacement_text})
                modified = True
                continue
            new_content.append(item)
        if modified:
            if downscaled is None:
                downscaled = list(messages)
            patched = dict(message)
            patched["content"] = new_content
            downscaled[idx] = patched
    return downscaled if downscaled is not None else messages
