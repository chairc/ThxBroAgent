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

"""MCP服务级令牌生命周期服务(service_account策略的凭证保障)

职责边界:
- 本服务只管理服务级OAuth2 client_credentials令牌,按client_id缓存/刷新,
  支撑独立信任域业务系统与无用户上下文的后台/定时任务;
- 不涉及用户级令牌或本系统JWT(见core.security)。

设计要点:
- 结构化Redis缓存{access_token, expires_at, expires_in};
- 读取路径临期自动刷新(client_credentials无refresh_token,直接重新获取);
- 全链路best-effort: Redis/OAuth异常不抛出,降级返回None由调用方告警,
  与MCP调用链"无token不阻断,由业务系统401触发自愈"语义一致。
"""
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from app.domain.app_config.models.app_config import MCPServerConfig
from app.domain.identity.models.oidc import OidcTokenSet
from app.domain.ports.runtime.providers import get_oidc_client, get_redis
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# 临期刷新阈值下限(秒): 防超短有效期token的margin被压为零导致永不刷新
_MIN_REFRESH_MARGIN_SECONDS = 30


@dataclass
class CachedServiceToken:
    """Redis中缓存的服务级令牌快照"""

    access_token: str
    expires_at: Optional[float] = None  # Unix时间戳
    expires_in: Optional[int] = None  # 原始有效时长(秒)


