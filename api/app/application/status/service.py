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

"""系统状态应用服务。

聚合 Postgres、Redis 与 FastAPI 的健康状态，供状态接口与存活探针使用。
"""
import asyncio
from typing import List

from app.domain.ports.health.health_checker import HealthChecker
from app.domain.status.models.health_status import HealthStatus


class StatusService:
    """状态服务，用于检查系统的服务状态"""

    def __init__(self, checkers: List[HealthChecker]) -> None:
        """构造函数，传递所有检查器完成服务初始化"""
        self._checkers = checkers

    async def check_all(self) -> List[HealthStatus]:
        """调用所有检查器发起检查并返回对应的健康状态"""
        # 1.并行调用所有服务进行检查
        results = await asyncio.gather(
            *(checker.check() for checker in self._checkers),
            return_exceptions=True,  # 捕获异常而不是让gather失效
        )

        # 2.处理可能发生的异常
        processed_results = []
        for res in results:
            if isinstance(res, Exception):
                # 3.如果服务检查本身抛出异常则格式化为HealthStatus
                processed_results.append(HealthStatus(
                    service="未知服务",
                    status="error",
                    details=f"未知检查器发生错误: {str(res)}"
                ))
            else:
                processed_results.append(res)

        return processed_results
