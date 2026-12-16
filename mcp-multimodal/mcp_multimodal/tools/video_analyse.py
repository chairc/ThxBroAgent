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

"""视频分析工具 - 基于BigModel视觉模型对视频内容进行摘要与关键帧解析(仅支持URL来源)"""
import logging

from ..core.errors import BigModelAPIError
from ..core.tool_response import error_response
from .base import ToolDependencies, url_error

logger = logging.getLogger(__name__)


def register_video_analyse(mcp, deps: ToolDependencies):
    @mcp.tool()
    async def video_analyse(
        video_source: str,
        prompt: str = "请对视频内容进行摘要，提取关键帧信息和主要内容",
    ) -> str:
        """视频分析工具，对视频内容进行摘要分析和关键帧解析。仅支持视频URL方式传入。

            适用场景：
            - 用户上传视频并要求分析内容
            - 需要理解视频画面、提取关键信息

        Args:
            video_source: 视频文件的URL地址（如附件的OSS地址/key字段），仅支持URL方式传入
            prompt: 对视频的分析要求，默认为摘要和关键帧提取

        Returns:
            视频分析结果，包含摘要和关键帧描述
        """
        if (err := url_error(video_source)) is not None:
            return err

        try:
            return await deps.client.video_chat(prompt=prompt, video_url=video_source)
        except BigModelAPIError as e:
            logger.error(f"Video analysis API failed: {e}")
            return error_response(f"视频分析失败: {str(e)}")
        except Exception as e:
            logger.error(f"Video analysis failed: {e}")
            return error_response(f"视频分析失败: {str(e)}")

    return video_analyse
