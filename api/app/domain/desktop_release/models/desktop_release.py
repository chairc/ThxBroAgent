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

"""桌面端发布记录领域模型(AV轮版本管理)

设计要点:
- 一条记录对应一次EXE安装包发布(版本号全局唯一); 安装包本体经
  FileService上传对象存储(files表登记), 本模型仅持有file_id与对象键,
  桌面端启动时经匿名latest-release端点比对版本引导升级
- file_url保留字段用于兼容与调试; 接口返回时按file_id现签预签名URL,
  避免私有桶直链过期
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class DesktopRelease(BaseModel):
    """桌面端发布记录(一次EXE版本发布)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 记录id(UUID)
    version: str                                             # 版本号(x.y.z语义化版本)
    notes: str = ""                                          # 发布说明(升级引导时展示)
    file_id: str = ""                                        # 安装包文件id(关联files表)
    file_url: str = ""                                       # 对象键/历史直链(接口读取时现签)
    filename: str = ""                                       # 原始文件名(如 app-desktop-Setup-x.y.z.exe)
    file_size: int = 0                                       # 安装包大小(字节)
    created_at: datetime = Field(default_factory=datetime.now)  # 发布时间(latest判定依据)
