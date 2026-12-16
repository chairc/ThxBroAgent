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

"""微信开放平台「网站应用扫码登录」固定适配器。

仅支持 `snsapi_login`；端点与字段映射固化在代码中，后台只能配置启用状态、
AppID/AppSecret 与展示信息。openid 与 unionid 的归一化在本适配器完成。
"""
from typing import Optional
from urllib.parse import urlencode

import httpx

from app.domain.identity.models.third_party import (
    SUBJECT_TYPE_OPENID,
    SUBJECT_TYPE_UNIONID,
    ExternalProfile,
    IdentityProvider,
    OAuthTokenResult,
)
from app.infrastructure.external.sso.providers.base import probe_url, request_json

_AUTHORIZE_URL = "https://open.weixin.qq.com/connect/qrconnect"
_TOKEN_URL = "https://api.weixin.qq.com/sns/oauth2/access_token"
_USERINFO_URL = "https://api.weixin.qq.com/sns/userinfo"


class WeChatAuthProvider:
    """微信开放平台网站应用扫码登录适配器"""

    code = "wechat"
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
        """构建微信扫码授权页地址

        Args:
            provider: 平台配置
            redirect_uri: 固定回调地址
            state: 一次性状态
            code_challenge: 平台不支持 PKCE，忽略
        """
        query = urlencode({
            "appid": provider.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "snsapi_login",
            "state": state,
        })
        return f"{_AUTHORIZE_URL}?{query}#wechat_redirect"

    async def exchange_code(
            self,
            provider: IdentityProvider,
            code: str,
            redirect_uri: str,
            code_verifier: Optional[str] = None,
    ) -> OAuthTokenResult:
        """用授权码换取访问令牌与 openid

        Args:
            provider: 平台配置
            code: 授权码
            redirect_uri: 固定回调地址（微信换取令牌时不需要，保留签名一致）
            code_verifier: 平台不支持 PKCE，忽略

        Returns:
            平台令牌结果（extra 含 openid）

        Raises:
            ValueError: 微信返回错误或缺少必要字段
        """
        payload = await request_json(
            "GET",
            _TOKEN_URL,
            params={
                "appid": provider.client_id,
                "secret": provider.client_secret or "",
                "code": code,
                "grant_type": "authorization_code",
            },
            client=self._http_client,
        )
        self._raise_on_error(payload, "WeChat authorization code exchange failed")
        token = payload.get("access_token")
        openid = payload.get("openid")
        if not token or not openid:
            raise ValueError("WeChat authorization code exchange failed")
        return OAuthTokenResult(access_token=str(token), extra={"openid": str(openid)})

    async def fetch_profile(
            self,
            provider: IdentityProvider,
            token: OAuthTokenResult,
    ) -> ExternalProfile:
        """拉取微信用户资料并归一化 openid/unionid

        Args:
            provider: 平台配置
            token: 平台令牌结果（extra 含 openid）

        Raises:
            ValueError: 微信返回错误或缺少主体
        """
        openid = str(token.extra.get("openid") or "")
        if not openid:
            raise ValueError("WeChat profile request failed")
        payload = await request_json(
            "GET",
            _USERINFO_URL,
            params={"access_token": token.access_token, "openid": openid, "lang": "zh_CN"},
            client=self._http_client,
        )
        self._raise_on_error(payload, "WeChat profile request failed")

        unionid = payload.get("unionid")
        subject = str(unionid) if unionid else openid
        subject_type = SUBJECT_TYPE_UNIONID if unionid else SUBJECT_TYPE_OPENID
        return ExternalProfile(
            provider_code=self.code,
            subject=subject,
            subject_type=subject_type,
            username=str(payload.get("nickname")) if payload.get("nickname") else None,
            email=None,
            avatar=str(payload.get("headimgurl")) if payload.get("headimgurl") else None,
            raw_profile={
                "openid": openid,
                "unionid": str(unionid) if unionid else None,
                "nickname": payload.get("nickname"),
            },
        )

    @staticmethod
    def _raise_on_error(payload: dict, message: str) -> None:
        """微信错误码归一化为统一失败

        Args:
            payload: 微信响应
            message: 归一化错误文案
        """
        errcode = payload.get("errcode")
        if errcode not in (None, 0, "0"):
            raise ValueError(message)

    async def probe(self, provider: IdentityProvider) -> int:
        """探测微信扫码授权端点可达性

        Args:
            provider: 平台配置

        Raises:
            ValueError: 端点不可达
        """
        return await probe_url(_AUTHORIZE_URL, client=self._http_client)
