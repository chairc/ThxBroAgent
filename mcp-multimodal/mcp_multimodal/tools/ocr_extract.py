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

"""OCR文字提取工具 - 基于BigModel OCR服务提取图片中的文字(仅支持URL来源)"""
import logging

from ..core.errors import BigModelAPIError, FileLoadError
from ..core.tool_response import error_response
from ..infrastructure.file_source import load_url_bytes
from .base import ToolDependencies, url_error

logger = logging.getLogger(__name__)


def register_ocr_extract(mcp, deps: ToolDependencies):
    @mcp.tool()
    async def ocr_extract(
        image_source: str,
        language_type: str = "CHN_ENG",
    ) -> str:
        """OCR文字提取工具，从图片中识别和提取文字内容。仅支持图片URL方式传入。

            适用场景：
            - 用户上传图片并要求提取其中的文字
            - 需要识别文档扫描件、截图中的文字内容

        Args:
            image_source: 图片的URL地址（如附件的OSS地址/key字段），仅支持URL方式传入
            language_type: 识别语言类型，默认中英混合(CHN_ENG)，可选: ENG/JAP/KOR/FRE/SPA/POR/GER/ITA/RUS等

        Returns:
            图片中识别出的文字内容
        """
        if (err := url_error(image_source)) is not None:
            return err

        try:
            file_bytes, filename = await load_url_bytes(image_source)
            result = await deps.client.ocr_extract(
                file_bytes=file_bytes,
                filename=filename,
                language_type=language_type,
            )
            return result
        except FileLoadError as e:
            logger.error(f"Failed to download OCR image: {e}")
            return error_response(f"图片下载失败: {str(e)}")
        except BigModelAPIError as e:
            logger.error(f"OCR API failed: {e}")
            return error_response(f"OCR文字提取失败: {str(e)}")
        except Exception as e:
            logger.error(f"OCR text extraction error: {e}")
            return error_response(f"OCR文字提取失败: {str(e)}")

    return ocr_extract
