#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""中间件模块 - 全局认证、CORS等"""
from .auth import AuthMiddleware

__all__ = ["AuthMiddleware"]
