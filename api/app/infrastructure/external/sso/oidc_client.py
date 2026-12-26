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

"""标准 OIDC 客户端。

封装 OpenID Connect 授权码模式所需的发现文档、JWKS 验签、令牌交换、
用户信息与 client_credentials 调用；不包含任何厂商专属端点或凭据。
"""
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Optional, Tuple
from urllib.parse import urlencode

import httpx
from jose import jwk, jwt
from jose.exceptions import JWTError

from app.core.config import Settings, get_settings
from app.domain.identity.models.oidc import OidcTokenSet

logger = logging.getLogger(__name__)

# 允许的 ID Token 签名算法(仅非对称算法,拒绝 none/HS*)
_ALLOWED_ID_TOKEN_ALGORITHMS = {
    "RS256", "RS384", "RS512",
    "ES256", "ES384", "ES512",
    "PS256", "PS384", "PS512",
}

_DISCOVERY_PATH = ".well-known/openid-configuration"


@dataclass(frozen=True)
class OidcDiscovery:
    """OIDC 发现文档中的必需端点"""

    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    userinfo_endpoint: Optional[str] = None
    end_session_endpoint: Optional[str] = None
    id_token_signing_alg_values_supported: Tuple[str, ...] = field(default_factory=tuple)


class OidcClient:
    """标准 OIDC 协议客户端(进程内缓存发现文档与 JWKS)"""

    def __init__(
            self,
            settings: Optional[Settings] = None,
            http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        """构造函数

        Args:
            settings: 配置(默认取全局单例)
            http_client: 可选注入的 httpx 客户端(测试用)
        """
        self._settings = settings or get_settings()
        self._http_client = http_client
        self._discovery_cache: dict[str, tuple[float, OidcDiscovery]] = {}
        self._jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._discovery_lock = asyncio.Lock()
        self._jwks_lock = asyncio.Lock()

    # ==================== 发现文档与 JWKS ====================

    async def discover(self, issuer: Optional[str] = None) -> OidcDiscovery:
        """获取并缓存 issuer 的 OIDC 发现文档

        Args:
            issuer: 目标 issuer(默认 oidc_issuer)

        Returns:
            发现文档中的必需端点集合

        Raises:
            ValueError: 未配置 issuer、网络失败或响应缺少必需字段
        """
        target = (issuer or self._settings.oidc_issuer).strip().rstrip("/")
        if not target:
            raise ValueError("OIDC issuer 未配置")

        cached = self._discovery_cache.get(target)
        if cached and cached[0] > time.monotonic():
            return cached[1]

        async with self._discovery_lock:
            cached = self._discovery_cache.get(target)
            if cached and cached[0] > time.monotonic():
                return cached[1]

            url = f"{target}/{_DISCOVERY_PATH}"
            data = await self._get_json(url, "OIDC发现文档")
            try:
                discovery = OidcDiscovery(
                    issuer=str(data["issuer"]),
                    authorization_endpoint=str(data["authorization_endpoint"]),
                    token_endpoint=str(data["token_endpoint"]),
                    jwks_uri=str(data["jwks_uri"]),
                    userinfo_endpoint=data.get("userinfo_endpoint"),
                    end_session_endpoint=data.get("end_session_endpoint"),
                    id_token_signing_alg_values_supported=tuple(
                        data.get("id_token_signing_alg_values_supported") or ()
                    ),
                )
            except (KeyError, TypeError) as e:
                raise ValueError(f"OIDC发现文档缺少必需字段: {e}")

            if discovery.issuer.rstrip("/") != target:
                raise ValueError(
                    f"OIDC发现文档issuer不匹配: 期望{target}, 实际{discovery.issuer}"
                )

            self._discovery_cache[target] = (
                time.monotonic() + self._settings.oidc_discovery_cache_ttl_seconds,
                discovery,
            )
            return discovery

    async def _get_jwks(self, discovery: OidcDiscovery, *, force_refresh: bool = False) -> dict[str, Any]:
        """获取并缓存 JWKS

        Args:
            discovery: 发现文档
            force_refresh: 是否强制刷新(kid 未命中时使用)

        Returns:
            JWKS JSON

        Raises:
            ValueError: 网络失败或响应格式非法
        """
        cache_key = discovery.jwks_uri
        cached = self._jwks_cache.get(cache_key)
        if not force_refresh and cached and cached[0] > time.monotonic():
            return cached[1]

        async with self._jwks_lock:
            cached = self._jwks_cache.get(cache_key)
            if not force_refresh and cached and cached[0] > time.monotonic():
                return cached[1]
            data = await self._get_json(cache_key, "OIDC JWKS")
            if not isinstance(data.get("keys"), list):
                raise ValueError("OIDC JWKS 格式非法")
            self._jwks_cache[cache_key] = (
                time.monotonic() + self._settings.oidc_jwks_cache_ttl_seconds,
                data,
            )
            return data

    # ==================== 授权 URL 与登出 URL ====================

    def build_authorize_url(
            self,
            discovery: OidcDiscovery,
            redirect_uri: str,
            state: str,
            nonce: str,
            code_challenge: str,
    ) -> str:
        """构建标准 OIDC 授权 URL

        Args:
            discovery: 发现文档
            redirect_uri: 回调地址
            state: 一次性登录状态
            nonce: ID Token 防重放随机值
            code_challenge: PKCE S256 challenge

        Returns:
            授权 URL
        """
        params = {
            "response_type": "code",
            "client_id": self._settings.oidc_client_id,
            "redirect_uri": redirect_uri,
            "scope": self._settings.oidc_scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return _append_query(discovery.authorization_endpoint, params)

    def build_logout_url(self, discovery: OidcDiscovery) -> str:
        """构建 RP-Initiated Logout URL

        URL 末尾保留空的 post_logout_redirect_uri 参数,由前端追加编码后的地址,
        与既有前端登出逻辑保持兼容。

        Args:
            discovery: 发现文档

        Returns:
            登出 URL;IdP 未提供 end_session_endpoint 时返回空串
        """
        endpoint = (
            self._settings.oidc_end_session_endpoint.strip()
            or (discovery.end_session_endpoint or "")
        )
        if not endpoint:
            return ""
        return _append_query(endpoint, {
            "client_id": self._settings.oidc_client_id,
            "post_logout_redirect_uri": "",
        })

    # ==================== 授权码交换与用户信息 ====================

    async def exchange_code(
            self,
            code: str,
            redirect_uri: str,
            code_verifier: str,
            issuer: Optional[str] = None,
    ) -> OidcTokenSet:
        """用授权码交换令牌

        Args:
            code: 授权码
            redirect_uri: 授权请求中使用的回调地址
            code_verifier: PKCE code_verifier
            issuer: 目标 issuer(默认 oidc_issuer)

        Returns:
            令牌集合

        Raises:
            ValueError: 网络失败或 IdP 返回错误
        """
        discovery = await self.discover(issuer)
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        }
        return await self._token_request(discovery.token_endpoint, data)

    async def fetch_userinfo(self, access_token: str, issuer: Optional[str] = None) -> dict[str, Any]:
        """调用标准 userinfo 端点

        Args:
            access_token: 访问令牌
            issuer: 目标 issuer(默认 oidc_issuer)

        Returns:
            用户信息 JSON

        Raises:
            ValueError: IdP 未提供端点、网络失败或响应非 JSON
        """
        discovery = await self.discover(issuer)
        if not discovery.userinfo_endpoint:
            raise ValueError("OIDC IdP 未提供 userinfo 端点")
        json_data = await self._get_json(
            discovery.userinfo_endpoint,
            "OIDC用户信息",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        return json_data

    # ==================== ID Token 验签 ====================

    async def verify_id_token(
            self,
            id_token: str,
            nonce: str,
            issuer: Optional[str] = None,
            discovery: Optional[OidcDiscovery] = None,
    ) -> dict[str, Any]:
        """校验 ID Token 签名与标准声明

        Args:
            id_token: IdP 返回的 ID Token
            nonce: 授权请求中生成的 nonce
            issuer: 期望 issuer(默认 oidc_issuer)
            discovery: 已获取的发现文档(可选)

        Returns:
            验签后的 claims

        Raises:
            ValueError: 算法非法、签名/声明校验失败或 nonce 不匹配
        """
        expected_issuer = (issuer or self._settings.oidc_issuer).strip().rstrip("/")
        discovery = discovery or await self.discover(expected_issuer)

        try:
            header = jwt.get_unverified_header(id_token)
        except JWTError as e:
            raise ValueError(f"ID Token 头解析失败: {e}")

        algorithm = str(header.get("alg") or "")
        if algorithm not in _ALLOWED_ID_TOKEN_ALGORITHMS:
            raise ValueError(f"ID Token 签名算法不被允许: {algorithm}")

        declared_algorithms = set(discovery.id_token_signing_alg_values_supported or ())
        if declared_algorithms and algorithm not in declared_algorithms:
            raise ValueError(f"ID Token 签名算法未在发现文档中声明: {algorithm}")

        key = await self._select_jwk(discovery, header.get("kid"), algorithm, expected_issuer)
        try:
            claims = jwt.decode(
                id_token,
                key,
                algorithms=[algorithm],
                audience=self._settings.oidc_client_id,
                issuer=discovery.issuer,
                options={
                    "verify_at_hash": False,
                    "leeway": self._settings.oidc_clock_skew_seconds,
                },
            )
        except JWTError as e:
            raise ValueError(f"ID Token 校验失败: {e}")

        if claims.get("nonce") != nonce:
            raise ValueError("ID Token nonce 不匹配")

        audience = claims.get("aud")
        if isinstance(audience, list) and len(audience) > 1:
            if claims.get("azp") != self._settings.oidc_client_id:
                raise ValueError("ID Token azp 不匹配")
        return claims

    async def _select_jwk(
            self,
            discovery: OidcDiscovery,
            kid: Optional[str],
            algorithm: str,
            issuer: str,
    ):
        """按 kid 从 JWKS 选择验签公钥(kid 未命中时刷新一次)

        Args:
            discovery: 发现文档
            kid: ID Token 头中的 key id
            algorithm: 签名算法
            issuer: issuer(日志定位)

        Returns:
            python-jose 可用的公钥对象

        Raises:
            ValueError: JWKS 中找不到可用公钥
        """
        jwks = await self._get_jwks(discovery)
        key_data = _find_jwk(jwks.get("keys") or [], kid)
        if key_data is None and kid:
            jwks = await self._get_jwks(discovery, force_refresh=True)
            key_data = _find_jwk(jwks.get("keys") or [], kid)
        if key_data is None:
            raise ValueError(f"JWKS 中找不到匹配的公钥(issuer={issuer}, kid={kid})")
        try:
            return jwk.construct(key_data, algorithm)
        except Exception as e:
            raise ValueError(f"JWKS 公钥解析失败: {e}")

    # ==================== client_credentials ====================

    async def get_client_credentials_token(
            self,
            client_id: str,
            client_secret: str,
            scope: Optional[str] = None,
            token_endpoint: Optional[str] = None,
    ) -> OidcTokenSet:
        """OAuth2 client_credentials 获取服务级令牌

        Args:
            client_id: 服务账号客户端 ID
            client_secret: 服务账号客户端密钥
            scope: 可选权限范围
            token_endpoint: 可选令牌端点覆盖(None=平台 OIDC issuer 的令牌端点)

        Returns:
            令牌集合(client_credentials 通常无 id_token/refresh_token)

        Raises:
            ValueError: 未配置端点、网络失败或 IdP 返回错误
        """
        endpoint = (token_endpoint or "").strip()
        if not endpoint:
            discovery = await self.discover()
            endpoint = discovery.token_endpoint
        data = {"grant_type": "client_credentials"}
        if scope:
            data["scope"] = scope
        return await self._token_request(endpoint, data, client_id, client_secret)

    # ==================== 内部 HTTP 与解析 ====================

    async def _token_request(
            self,
            endpoint: str,
            data: dict[str, str],
            client_id: Optional[str] = None,
            client_secret: Optional[str] = None,
    ) -> OidcTokenSet:
        """向令牌端点发起请求并解析标准响应

        Args:
            endpoint: 令牌端点
            data: 表单字段
            client_id: 客户端 ID(默认取配置)
            client_secret: 客户端密钥(默认取配置)

        Returns:
            令牌集合

        Raises:
            ValueError: 网络失败或响应非法
        """
        cid = client_id or self._settings.oidc_client_id
        secret = client_secret if client_secret is not None else self._settings.oidc_client_secret
        form = dict(data)
        auth: Optional[Tuple[str, str]] = None

        if self._settings.oidc_token_auth_method == "client_secret_basic":
            auth = (cid, secret)
        else:
            form["client_id"] = cid
            form["client_secret"] = secret

        try:
            async with self._http_context() as client:
                response = await client.post(
                    endpoint,
                    data=form,
                    auth=auth,
                    headers={"Accept": "application/json"},
                )
        except httpx.RequestError as e:
            raise ValueError(f"OIDC 服务连接失败: {e}")

        if response.status_code != 200:
            logger.error(f"OIDC token request failed: status={response.status_code}")
            raise ValueError(_error_message(response, "OIDC令牌请求失败"))

        try:
            payload = response.json()
        except json.JSONDecodeError as e:
            raise ValueError(f"OIDC 令牌响应非 JSON: {e}")

        access_token = payload.get("access_token")
        if not access_token:
            logger.error(f"OIDC token response fields: {list(payload.keys())}")
            raise ValueError("OIDC 令牌响应缺少 access_token")

        return OidcTokenSet(
            access_token=str(access_token),
            expires_in=int(payload.get("expires_in") or 3600),
            token_type=str(payload.get("token_type") or "Bearer"),
            id_token=payload.get("id_token"),
            refresh_token=payload.get("refresh_token"),
        )

    async def _get_json(
            self,
            url: str,
            op_name: str,
            headers: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        """GET 并解析 JSON(网络/格式错误统一转 ValueError)

        Args:
            url: 目标 URL
            op_name: 操作名(日志定位)
            headers: 可选请求头

        Returns:
            JSON 对象

        Raises:
            ValueError: 网络失败或响应非 JSON 对象
        """
        try:
            async with self._http_context() as client:
                response = await client.get(url, headers=headers, follow_redirects=True)
        except httpx.RequestError as e:
            raise ValueError(f"OIDC 服务连接失败({op_name}): {e}")

        if response.status_code != 200:
            logger.error(f"{op_name} failed: status={response.status_code}")
            raise ValueError(f"{op_name}失败(HTTP {response.status_code})")

        try:
            payload = response.json()
        except json.JSONDecodeError as e:
            raise ValueError(f"{op_name}响应非 JSON: {e}")
        if not isinstance(payload, dict):
            raise ValueError(f"{op_name}响应格式非法")
        return payload

    @asynccontextmanager
    async def _http_context(self) -> AsyncGenerator[httpx.AsyncClient, None]:
        """提供 httpx 客户端上下文(注入客户端复用,否则按配置创建并关闭)

        Yields:
            httpx 异步客户端
        """
        if self._http_client is not None:
            yield self._http_client
        else:
            async with httpx.AsyncClient(timeout=self._settings.oidc_http_timeout_seconds) as client:
                yield client


def _append_query(url: str, params: dict[str, str]) -> str:
    """向 URL 追加查询参数(保留既有查询串)

    Args:
        url: 原始 URL
        params: 待追加参数

    Returns:
        拼接后的 URL
    """
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}{urlencode(params)}"


def _find_jwk(keys: list[dict[str, Any]], kid: Optional[str]) -> Optional[dict[str, Any]]:
    """从 JWKS keys 中按 kid 选择公钥

    Args:
        keys: JWKS keys 列表
        kid: 目标 key id

    Returns:
        匹配的公钥;无 kid 且仅有一个可用公钥时返回该公钥,否则 None
    """
    if kid:
        for key in keys:
            if key.get("kid") == kid:
                return key
        return None
    signing_keys = [key for key in keys if key.get("use") in (None, "sig")]
    return signing_keys[0] if len(signing_keys) == 1 else None


def _error_message(response: httpx.Response, fallback: str) -> str:
    """从 OAuth2 错误响应提取安全可展示的错误信息

    Args:
        response: HTTP 响应
        fallback: 无法解析时的兜底文案

    Returns:
        错误文案(不含 token/secret)
    """
    try:
        payload = response.json()
    except json.JSONDecodeError:
        return fallback
    if not isinstance(payload, dict):
        return fallback
    error = payload.get("error") or payload.get("message")
    description = payload.get("error_description") or payload.get("msg")
    if error and description:
        return f"{error}: {description}"
    return str(error or description or fallback)


_OIDC_CLIENT_UNINITIALIZED = object()
_oidc_client_singleton: Any = _OIDC_CLIENT_UNINITIALIZED


def get_oidc_client() -> OidcClient:
    """获取进程级 OIDC 客户端单例(复用发现文档与 JWKS 缓存)

    Returns:
        OIDC 客户端单例
    """
    global _oidc_client_singleton
    if _oidc_client_singleton is not _OIDC_CLIENT_UNINITIALIZED:
        return _oidc_client_singleton
    _oidc_client_singleton = OidcClient()
    return _oidc_client_singleton
