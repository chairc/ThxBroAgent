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

"""身份域装配：用户服务与 OIDC 登录编排服务。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
"""
import asyncio
import logging

from fastapi import Depends

from app.application.admin.services.asset_admin_service import AssetAdminService
from app.application.admin.settings.email_service import EmailConfigurationService
from app.application.app_config.service import AppConfigService
from app.application.identity.deletion.cleanup import AccountCleanupService
from app.application.identity.deletion.service import AccountDeletionService
from app.application.identity.access.service import UserAccessService
from app.application.identity.authz_audit_service import AuthzAuditQueryService
from app.application.identity.authz_snapshot_service import AuthzSnapshotService
from app.application.identity.oidc.service import OidcLoginService
from app.application.identity.preferences.service import AssistantStyleService
from app.application.identity.registration.service import RegistrationService
from app.application.identity.third_party.service import ThirdPartyLoginService
from app.application.identity.user.service import UserService
from app.bootstrap.wiring.config import get_app_config_service, get_email_configuration_service
from app.bootstrap.wiring.subscription import get_subscription_grant_service
from app.core.config import get_settings
from app.core.security import TokenBlacklist
from app.infrastructure.external.file_storage.factory import get_file_storage
from app.infrastructure.external.sso.oidc_client import get_oidc_client
from app.infrastructure.external.sso.providers.registry import get_third_party_provider
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.authz_snapshot_cache import RedisAuthzSnapshotCache
from app.infrastructure.storage.redis import RedisClient, RedisDeletedSessionAssets, get_redis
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


def get_assistant_style_service() -> AssistantStyleService:
    """获取助理风格设置服务（设置-个性化：回复语气与人设）"""
    return AssistantStyleService(uow_factory=get_uow)


def get_user_access_service() -> UserAccessService:
    """获取用户访问摘要服务（登录后权限码与组织摘要）"""
    return UserAccessService(uow_factory=get_uow)


def get_authz_audit_query_service() -> AuthzAuditQueryService:
    """获取授权审计查询服务"""
    return AuthzAuditQueryService(uow_factory=get_uow)


_authz_snapshot_service: AuthzSnapshotService | None = None


def get_authz_snapshot_service() -> AuthzSnapshotService:
    """获取权限快照解析服务（进程级单例）

    缓存开关关闭时实例不会访问 Redis，保持与改造前一致的数据库查询路径。
    """
    global _authz_snapshot_service
    if _authz_snapshot_service is None:
        _authz_snapshot_service = AuthzSnapshotService(cache=RedisAuthzSnapshotCache())
    return _authz_snapshot_service


def get_registration_service(
        redis_client: RedisClient = Depends(get_redis),
        app_config_service: AppConfigService = Depends(get_app_config_service),
        email_config_service: EmailConfigurationService = Depends(get_email_configuration_service),
) -> RegistrationService:
    """使用Redis挑战和电子邮件传递构建注册服务"""
    return RegistrationService(
        uow_factory=get_uow,
        app_config_service=app_config_service,
        email_config_service=email_config_service,
        challenge_store=RedisChallengeStore(
            redis_client.client,
            get_settings().secret_key.encode("utf-8"),
        ),
        digest_secret=get_settings().secret_key.encode("utf-8"),
        subscription_grant_service=get_subscription_grant_service(),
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


def get_account_deletion_service(
        registration_service: RegistrationService = Depends(get_registration_service),
) -> AccountDeletionService:
    """获取自助注销服务

    Args:
        registration_service: 复用邮箱验证码与摘要校验的注册服务
    """
    return AccountDeletionService(
        uow_factory=get_uow,
        registration_service=registration_service,
        asset_service=AssetAdminService(uow_factory=get_uow),
        automation_pauser=_pause_user_automations,
        automation_resumer=_resume_user_automations,
    )


async def _pause_user_automations(user_id: str) -> list[str]:
    """停用用户全部启用的定时任务并返回任务 ID 快照

    Args:
        user_id: 用户 ID
    """
    from app.bootstrap.wiring.automation import get_automation_service

    service = await get_automation_service()
    paused: list[str] = []
    try:
        for task in await service.list_scheduled_tasks(user_id):
            if task.enabled:
                await service.disable_scheduled_task(user_id, task.id)
                paused.append(task.id)
    except Exception:
        # 部分停用失败时回滚已停用任务，避免留下半暂停状态
        for task_id in paused:
            try:
                await service.enable_scheduled_task(user_id, task_id)
            except Exception as e:
                logger.warning("scheduled task rollback after pause failure failed: %s", e)
        raise
    return paused


async def _resume_user_automations(user_id: str, task_ids: list[str]) -> None:
    """按注销受理前的快照恢复定时任务

    Args:
        user_id: 用户 ID
        task_ids: 受理时处于启用状态的任务 ID
    """
    from app.bootstrap.wiring.automation import get_automation_service

    service = await get_automation_service()
    for task_id in task_ids:
        try:
            await service.enable_scheduled_task(user_id, task_id)
        except Exception as e:
            logger.warning("scheduled task resume failed after account recovery: %s", e)


def get_account_cleanup_service() -> AccountCleanupService:
    """获取到期清理服务（进程内单例入口，供生命周期任务复用）"""
    return AccountCleanupService(
        uow_factory=get_uow,
        storage_factory=_optional_file_storage,
        deleted_assets=RedisDeletedSessionAssets(),
    )


def _optional_file_storage():
    """对象存储未配置时返回 None，由清理任务按失败重试处理"""
    try:
        return get_file_storage()
    except ValueError:
        return None


_CLEANUP_INTERVAL_SECONDS = 3600
_cleanup_task: asyncio.Task | None = None


async def _account_cleanup_loop() -> None:
    """周期扫描到期账户；失败只记录聚合日志，不中断进程"""
    service = get_account_cleanup_service()
    while True:
        try:
            await service.run_once()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("account cleanup loop iteration failed (non-blocking): %s", e)
        await asyncio.sleep(_CLEANUP_INTERVAL_SECONDS)


async def start_account_cleanup_worker() -> None:
    """在应用生命周期内启动到期清理任务"""
    global _cleanup_task
    if _cleanup_task is not None and not _cleanup_task.done():
        return
    _cleanup_task = asyncio.create_task(_account_cleanup_loop(), name="account-cleanup")


async def stop_account_cleanup_worker() -> None:
    """停止到期清理任务"""
    global _cleanup_task
    task = _cleanup_task
    _cleanup_task = None
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        return
    except Exception as e:
        logger.warning("account cleanup worker shutdown failed (non-blocking): %s", e)


def get_third_party_login_service(
        redis_client: RedisClient = Depends(get_redis),
        registration_service: RegistrationService = Depends(get_registration_service),
) -> ThirdPartyLoginService:
    """获取第三方登录编排服务

    平台适配器由注册表按 code 解析，应用层不出现平台名分支。

    Args:
        redis_client: Redis 客户端（state 与限流）
        registration_service: 复用邮箱验证码与摘要校验的注册服务
    """
    return ThirdPartyLoginService(
        uow_factory=get_uow,
        app_config_service=get_app_config_service(),
        redis_client=redis_client,
        provider_resolver=get_third_party_provider,
        registration_service=registration_service,
        subscription_grant_service=get_subscription_grant_service(),
    )
