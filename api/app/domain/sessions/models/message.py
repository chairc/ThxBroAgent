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

"""消息与附件模型。

定义会话消息、角色、附件图片与元数据。
"""
from typing import List

from pydantic import BaseModel, Field


class AttachmentImage(BaseModel):
    """用户消息中的图片附件(多模态直发LLM)

    data_url为压缩后的data:image/...;base64形式,由Runner在附件同步阶段构建。
    仅当主LLM支持图像输入(supports_image_input)时被注入user消息content块,
    生命周期与浏览器截图一致: 当步注入→LLM决策后驱逐→下步重新注入。
    """
    name: str = ""  # 原始文件名(日志追踪用)
    data_url: str = ""  # 压缩后的图片数据URL


class Message(BaseModel):
    """用户传递的消息"""
    message: str = ""  # 用户发送的消息
    attachments: List[str] = Field(default_factory=list)  # 用户发送的附件
    images: List[AttachmentImage] = Field(default_factory=list)  # 图片附件(多模态直发用)
