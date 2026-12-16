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

"""
@Time    : 2025/05/10 17:19

@File    : routes.py
"""
from fastapi import APIRouter

from . import file, python_kernel, shell, supervisor


def create_api_routes() -> APIRouter:
    """创建API路由，涵盖整个沙箱项目的所有API"""
    # 1.创建APIRouter实例
    api_router = APIRouter()

    # 2.将各个模块的路由添加/集成进来
    api_router.include_router(file.router)
    api_router.include_router(shell.router)
    api_router.include_router(supervisor.router)
    api_router.include_router(python_kernel.router)

    return api_router


router = create_api_routes()
