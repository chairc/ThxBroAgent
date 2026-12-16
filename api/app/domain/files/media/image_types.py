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

"""图片格式判定纯函数

供领域层多模态链路（工具结果过滤、用户附件与 view_image 守卫）复用；
不含 IO、不依赖 Pillow，实现可安全落在领域层。
"""
# 支持直发LLM的图片扩展名(与附件提示词决策树的图片类清单对齐)
_SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}

# LLM可直发的栅格MIME白名单(与主流多模态LLM校验规则对齐: webp/png/jpeg/gif)
# 降级透传与工具结果图片路径的唯一放行标准;SVG等矢量/文本类一律排除
LLM_SAFE_IMAGE_MIME_TYPES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})


def is_supported_image(filename: str, mime_type: str = "") -> bool:
    """判断附件是否为支持直发LLM的图片(按扩展名或MIME类型)

    SVG等矢量/文本类伪图片显式排除: image/svg+xml虽以image/开头,
    但LLM仅接受栅格格式,直发必400(会话4e380a3a实锤)。
    此类附件保留路径文本引用,由LLM经沙箱间接处理(如浏览器渲染转换)。

    Args:
        filename: 文件名
        mime_type: MIME 类型

    Returns:
        是否为可直发LLM的栅格图片
    """
    name = (filename or "").lower()
    mime = (mime_type or "").lower()
    if name.endswith(".svg") or "svg" in mime:
        return False
    for ext in _SUPPORTED_EXTENSIONS:
        if name.endswith(ext):
            return True
    return mime.startswith("image/")


def is_llm_safe_image_mime(mime_type: str) -> bool:
    """MIME是否在LLM可直发白名单内(工具结果图片等路径的过滤依据)

    Args:
        mime_type: MIME 类型

    Returns:
        是否命中白名单
    """
    return (mime_type or "").lower() in LLM_SAFE_IMAGE_MIME_TYPES
