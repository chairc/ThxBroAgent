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

"""PDF图文解析工具 - 基于视觉模型对PDF文档进行逐页图文解析(仅支持URL来源)

渲染方案: pypdfium2(pdfium原生绑定,纯pip依赖,无需poppler等系统库)
时间预算: api主项目MCP调用硬超时120s,逐页解析前检查预算,
超时返回已解析内容+续页引导(page_range),避免单次调用被整体取消
"""
import base64
import logging
import time
from io import BytesIO
from typing import List

import pypdfium2 as pdfium

from ..core.errors import BigModelAPIError, FileLoadError
from ..core.tool_response import error_response
from ..infrastructure.file_source import load_url_bytes, parse_page_range
from .base import ToolDependencies, url_error

logger = logging.getLogger(__name__)

_MAX_PAGES = 20
# 渲染scale≈200dpi,兼顾识别精度与请求体大小
_RENDER_SCALE = 200 / 72
# 单次调用解析时间预算(秒),预留结果组装与网络返回余量
_TIME_BUDGET_SECONDS = 90.0


def register_pdf_parse(mcp, deps: ToolDependencies):
    @mcp.tool()
    async def pdf_multimodal_parse(
        pdf_source: str,
        prompt: str = "请解析这个PDF文档的内容，提取文字和图表信息",
        page_range: str = "",
    ) -> str:
        """PDF图文解析工具，对PDF文档进行逐页图文解析。仅支持PDF的URL方式传入。

            适用场景：
            - 用户上传PDF文件并要求提取内容
            - 需要解析PDF中的文字、图表、表格

        Args:
            pdf_source: PDF文件的URL地址（如附件的OSS地址/key字段），仅支持URL方式传入
            prompt: 对PDF内容的解析要求，默认为提取文字和图表信息
            page_range: 页码范围(从1开始,含边界)，如"1-10"/"3"/"5-"。
                        默认解析前20页；文档较长或超时中断时，按结果中的提示用此参数继续解析剩余页

        Returns:
            PDF文档的逐页解析结果文本
        """
        if (err := url_error(pdf_source)) is not None:
            return err

        try:
            file_bytes, _ = await load_url_bytes(pdf_source)
        except FileLoadError as e:
            logger.error(f"Failed to download PDF file: {e}")
            return error_response(f"PDF下载失败: {str(e)}")

        try:
            total_pages = _get_page_count(file_bytes)
            if total_pages == 0:
                return error_response("PDF无有效页面，可能文件损坏或为空")
        except Exception as e:
            logger.error(f"Failed to open PDF: {e}")
            return error_response(f"PDF文件解析失败: {str(e)}")

        try:
            start, end = parse_page_range(page_range, total_pages, _MAX_PAGES)
        except ValueError as e:
            return error_response(str(e))

        try:
            started_at = time.monotonic()
            page_images = _render_pdf_pages(file_bytes, start, end)
            all_results = []
            for offset, img_b64 in enumerate(page_images):
                if time.monotonic() - started_at > _TIME_BUDGET_SECONDS:
                    # 时间预算保护: 返回已解析内容并引导续页,避免超出调用方超时窗口
                    parsed = start + offset
                    all_results.append(
                        f"\n[时间保护: 已解析至第{parsed}页(共{total_pages}页)，"
                        f"请用 page_range=\"{parsed + 1}-{total_pages}\" 继续解析剩余页]"
                    )
                    logger.warning(f"PDF parsing hit the time budget: {total_pages} pages total, parsed through page {parsed}")
                    break
                page_no = start + offset + 1
                result = await deps.client.vl_chat(
                    prompt=f"这是PDF文档第{page_no}页的内容。{prompt}",
                    image_base64_list=[img_b64],
                )
                all_results.append(f"=== 第{page_no}页 ===\n{result}")

            if not all_results:
                return error_response("指定页码范围未解析出内容")

            if end < total_pages and "[时间保护" not in all_results[-1]:
                all_results.append(f"\n[注: 文档共{total_pages}页，本次解析第{start + 1}-{end}页]")
            return "\n\n".join(all_results)
        except BigModelAPIError as e:
            logger.error(f"PDF parse API failed: {e}")
            return error_response(f"PDF解析失败: {str(e)}")
        except Exception as e:
            logger.error(f"PDF parsing failed: {e}")
            return error_response(f"PDF解析失败: {str(e)}")

    return pdf_multimodal_parse


def _get_page_count(pdf_bytes: bytes) -> int:
    """获取PDF总页数(无效文件抛异常由调用方处理)"""
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        return len(pdf)
    finally:
        pdf.close()


def _render_pdf_pages(pdf_bytes: bytes, start: int, end: int) -> List[str]:
    """将PDF指定页窗口渲染为PNG的base64列表[start, end)为0-based"""
    images_b64: List[str] = []
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        for page_index in range(start, end):
            page = pdf[page_index]
            try:
                bitmap = page.render(scale=_RENDER_SCALE)
                try:
                    pil_image = bitmap.to_pil()
                    buf = BytesIO()
                    pil_image.save(buf, format="PNG")
                    images_b64.append(base64.b64encode(buf.getvalue()).decode("utf-8"))
                finally:
                    bitmap.close()
            finally:
                page.close()
    finally:
        pdf.close()
    return images_b64
