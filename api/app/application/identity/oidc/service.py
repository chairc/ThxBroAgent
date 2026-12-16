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

"""OIDC 登录编排服务。

负责登录 state/nonce/PKCE 的生成与一次性校验、授权码交换、ID Token 校验
与用户声明映射，并把用户开通交给 UserService 完成。
"""
import json
import logging
import secrets
from typing import Any, Optional, Tuple

from app.application.errors.exceptions import BadRequestError, ServiceUnavailableError
from app.application.identity.user.service import UserService
from app.core.config import Settings, get_settings
from app.domain.identity.models.oidc import OidcUserClaims
from app.domain.identity.models.user import User
from app.domain.identity.oidc_context import generate_pkce_pair, resolve_oidc_context
from app.domain.ports.runtime.providers import get_oidc_client, get_redis
from app.core.i18n import localized

logger = logging.getLogger(__name__)

_STATE_KEY_PREFIX = "oidc_login_state:"


class OidcLoginService:
    """OIDC 登录用例编排"""

    def __init__(
            self,
            user_service: UserService,
            oidc_client: Optional[Any] = None,
            redis_client: Optional[Any] = None,
            settings: Optional[Settings] = None,
    ) -> None:
        """构造函数

        Args:
            user_service: 用户服务(负责本地用户匹配与 JWT 签发)
            oidc_client: OIDC 客户端(默认取进程级单例)
            redis_client: Redis 客户端(默认惰性获取全局单例)
            settings: 配置(默认取全局单例)
        """
        self._user_service = user_service
        self._oidc_client = oidc_client or get_oidc_client()
        self._redis_client = redis_client
        self._settings = settings

    @property
    def _config(self) -> Settings:
        """当前配置(延迟读取,便于测试注入)"""
        return self._settings or get_settings()

    def _redis(self) -> Any:
        """惰性获取 Redis 客户端"""
        return self._redis_client or get_redis()

    def _state_key(self, state: str) -> str:
        """构建登录 state 的 Redis 键"""
        return f"{_STATE_KEY_PREFIX}{state}"

    async def build_login_config(
            self,
            callback_uri: Optional[str] = None,
            origin: Optional[str] = None,
            referer: Optional[str] = None,
    ) -> Tuple[str, str, str]:
        """构建 OIDC 授权页、回调地址与登出地址

        Args:
            callback_uri: 前端显式上报的回调地址
            origin: 请求 Origin 头
            referer: 请求 Referer 头

        Returns:
            (authorize_url, callback_url, logout_url)

        Raises:
            ServiceUnavailableError: OIDC 未配置、IdP 不可达或 state 无法持久化
        """
        settings = self._config
        if not settings.is_oidc_configured:
            raise ServiceUnavailableError("Single sign-on is not configured")

        try:
            callback, issuer = resolve_oidc_context(
                callback_uri=callback_uri,
                origin=origin,
                referer=referer,
                settings=settings,
            )
            discovery = await self._oidc_client.discover(issuer)
        except ValueError as e:
            logger.error(f"OIDC login config build failed: {e}")
            raise ServiceUnavailableError("Single sign-on is temporarily unavailable, please try again later")

        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        code_verifier, code_challenge = generate_pkce_pair()
        payload = {
            "nonce": nonce,
            "code_verifier": code_verifier,
            "redirect_uri": callback,
            "issuer": issuer,
        }
        try:
            await self._redis().client.set(
                self._state_key(state),
                json.dumps(payload),
                ex=settings.oidc_state_ttl_seconds,
            )
        except Exception as e:
            logger.error(f"OIDC login state persistence failed: {e}")
            raise ServiceUnavailableError("The sign-in service is temporarily unavailable, please try again later")

        authorize_url = self._oidc_client.build_authorize_url(
            discovery, callback, state, nonce, code_challenge,
        )
        logout_url = self._oidc_client.build_logout_url(discovery)
        return authorize_url, callback, logout_url

    async def complete_login(self, code: str, state: Optional[str]) -> Tuple[User, str, str]:
        """完成 OIDC 登录

        Args:
            code: IdP 回调返回的授权码
            state: 授权请求中生成的一次性状态

        Returns:
            (User, access_token, refresh_token)

        Raises:
            BadRequestError: state 缺失/失效/重放、令牌交换或 ID Token 校验失败
            ServiceUnavailableError: Redis 不可用
        """
        if not state:
            raise BadRequestError("Missing sign-in state")

        payload = await self._consume_state(state)
        if payload is None:
            raise BadRequestError("Your sign-in has expired, please sign in again")

        issuer = str(payload.get("issuer") or "")
        redirect_uri = str(payload.get("redirect_uri") or "")
        nonce = str(payload.get("nonce") or "")
        code_verifier = str(payload.get("code_verifier") or "")

        try:
            tokens = await self._oidc_client.exchange_code(
                code=code,
                redirect_uri=redirect_uri,
                code_verifier=code_verifier,
                issuer=issuer,
            )
        except ValueError as e:
            logger.warning(f"OIDC authorization code exchange failed: {e}")
            raise BadRequestError(localized("Single sign-on failed: {e}", e=e))

        if not tokens.id_token:
            raise BadRequestError("Single sign-on verification failed, please sign in again")

        try:
            claims = await self._oidc_client.verify_id_token(
                tokens.id_token, nonce=nonce, issuer=issuer,
            )
        except ValueError as e:
            logger.warning(f"OIDC ID Token verification failed: {e}")
            raise BadRequestError("Single sign-on verification failed, please sign in again")

        claims = await self._enrich_claims(claims, tokens.access_token, issuer)
        user_claims = self._map_claims(claims, issuer)
        return await self._user_service.login_with_sso_user(user_claims)

    async def _consume_state(self, state: str) -> Optional[dict[str, Any]]:
        """一次性读取并删除登录 state

        Args:
            state: 登录状态

        Returns:
            state 负载;不存在/过期返回 None

        Raises:
            ServiceUnavailableError: Redis 不可用(安全优先,不降级跳过校验)
        """
        key = self._state_key(state)
        try:
            raw = await self._redis().client.getdel(key)
        except AttributeError:
            # 兼容不支持 GETDEL 的旧客户端: get + delete 退化为非原子实现
            client = self._redis().client
            raw = await client.get(key)
            if raw:
                await client.delete(key)
        except Exception as e:
            logger.error(f"OIDC login state read failed: {e}")
            raise ServiceUnavailableError("The sign-in service is temporarily unavailable, please try again later")

        if not raw:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError) as e:
            logger.warning(f"OIDC login state malformed: {e}")
            return None
        return payload if isinstance(payload, dict) else None

    async def _enrich_claims(
            self,
            claims: dict[str, Any],
            access_token: str,
            issuer: str,
    ) -> dict[str, Any]:
        """在 ID Token 声明缺少用户字段时用 userinfo 补齐

        Args:
            claims: ID Token 声明
            access_token: 访问令牌
            issuer: issuer

        Returns:
            合并后的声明(ID Token 声明优先)
        """
        settings = self._config
        required_claims = {
            settings.oidc_claim_username,
            settings.oidc_claim_phone,
            settings.oidc_claim_email,
            settings.oidc_claim_avatar,
        }
        if all(claims.get(name) for name in required_claims):
            return claims

        try:
            userinfo = await self._oidc_client.fetch_userinfo(access_token, issuer)
        except ValueError as e:
            logger.warning(f"OIDC userinfo fetch failed (falling back to ID Token claims): {e}")
            return claims

        merged = dict(userinfo)
        merged.update({k: v for k, v in claims.items() if v is not None})
        return merged

    def _map_claims(self, claims: dict[str, Any], issuer: str) -> OidcUserClaims:
        """把 OIDC 声明映射为本地用户信息

        Args:
            claims: 合并后的声明
            issuer: issuer

        Returns:
            归一化用户信息

        Raises:
            BadRequestError: 缺少 sub
        """
        settings = self._config
        subject = claims.get("sub")
        if not subject:
            raise BadRequestError("Single sign-on verification failed, please sign in again")

        username = (
            claims.get(settings.oidc_claim_username)
            or claims.get("preferred_username")
            or claims.get("email")
            or str(subject)
        )
        email = claims.get(settings.oidc_claim_email) or claims.get("email")
        mobile = (
            claims.get(settings.oidc_claim_phone)
            or claims.get("phone_number")
            or claims.get("mobile")
            or claims.get("phone")
        )
        avatar = claims.get(settings.oidc_claim_avatar) or claims.get("picture")
        real_name = claims.get(settings.oidc_claim_display_name) or claims.get("name")

        return OidcUserClaims(
            subject=str(subject),
            issuer=issuer,
            username=str(username),
            real_name=str(real_name) if real_name else None,
            mobile=str(mobile) if mobile else None,
            email=str(email) if email else None,
            avatar=str(avatar) if avatar else None,
        )
