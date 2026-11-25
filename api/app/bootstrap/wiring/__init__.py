#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""按业务域分组的依赖工厂；只负责构造对象，不含业务规则。"""
from app.bootstrap.wiring import runtime as _runtime  # noqa: F401  注册运行期能力实现
