#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""第三方登录适配器注册表。

按平台标识解析适配器；未知标识返回 None，由应用层转换为「不支持的平台」。
新增平台必须同时实现适配器并在此注册。
"""
from typing import Dict, List, Optional

from app.domain.ports.identity.third_party import ThirdPartyAuthProvider
from app.infrastructure.external.sso.providers.github import GitHubAuthProvider
from app.infrastructure.external.sso.providers.wechat import WeChatAuthProvider

_PROVIDERS: Dict[str, ThirdPartyAuthProvider] = {
    GitHubAuthProvider.code: GitHubAuthProvider(),
    WeChatAuthProvider.code: WeChatAuthProvider(),
}


def get_third_party_provider(code: str) -> Optional[ThirdPartyAuthProvider]:
    """按平台标识获取适配器

    Args:
        code: 平台标识
    """
    return _PROVIDERS.get((code or "").strip().lower())


def list_supported_codes() -> List[str]:
    """列出已注册的平台标识"""
    return list(_PROVIDERS.keys())
