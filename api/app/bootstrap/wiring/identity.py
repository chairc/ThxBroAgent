#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""身份域装配：用户服务与 OIDC 登录编排服务。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
"""
import logging

from fastapi import Depends

from app.application.admin.settings.email_service import EmailConfigurationService
from app.application.app_config.service import AppConfigService
from app.application.identity.oidc.service import OidcLoginService
from app.application.identity.registration.service import RegistrationService
from app.application.identity.third_party.service import ThirdPartyLoginService
from app.application.identity.user.service import UserService
from app.bootstrap.wiring.config import get_app_config_service, get_email_configuration_service
from app.core.config import get_settings
from app.core.security import TokenBlacklist
from app.infrastructure.external.sso.oidc_client import get_oidc_client
from app.infrastructure.external.sso.providers.registry import get_third_party_provider
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import RedisClient, get_redis
from app.infrastructure.storage.redis_challenge_store import RedisChallengeStore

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


def get_registration_service(
        redis_client: RedisClient = Depends(get_redis),
        app_config_service: AppConfigService = Depends(get_app_config_service),
        email_config_service: EmailConfigurationService = Depends(get_email_configuration_service),
) -> RegistrationService:
    """Build email registration service with shared Redis challenge storage."""
    return RegistrationService(
        uow_factory=get_uow,
        app_config_service=app_config_service,
        email_config_service=email_config_service,
        challenge_store=RedisChallengeStore(
            redis_client.client,
            get_settings().secret_key.encode("utf-8"),
        ),
        digest_secret=get_settings().secret_key.encode("utf-8"),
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
