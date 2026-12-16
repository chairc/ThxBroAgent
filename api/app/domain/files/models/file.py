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

"""文件领域模型。

定义文件标识、归属、存储路径与同步状态等业务字段。
"""
import uuid

from pydantic import BaseModel, Field


class File(BaseModel):
    """文件信息Domain模型,用于记录用户上传或生成的文件"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 文件id
    filename: str = ""  # 文件名字
    filepath: str = ""  # 文件路径
    key: str = ""  # 对象存储键(如 files/2026/11/23/<uuid>.pdf),下载时按需生成预签名URL
    extension: str = ""  # 扩展名
    mime_type: str = ""  # mime-type类型
    size: int = 0  # 文件大小，单位为字节
    sync_status: str = "SYNCED"  # SYNCED | SYNCING | PENDING | FAILED | LOST
    source: str = "scan"  # 来源: attachment(步骤/消息附件) | scan(沙箱扫描) | skill(技能文件)
    is_final: bool = True  # 交付物语义: True=最终交付物; False=过程文件(前端折叠展示)
    retry_count: int = 0  # 对象存储同步重试轮次
    last_error: str = ""  # 最近一次同步失败原因(排查+前端提示)
