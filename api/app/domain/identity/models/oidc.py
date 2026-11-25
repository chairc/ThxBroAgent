#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""OIDC 用户信息与令牌模型

作为应用层与 SSO 适配器共享的领域模型，避免应用层依赖基础设施实现。
"""
from dataclasses import dataclass
from typing import Optional


@dataclass
class OidcTokenSet:
    """OIDC 令牌响应"""

    access_token: str
    expires_in: int = 3600
    token_type: str = "Bearer"
    id_token: Optional[str] = None
    refresh_token: Optional[str] = None


@dataclass
class OidcUserClaims:
    """归一化后的 OIDC 用户信息"""

    subject: str
    issuer: str
    username: str
    real_name: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    avatar: Optional[str] = None

    @property
    def sso_user_id(self) -> str:
        """跨 issuer 唯一的本地 SSO 绑定键"""
        return f"{self.issuer}#{self.subject}"
