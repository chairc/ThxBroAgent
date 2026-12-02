#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""身份域装配：用户服务与 OIDC 登录编排服务。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
"""
import logging

from fastapi import Depends

from app.application.identity.oidc.service import OidcLoginService
from app.application.identity.third_party.service import ThirdPartyLoginService
from app.application.identity.user.service import UserService
from app.bootstrap.wiring.config import get_app_config_service
from app.core.security import TokenBlacklist
from app.infrastructure.external.sso.oidc_client import get_oidc_client
from app.infrastructure.external.sso.providers.registry import get_third_party_provider
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import RedisClient, get_redis

logger = logging.getLogger(__name__)


def get_user_service(
        redis_client: RedisClient = Depends(get_redis),
) -> UserService:
    """获取用户服务

    Args:
        redis_client: Redis 客户端
    """
    token_blacklist = TokenBlacklist(redis_client=redis_client.client)
    return UserService(
        uow_factory=get_uow,
        token_blacklist=token_blacklist,
    )


def get_oidc_login_service(
        user_service: UserService = Depends(get_user_service),
) -> OidcLoginService:
    """获取 OIDC 登录编排服务

    OidcClient 为进程级单例(复用发现文档与 JWKS 缓存),用户服务按请求装配。

    Args:
        user_service: 用户服务
    """
    return OidcLoginService(
        user_service=user_service,
        oidc_client=get_oidc_client(),
    )


def get_third_party_login_service(
        redis_client: RedisClient = Depends(get_redis),
) -> ThirdPartyLoginService:
    """获取第三方登录编排服务

    平台适配器由注册表按 code 解析，应用层不出现平台名分支。

    Args:
        redis_client: Redis 客户端（state 与限流）
    """
    return ThirdPartyLoginService(
        uow_factory=get_uow,
        app_config_service=get_app_config_service(),
        redis_client=redis_client,
        provider_resolver=get_third_party_provider,
    )
