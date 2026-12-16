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

"""语音转文本工具 - 基于BigModel ASR服务将音频转换为文字(仅支持URL来源)"""
import logging

from ..core.errors import BigModelAPIError, FileLoadError
from ..core.tool_response import error_response
from ..infrastructure.file_source import load_url_bytes
from .base import ToolDependencies, url_error

logger = logging.getLogger(__name__)


def register_speech2text(mcp, deps: ToolDependencies):
    @mcp.tool()
    async def asr_speech2text(
        audio_source: str,
    ) -> str:
        """语音转文本工具(ASR)，将音频文件转换为文字。仅支持音频URL方式传入。

            适用场景：
            - 用户上传音频文件并要求转写为文字
            - 需要识别录音、语音消息中的内容

        Args:
            audio_source: 音频的URL地址（如附件的OSS地址/key字段），仅支持URL方式传入。
                          支持MP3/WAV/M4A/FLAC/OGG/AAC格式

        Returns:
            音频中识别出的文字内容
        """
        if (err := url_error(audio_source)) is not None:
            return err

        try:
            file_bytes, _ = await load_url_bytes(audio_source)
            result = await deps.client.asr_transcribe(audio_bytes=file_bytes)
            return result
        except FileLoadError as e:
            logger.error(f"Failed to download audio file: {e}")
            return error_response(f"音频下载失败: {str(e)}")
        except BigModelAPIError as e:
            logger.error(f"ASR API failed: {e}")
            return error_response(f"语音转文本失败: {str(e)}")
        except Exception as e:
            logger.error(f"Speech-to-text error: {e}")
            return error_response(f"语音转文本失败: {str(e)}")

    return asr_speech2text
