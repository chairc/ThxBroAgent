#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
