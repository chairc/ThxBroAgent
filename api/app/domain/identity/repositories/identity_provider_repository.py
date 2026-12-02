#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""第三方平台配置仓储端口。

抽象平台配置的读取、写入与删除；secret 的加解密由实现负责。
"""
from typing import List, Optional, Protocol

from app.domain.identity.models.third_party import IdentityProvider


class IdentityProviderRepository(Protocol):
    """第三方平台配置仓库协议"""

    async def get_all(self) -> List[IdentityProvider]:
        """查询全部平台配置（含禁用），按 sort_order、code 升序"""
        ...

    async def get_by_code(self, code: str) -> Optional[IdentityProvider]:
        """按平台标识查询配置

        Args:
            code: 平台标识
        """
        ...

    async def get_by_id(self, provider_id: str) -> Optional[IdentityProvider]:
        """按主键查询配置

        Args:
            provider_id: 配置主键
        """
        ...

    async def save(self, provider: IdentityProvider) -> None:
        """新建或更新平台配置

        Args:
            provider: 平台配置
        """
        ...

    async def delete(self, provider_id: str) -> None:
        """删除平台配置

        Args:
            provider_id: 配置主键
        """
        ...
