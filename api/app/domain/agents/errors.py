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

"""Agent 领域异常

领域层工具对外失败时抛出的业务异常，由接口层映射为统一响应体；
基类 `DomainError` 定义在 `app.domain.errors`，`str(e)` 恒返回用户可读原因。
"""
from app.domain.errors import DomainError


class ToolNotFoundError(DomainError):
    """工具或其依赖资源不存在"""

    def __init__(self, msg: str = "工具不存在") -> None:
        super().__init__(msg=msg, code=404, status_code=404)


class AgentServiceError(DomainError):
    """Agent 依赖服务初始化或调用失败"""

    def __init__(self, msg: str = "Agent 服务异常") -> None:
        super().__init__(msg=msg, code=500, status_code=500)
