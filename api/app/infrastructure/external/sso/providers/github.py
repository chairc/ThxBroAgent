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

"""GitHub OAuth App 固定适配器。

端点、scope 与字段映射固化在代码中，后台只能配置启用状态、ClientID/Secret
与展示信息，不能修改网络端点。
"""
from typing import Optional
from urllib.parse import urlencode

import httpx

from app.domain.identity.models.third_party import (
    SUBJECT_TYPE_PROVIDER,
    ExternalProfile,
    IdentityProvider,
    OAuthTokenResult,
)
from app.infrastructure.external.sso.providers.base import probe_url, request_json

_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
_TOKEN_URL = "https://github.com/login/oauth/access_token"
_USER_URL = "https://api.github.com/user"
_EMAILS_URL = "https://api.github.com/user/emails"
_SCOPES = "read:user user:email"
_ACCEPT_JSON = {"Accept": "application/json"}


class GitHubAuthProvider:
    """GitHub OAuth App 授权码登录适配器"""

    code = "github"
    supports_pkce = False

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None) -> None:
        """构造函数

        Args:
            http_client: 可注入的 httpx 客户端（测试用）
        """
        self._http_client = http_client

    def build_authorize_url(
            self,
            provider: IdentityProvider,
            redirect_uri: str,
            state: str,
            code_challenge: Optional[str] = None,
    ) -> str:
        """构建 GitHub 授权页地址

        Args:
            provider: 平台配置
            redirect_uri: 固定回调地址
            state: 一次性状态
            code_challenge: 平台不支持 PKCE，忽略
        """
        query = urlencode({
            "client_id": provider.client_id,
            "redirect_uri": redirect_uri,
            "scope": _SCOPES,
            "state": state,
            "allow_signup": "true",
        })
        return f"{_AUTHORIZE_URL}?{query}"

    async def exchange_code(
            self,
            provider: IdentityProvider,
            code: str,
            redirect_uri: str,
            code_verifier: Optional[str] = None,
    ) -> OAuthTokenResult:
        """用授权码换取访问令牌

        Args:
            provider: 平台配置
            code: 授权码
            redirect_uri: 固定回调地址
            code_verifier: 平台不支持 PKCE，忽略

        Raises:
            ValueError: 平台拒绝兑换或缺少 access_token
        """
        payload = await request_json(
            "POST",
            _TOKEN_URL,
            data={
                "client_id": provider.client_id,
                "client_secret": provider.client_secret or "",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers=_ACCEPT_JSON,
            client=self._http_client,
        )
        token = payload.get("access_token")
        if not token:
            # 只带平台返回的错误码与描述，避免把请求参数或令牌写入日志
            error = str(payload.get("error") or "unknown")
            detail = str(payload.get("error_description") or "")
            raise ValueError(f"GitHub authorization code exchange failed: {error} {detail}".strip())
        return OAuthTokenResult(access_token=str(token))

    async def fetch_profile(
            self,
            provider: IdentityProvider,
            token: OAuthTokenResult,
    ) -> ExternalProfile:
        """拉取 GitHub 用户资料与 primary+verified 邮箱

        Args:
            provider: 平台配置
            token: 平台令牌结果

        Raises:
            ValueError: 缺少用户主体或请求失败
        """
        headers = {
            **_ACCEPT_JSON,
            "Authorization": f"Bearer {token.access_token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        user = await request_json("GET", _USER_URL, headers=headers, client=self._http_client)
        subject = user.get("id")
        if subject is None:
            raise ValueError("GitHub profile is missing user id")

        email = user.get("email")
        if not email:
            email = await self._fetch_primary_email(headers)

        return ExternalProfile(
            provider_code=self.code,
            subject=str(subject),
            subject_type=SUBJECT_TYPE_PROVIDER,
            username=str(user.get("login") or user.get("name") or subject),
            email=str(email) if email else None,
            avatar=str(user.get("avatar_url")) if user.get("avatar_url") else None,
            raw_profile={
                "id": str(subject),
                "login": user.get("login"),
                "name": user.get("name"),
            },
        )

    async def _fetch_primary_email(self, headers: dict) -> Optional[str]:
        """读取 primary 且 verified 的邮箱

        Args:
            headers: 已带令牌的请求头
        """
        try:
            emails = await request_json(
                "GET", _EMAILS_URL, headers=headers,
                client=self._http_client, expect_object=False,
            )
        except ValueError:
            return None
        if not isinstance(emails, list):
            return None
        for item in emails:
            if isinstance(item, dict) and item.get("primary") and item.get("verified"):
                return str(item["email"]) if item.get("email") else None
        return None

    async def probe(self, provider: IdentityProvider) -> int:
        """探测 GitHub 授权端点可达性

        Args:
            provider: 平台配置

        Raises:
            ValueError: 端点不可达
        """
        return await probe_url(_AUTHORIZE_URL, client=self._http_client)
