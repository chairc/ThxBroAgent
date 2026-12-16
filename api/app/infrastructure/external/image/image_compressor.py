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

"""用户图片附件压缩器(多模态直发LLM前置处理)

职责: 将OSS下载的原始图片字节压缩为LLM友好的data URL(data:image/jpeg;base64,...),
控制单图体积(宽度上限+JPEG有损压缩),避免少数大图占满上下文预算。

依赖策略(与playwright_browser._take_view_screenshot一致):
- Pillow为可选依赖: 可用时缩放+转JPEG(最优);
- 不可用时降级透传原图(仅限_FALLBACK_MAX_BYTES内),超出则放弃该图(返回None),
  附件仍以路径文本引用,LLM可回退视觉MCP工具路径,不阻塞主流程。
"""
import base64
import io
import logging
from typing import TYPE_CHECKING, Optional

from app.domain.files.media.image_types import (
    is_llm_safe_image_mime,  # noqa: F401  兼容再导出: 测试断言与领域层为同一函数对象
    is_supported_image,  # noqa: F401  兼容再导出: 测试断言与领域层为同一函数对象
)

if TYPE_CHECKING:
    from PIL import Image  # 仅类型标注引用(PIL为运行时可选依赖, 函数内惰性导入)

logger = logging.getLogger(__name__)

# 压缩后图片最大宽度(像素): 视觉模型tile计费随分辨率增长,1280覆盖主流场景
_MAX_WIDTH = 1280
# JPEG压缩质量: 75为质量/体积均衡点(浏览器截图同档)
_JPEG_QUALITY = 75
# PIL不可用时的原图透传上限(字节): 超出放弃该图,防大图直发撑爆请求体
_FALLBACK_MAX_BYTES = 4 * 1024 * 1024

# 魔数→MIME映射(PIL不可用透传时保证data URL的MIME准确)
_MAGIC_MIME_MAP = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"RIFF", "image/webp"),  # RIFF....WEBP
)


# 截图单图字节预算(cbfaf8d7): base64膨胀4/3后~683KB, 压制请求体防中间设备
# 截断(截断的JSON到达网关即"Invalid base64 data"400中断会话)
SCREENSHOT_MAX_BYTES = 512 * 1024
# 预算压缩质量阶梯(逐级有损): 质量降到底仍超预算则宽度折半再走一轮
_JPEG_QUALITY_LADDER = (60, 40, 25)


def jpeg_bytes_within_budget(
        img: "Image.Image",
        max_bytes: int = SCREENSHOT_MAX_BYTES,
        max_width: int = _MAX_WIDTH,
) -> bytes:
    """将PIL图片压缩到字节预算内(质量阶梯+宽度折半), 返回JPEG字节

    优先限宽(max_width), 质量阶梯逐级有损; 全部档位仍超预算则宽度折半
    重走阶梯(视觉模型tile随分辨率计费, 降分辨率同时降token); 尺寸触底
    (≤320px)仍超预算时返回最后结果(极小概率, 保证不失败——调用方宁可
    发一张略超预算的图, 体积上限仍有LLM网关自愈兜底)。

    Args:
        img: 图片数据
        max_bytes: 最大字节数
        max_width: 最大宽度
    """
    import io as _io
    from PIL import Image  # 可选依赖惰性导入(与compress_image_to_data_url同策略)

    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
    img = img.convert("RGB")
    current_width = img.width
    output = b""
    while True:
        for quality in _JPEG_QUALITY_LADDER:
            buffer = _io.BytesIO()
            img.save(buffer, format="JPEG", quality=quality)
            output = buffer.getvalue()
            if len(output) <= max_bytes:
                return output
        if current_width <= 320:
            return output  # 尺寸触底兜底: 返回最小档产物, 不因压缩失败丢弃截图
        current_width = max(320, current_width // 2)
        ratio = current_width / img.width
        img = img.resize((current_width, int(img.height * ratio)), Image.LANCZOS)


def _sniff_mime(image_bytes: bytes) -> Optional[str]:
    """按魔数嗅探栅格MIME类型;无法识别返回None(不伪造MIME,防非图片字节直发LLM)"""
    for magic, mime in _MAGIC_MIME_MAP:
        if image_bytes.startswith(magic):
            if mime == "image/webp" and image_bytes[8:12] != b"WEBP":
                continue
            return mime
    return None


def compress_image_to_data_url(
        image_bytes: bytes,
        max_width: int = _MAX_WIDTH,
) -> Optional[str]:
    """压缩图片字节并构建data URL

    Args:
        image_bytes: 原始图片字节(OSS下载)
        max_width: 压缩后最大宽度(像素)

    Returns:
        data URL字符串;压缩失败且魔数无法印证时返回None(调用方跳过该图)
        注: 压缩成功的输出恒为image/jpeg;降级透传的MIME以魔数印证为准,
        声明MIME不作依据(防SVG/误标字节直发LLM,会话4e380a3a根因)
    """
    if not image_bytes:
        return None
    try:
        from PIL import Image
    except ImportError:
        # PIL不可用降级: 仅魔数印证的栅格图透传(限幅);SVG/损坏字节等
        # 无法印证的一律放弃,防不安全MIME直发LLM(会话4e380a3a根因)
        if len(image_bytes) > _FALLBACK_MAX_BYTES:
            logger.warning(
                f"Image compression fallback passthrough exceeds limit ({len(image_bytes)} bytes > "
                f"{_FALLBACK_MAX_BYTES}), skipping this image"
            )
            return None
        mime = _sniff_mime(image_bytes)
        if mime is None:
            return None
        return f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"

    try:
        img = Image.open(io.BytesIO(image_bytes))
        # GIF取首帧;P模式(调色板)转RGB保证JPEG编码可行
        img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / img.width
            img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=_JPEG_QUALITY)
        return f"data:image/jpeg;base64,{base64.b64encode(buffer.getvalue()).decode('ascii')}"
    except Exception as e:
        # 损坏图片(含PIL的SyntaxError/DecompressionBombError等)/不支持的编码:
        # 仅魔数印证的栅格图降级透传(限幅),SVG/XML/损坏字节等无法印证的
        # 一律放弃(返回None),不因单图失败阻塞整批附件(调用方有路径文本兜底)
        logger.warning(f"Image compression failed ({type(e).__name__}: {e}), attempting magic-number-verified passthrough")
        if len(image_bytes) > _FALLBACK_MAX_BYTES:
            return None
        mime = _sniff_mime(image_bytes)
        if mime is None:
            return None
        return f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"


class ImageCompressorAdapter:
    """`IImageCompressor` 的基础设施实现适配器"""

    def compress_image_to_data_url(self, raw: bytes) -> Optional[str]:
        """把图片字节压缩为 data URL

        Args:
            raw: 原始图片字节

        Returns:
            data URL；压缩失败时返回 None
        """
        return compress_image_to_data_url(raw)