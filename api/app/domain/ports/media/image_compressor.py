#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""图片压缩端口

多模态链路（`view_image`、用户图片附件）通过本协议压缩图片字节，
不直接依赖基础设施的 Pillow 实现。
"""
from typing import Optional, Protocol


class IImageCompressor(Protocol):
    """图片压缩能力"""

    def compress_image_to_data_url(self, raw: bytes) -> Optional[str]:
        """把图片字节压缩为 LLM 可直发的 data URL

        Args:
            raw: 原始图片字节

        Returns:
            data URL；无法解析或压缩失败时返回 None
        """
        ...
