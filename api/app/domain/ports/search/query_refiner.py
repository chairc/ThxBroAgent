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

"""搜索查询优化器端口。"""
from __future__ import annotations
from typing import Protocol, runtime_checkable


@runtime_checkable
class IQueryRefiner(Protocol):
    """查询优化器抽象；实现见 infrastructure.external.search.query_refiner"""

    def refine(self, query: str) -> str:
        """优化检索查询词

        Args:
            query: 原始查询

        Returns:
            str: 优化后的查询
        """
        ...
