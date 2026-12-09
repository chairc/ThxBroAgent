#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""模型目录路由开关守卫。

`MODEL_CATALOG_ENABLED=off` 时模型目录接口一律 404，与改造前完全一致。
"""
from fastapi import HTTPException, status

from app.core.features import is_model_catalog_enabled


async def require_model_catalog_enabled() -> None:
    """开关关闭时按接口不存在处理

    Raises:
        HTTPException: 功能关闭
    """
    if not is_model_catalog_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
