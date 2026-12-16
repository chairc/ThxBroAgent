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

"""健康状态模型。

定义依赖组件的健康状态与检查结果结构。
"""
from pydantic import BaseModel, Field


class HealthStatus(BaseModel):
    """健康检查状态"""
    service: str = Field(default="", description="健康检查对应的服务名字")
    status: str = Field(default="", description="健康检查状态，支持ok表示正常, error表示出错")
    details: str = Field(default="", description="出错时的详情提示")
