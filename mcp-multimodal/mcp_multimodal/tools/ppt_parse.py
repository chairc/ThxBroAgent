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

"""PPT图文解析工具 - 基于视觉模型对PPT文档进行逐页图文解析(仅支持URL来源)

策略:
- 含图幻灯片: 图文一并交给视觉模型解析(每页最多3张图,控制请求体大小)
- 纯文本幻灯片: 直接返回提取文本,不消耗视觉模型调用
- 时间预算: api主项目MCP调用硬超时120s,超时返回已解析内容+续页引导
"""
import base64
import logging
import time
from io import BytesIO
from typing import List

from ..core.errors import BigModelAPIError, FileLoadError
from ..core.tool_response import error_response
from ..infrastructure.file_source import load_url_bytes, parse_page_range
from .base import ToolDependencies, url_error

logger = logging.getLogger(__name__)

_MAX_SLIDES = 30
_MAX_IMAGES_PER_SLIDE = 3
# 单次调用解析时间预算(秒),预留结果组装与网络返回余量
_TIME_BUDGET_SECONDS = 90.0


def register_ppt_parse(mcp, deps: ToolDependencies):
    @mcp.tool()
    async def ppt_multimodal_parse(
        ppt_source: str,
        prompt: str = "请解析这个PPT文档的内容，提取文字和图表信息",
        page_range: str = "",
    ) -> str:
        """PPT图文解析工具，对PPT文档进行逐页图文解析。仅支持PPTX的URL方式传入。

            适用场景：
            - 用户上传PPT文件并要求提取内容
            - 需要解析PPT中的文字、图表、幻灯片

        Args:
            ppt_source: PPT文件的URL地址（如附件的OSS地址/key字段），仅支持URL方式传入。
                        支持PPTX格式
            prompt: 对PPT内容的解析要求，默认为提取文字和图表信息
            page_range: 页码范围(从1开始,含边界)，如"1-10"/"3"/"5-"。
                        默认解析前30页；文档较长或超时中断时，按结果中的提示用此参数继续解析剩余页

        Returns:
            PPT文档的逐页解析结果文本
        """
        if (err := url_error(ppt_source)) is not None:
            return err

        try:
            file_bytes, _ = await load_url_bytes(ppt_source)
        except FileLoadError as e:
            logger.error(f"Failed to download PPT file: {e}")
            return error_response(f"PPT下载失败: {str(e)}")

        try:
            slides_data = _extract_ppt_slides(file_bytes)
        except Exception as e:
            logger.error(f"PPT slide extraction error: {e}")
            return error_response(f"PPT解析失败: {str(e)}")

        total_slides = len(slides_data)
        if total_slides == 0:
            return error_response("PPT解析失败，无法提取幻灯片内容")

        try:
            start, end = parse_page_range(page_range, total_slides, _MAX_SLIDES)
        except ValueError as e:
            return error_response(str(e))

        try:
            started_at = time.monotonic()
            all_results = []
            for page_index in range(start, end):
                if time.monotonic() - started_at > _TIME_BUDGET_SECONDS:
                    # 时间预算保护: 返回已解析内容并引导续页,避免超出调用方超时窗口
                    parsed = page_index
                    all_results.append(
                        f"\n[时间保护: 已解析至第{parsed}页(共{total_slides}页)，"
                        f"请用 page_range=\"{parsed + 1}-{total_slides}\" 继续解析剩余页]"
                    )
                    logger.warning(f"PPT parsing hit the time budget: {total_slides} pages total, parsed through page {parsed}")
                    break

                slide_info = slides_data[page_index]
                page_no = page_index + 1
                slide_prompt = f"这是PPT文档第{page_no}页的内容。{prompt}"
                images = slide_info.get("images_base64") or []
                slide_text = slide_info.get("text", "")

                if images:
                    text_hint = f"\n幻灯片文本内容:\n{slide_text}" if slide_text.strip() else ""
                    result = await deps.client.vl_chat(
                        prompt=f"{slide_prompt}{text_hint}",
                        image_base64_list=images,
                    )
                elif slide_text.strip():
                    # 纯文本幻灯片直接返回提取文本,无需视觉模型
                    result = f"(文本幻灯片)\n{slide_text}"
                else:
                    result = "无可提取内容"

                all_results.append(f"=== 第{page_no}页 ===\n{result}")

            if not all_results:
                return error_response("指定页码范围未解析出内容")

            if end < total_slides and "[时间保护" not in all_results[-1]:
                all_results.append(f"\n[注: 文档共{total_slides}页，本次解析第{start + 1}-{end}页]")
            return "\n\n".join(all_results)
        except BigModelAPIError as e:
            logger.error(f"PPT parse API failed: {e}")
            return error_response(f"PPT解析失败: {str(e)}")
        except Exception as e:
            logger.error(f"PPT parsing failed: {e}")
            return error_response(f"PPT解析失败: {str(e)}")

    return ppt_multimodal_parse


def _extract_ppt_slides(ppt_bytes: bytes) -> List[dict]:
    """从PPT二进制数据中提取每页的文字和图片(每页收集多张图片,上限3张)"""
    from PIL import Image as PILImage
    from pptx import Presentation

    prs = Presentation(BytesIO(ppt_bytes))
    slides_data = []

    for slide in prs.slides:
        text_parts = []
        images_b64 = []

        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        text_parts.append(text)

            if shape.shape_type == 13 and len(images_b64) < _MAX_IMAGES_PER_SLIDE:
                try:
                    img = PILImage.open(BytesIO(shape.image.blob))
                    buf = BytesIO()
                    img.save(buf, format="PNG")
                    images_b64.append(base64.b64encode(buf.getvalue()).decode("utf-8"))
                except Exception:
                    continue

        slides_data.append({
            "text": "\n".join(text_parts),
            "images_base64": images_b64,
        })

    return slides_data
