#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""HTTP 协议适配器共用工具。

用于 Anthropic / Gemini 适配器的消息内容解析：文本拼接、图片拆解与
工具参数 JSON 解析，避免两套实现各自处理 OpenAI 格式细节。
"""
import base64
import json
import logging
from typing import Any, Dict, List, Tuple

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