class McpServiceTokenService:
    """MCP服务级令牌生命周期服务(进程级单例使用)

    缓存键为OAuth2 client_id(凭证集身份): 同一凭证被多个服务共享时天然去重复用;
    凭证变更(新client_id)自然落新键,旧键由Redis TTL过期收敛,无需失效清理。
    """

    def __init__(
        self,
        sso_client: Optional[Any] = None,
        redis_client: Optional[Any] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """构造函数

        Args:
            sso_client: OIDC客户端(默认取进程级单例,测试可注入mock)
            redis_client: Redis客户端(默认惰性获取全局单例,测试可注入mock)
            clock: 时间源(默认time.time,测试可注入固定时钟)
        """
        self._sso_client = sso_client or get_oidc_client()
        self._redis_client = redis_client
        self._clock = clock

    # ==================== 缓存读写 ====================

    def _cache_key(self, client_id: str) -> str:
        """构建服务令牌缓存键(client_id为凭证集身份)"""
        return f"{get_settings().mcp_service_token_cache_prefix}{client_id}"

    def _redis(self) -> Any:
        """惰性获取Redis客户端(构造时未注入则取全局单例)"""
        return self._redis_client or get_redis()

    async def cache_token(self, client_id: str, token_info: OidcTokenSet) -> None:
        """缓存服务令牌(刷新成功后调用),Redis异常仅告警不阻断

        Args:
            client_id: 客户端 ID
            token_info: 令牌信息
        """
        settings = get_settings()
        expires_at = self._clock() + token_info.expires_in
        payload = {
            "access_token": token_info.access_token,
            "expires_at": expires_at,
            "expires_in": token_info.expires_in,
        }
        ttl = min(token_info.expires_in, settings.mcp_service_token_cache_max_ttl)
        try:
            await self._redis().client.set(self._cache_key(client_id), json.dumps(payload), ex=ttl)
            logger.debug(f"MCP service token cached: client_id={client_id}, ttl={ttl}s")
        except Exception as e:
            logger.warning(f"failed to cache MCP service token (client_id={client_id}, does not affect call chain): {e}")

    async def load_token(self, client_id: str) -> Optional[CachedServiceToken]:
        """读取缓存的服务令牌快照,未缓存/Redis异常/格式异常返回None

        Args:
            client_id: 客户端 ID
        """
        try:
            raw = await self._redis().client.get(self._cache_key(client_id))
        except Exception as e:
            logger.warning(f"failed to read MCP service token cache (client_id={client_id}): {e}")
            return None
        if not raw:
            return None
        try:
            data = json.loads(raw)
            return CachedServiceToken(
                access_token=data["access_token"],
                expires_at=data.get("expires_at"),
                expires_in=data.get("expires_in"),
            )
        except (KeyError, TypeError, ValueError) as e:
            logger.warning(f"MCP service token cache malformed (client_id={client_id}), ignored: {e}")
            return None

    async def invalidate(self, client_id: str) -> None:
        """删除服务令牌缓存(运维清理指定凭证集,正常流程无需调用)

        Args:
            client_id: 客户端 ID
        """
        try:
            await self._redis().client.delete(self._cache_key(client_id))
            logger.info(f"MCP service token cache cleared: client_id={client_id}")
        except Exception as e:
            logger.warning(f"failed to clear MCP service token cache (client_id={client_id}): {e}")

    # ==================== 读取路径(临期自动刷新) ====================

    def _effective_margin(self, entry: CachedServiceToken) -> int:
        """计算刷新阈值: 配置值与token生命周期20%取小,防短周期token过度刷新"""
        configured = get_settings().mcp_service_token_refresh_margin_seconds
        if entry.expires_in:
            return min(configured, max(_MIN_REFRESH_MARGIN_SECONDS, entry.expires_in // 5))
        return configured

    def _needs_refresh(self, entry: CachedServiceToken) -> bool:
        """判定缓存条目是否需要刷新(无到期时间的旧条目保守刷新)"""
        if entry.expires_at is None:
            return True
        return entry.expires_at - self._clock() <= self._effective_margin(entry)

    async def get_valid_token(self, server_config: MCPServerConfig) -> Optional[str]:
        """获取有效的服务级令牌(临期自动刷新,供MCP调用注入)

        策略:
        - service_auth未配置/凭证不全 → None(调用方降级告警);
        - 缓存有效 → 直接返回;
        - 临期/未缓存 → client_credentials重新获取,成功回写缓存;
        - 刷新失败 → 返回未过期的旧值best-effort(可能仍有效),否则None。

        Args:
            server_config: MCP服务配置(含service_auth凭证与可选端点覆盖)

        Returns:
            有效access_token;无法获取返回None
        """
        service_auth = server_config.service_auth
        if service_auth is None or not service_auth.client_id or not service_auth.client_secret:
            logger.warning(
                f"MCP service[{server_config.url}] uses service_account strategy but service_auth credentials incomplete,"
                f" unable to obtain service-level token"
            )
            return None

        cached = await self.load_token(service_auth.client_id)
        if cached and not self._needs_refresh(cached):
            return cached.access_token
        if cached:
            logger.info(
                f"MCP service token near expiry (remaining≤{self._effective_margin(cached)}s), triggering refresh: "
                f"client_id={service_auth.client_id}"
            )

        try:
            token_info = await self._sso_client.get_client_credentials_token(
                client_id=service_auth.client_id,
                client_secret=service_auth.client_secret,
                scope=service_auth.scope,
                token_endpoint=service_auth.token_endpoint,
            )
        except ValueError as e:
            # client_credentials请求可能已被OAuth端点消费,仅复用尚未过期的旧值
            logger.warning(f"MCP service token acquisition failed (client_id={service_auth.client_id}): {e}")
            if cached and cached.expires_at and cached.expires_at > self._clock():
                return cached.access_token
            return None

        await self.cache_token(service_auth.client_id, token_info)
        return token_info.access_token


# 进程级单例: 管理台探测与Agent运行链共享同一实例,复用Redis连接与内存级临期判断
_SERVICE_TOKEN_SERVICE_UNINITIALIZED = object()
_service_token_service_singleton: Optional[McpServiceTokenService] = _SERVICE_TOKEN_SERVICE_UNINITIALIZED  # type: ignore[assignment]


def get_mcp_service_token_service() -> McpServiceTokenService:
    """获取MCP服务级令牌生命周期服务单例(进程级, 惰性初始化)"""
    global _service_token_service_singleton
    if _service_token_service_singleton is not _SERVICE_TOKEN_SERVICE_UNINITIALIZED:
        return _service_token_service_singleton  # type: ignore[return-value]
    _service_token_service_singleton = McpServiceTokenService()
    logger.info("McpServiceTokenService singleton created (service_account strategy credential guard)")
    return _service_token_service_singleton  # type: ignore[return-value]