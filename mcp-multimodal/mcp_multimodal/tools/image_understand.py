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

"""图像理解工具 - 基于视觉模型对图片内容进行分析理解(仅支持URL来源)"""
import logging

from ..core.errors import BigModelAPIError
from ..core.tool_response import error_response
from .base import ToolDependencies, url_error

logger = logging.getLogger(__name__)


def register_image_understand(mcp, deps: ToolDependencies):
    @mcp.tool()
    async def vl_image_understand(
        image_source: str,
        prompt: str = "请详细描述这张图片的内容",
    ) -> str:
        """图片视觉理解工具，对图片内容进行分析、描述和问答。仅支持图片URL方式传入。

            适用场景：
            - 用户上传图片并提问（看图回答问题）
            - 需要识别图片中的文字、物体、人物、场景
            - 需要对图片进行内容描述或问答

            不适用场景：
            - 验证自己生成的图表是否正确 → 无需调用，信任代码执行结果即可
            - 纯文本提取 → 使用ocr_extract工具

        Args:
            image_source: 图片的URL地址（如附件的OSS地址/key字段），仅支持URL方式传入
            prompt: 对图片的提问或分析要求，如"描述图片内容"、"图中人员是否佩戴安全帽"

        Returns:
            模型对图片的视觉分析结果文本
        """
        if (err := url_error(image_source)) is not None:
            return err

        try:
            # 图片URL直传模型,由服务端拉取,无需本地下载
            return await deps.client.vl_chat(prompt=prompt, image_urls=[image_source])
        except BigModelAPIError as e:
            logger.error(f"Image understanding API failed: {e}")
            return error_response(f"图像理解失败: {str(e)}")
        except Exception as e:
            logger.error(f"Image understanding error: {e}")
            return error_response(f"图像理解失败: {str(e)}")

    return vl_image_understand
