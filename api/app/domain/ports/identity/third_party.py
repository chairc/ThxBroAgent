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

"""第三方登录平台适配器端口。

定义平台无关的 OAuth2 授权码流程契约；平台差异只允许出现在
`infrastructure/external/sso/providers` 的固定适配器中，应用层不出现平台名分支。
"""
from typing import Optional, Protocol

from app.domain.identity.models.third_party import ExternalProfile, IdentityProvider, OAuthTokenResult


class ThirdPartyAuthProvider(Protocol):
    """第三方授权码登录适配器协议"""

    code: str
    """平台标识，与 `identity_providers.code` 一致"""

    supports_pkce: bool
    """平台是否支持 PKCE(S256)"""

    def build_authorize_url(
            self,
            provider: IdentityProvider,
            redirect_uri: str,
            state: str,
            code_challenge: Optional[str] = None,
    ) -> str:
        """构建平台授权页地址

        Args:
            provider: 平台配置
            redirect_uri: 固定回调地址
            state: 一次性状态
            code_challenge: PKCE challenge(平台不支持时忽略)

        Returns:
            授权页完整 URL
        """
        ...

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
            code_verifier: PKCE verifier

        Returns:
            平台令牌结果（含平台附加参数）

        Raises:
            ValueError: 平台拒绝兑换或响应不可解析
        """
        ...

    async def fetch_profile(
            self,
            provider: IdentityProvider,
            token: OAuthTokenResult,
    ) -> ExternalProfile:
        """拉取并归一化用户资料

        Args:
            provider: 平台配置
            token: 平台令牌结果

        Returns:
            归一化后的外部资料

        Raises:
            ValueError: 平台拒绝请求、缺少主体或响应不可解析
        """
        ...

    async def probe(self, provider: IdentityProvider) -> int:
        """探测授权端点可达性，不交换令牌

        Args:
            provider: 平台配置

        Returns:
            请求耗时(毫秒)

        Raises:
            ValueError: 端点不可达或响应异常
        """
        ...
