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

"""全局认证中间件 - 强制所有业务接口携带JWT令牌

设计说明:
参考MCP项目所有接口调用均需token的机制,通过Starlette中间件
在请求进入路由前校验Authorization头。白名单放行以下路径:
- /api/auth/sso/config, /api/auth/sso/callback, /api/auth/login, /api/auth/refresh: 登录流程
- /api/auth/registration*, /api/auth/register, /api/auth/email-login: 匿名注册与邮箱密码登录
- /api/status: 健康检查(K8s/Nginx探针)
- /api/internal/sandbox/callback: 沙箱内部回调(Docker网络隔离)
- /docs, /openapi.json, /redoc: API文档

其余所有路径必须携带有效的JWT access_token,否则返回401。

token传递方式(二选一):
1. Authorization头: Bearer {token} (标准方式,适用于fetch/XHR请求)
2. URL查询参数: ?token={token} (回退方式,适用于浏览器直接访问的文件下载等场景)
"""
import logging
from typing import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.i18n import localize_message, resolve_request_locale
from app.core.security import (
    _ACCESS_TOKEN_TYPE,
    _validate_token_payload,
    is_token_blacklisted,
    token_auth_version,
)
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)

# 401 文案（英文源，按请求语言渲染）
_TOKEN_MISSING = "Authentication token not provided"
_TOKEN_INVALID = "Invalid or expired authentication token"
_TOKEN_REVOKED = "The token has expired, please sign in again"

# 白名单路径前缀(无需认证)
_PUBLIC_PATH_PREFIXES = (
    "/api/auth/sso/config",
    "/api/auth/sso/callback",
    "/api/auth/login-methods",  # 登录页获取可用登录方式
    "/api/app-config/ui",  # 登录页/侧边栏获取平台名称与LOGO(仅展示信息)
    "/api/auth/login",
    # 注册/邮箱登录: 登录页在未登录状态读取注册渠道、申请验证码、建号与邮箱登录
    "/api/auth/registration",
    "/api/auth/register",
    "/api/auth/email-login",
    "/api/auth/refresh",
    "/api/auth/logout",
    # 第三方登录: authorize(login 意图)与 callback 必须匿名可达;
    # bindings/unbind 路由内部各自强制 get_current_user_id 校验
    "/api/auth/third-party/",
    # 注销恢复: 冻结账户无法再通过常规登录态访问, 这两个公开入口各自完成
    # 一次性验证码/密码再验证, 其余注销接口仍需登录
    "/api/auth/account-deletion/recovery-challenges",
    "/api/auth/account-deletion/cancel",
    # "/api/status",  # 详情端点需认证(安全组要求不放开);探针走下方/live
    "/api/status/live",  # 存活探针(零信息泄露): Docker健康检查专用
    "/api/desktop/latest-release",  # 桌面端EXE启动升级检查(仅版本元信息, AV轮)
    # 沙箱异步任务回调(Docker网络隔离, Batch 40 P11): 路径须与
    # sandbox_callback_routes 的 /internal/sandbox 前缀一致——历史条目
    # 误写 /api/sandbox/callback 与实际端点不匹配,回调被401拒绝,曾被
    # wrapper模板缺陷掩盖(wrapper崩溃回调从未发出),十五轮E2E方暴露
    "/api/internal/sandbox/callback",
    # Q4事件触发: 外部系统webhook入口(自身HMAC签名鉴权, 无需JWT)
    "/api/automation/webhook",
    # 资料库外链: 令牌本身即凭证, 路由层校验有效期/密码并按令牌+IP限流;
    # LIBRARY_ENABLED 或 LIBRARY_SHARE_LINK_ENABLED 关闭时路由统一404
    "/api/drive/public/",
    # U5: A2A 入站协议(自身 Bearer/API Key/HMAC 鉴权, 无需JWT;
    # 开关 A2A_INBOUND_MODE=off 时路由层统一 404, 不会在此泄露 Bot 信息)
    "/api/a2a/bots",
    # T4.1: Prometheus抓取端点(信息暴露面由nginx层location IP白名单收口——
    # 仅内网段可访问;容器网内Prometheus经dns_sd直抓api:8000,同属内网信任域)
    "/api/metrics",
    # "/docs",
    # "/openapi.json",
    # "/redoc",
)


def _unauthorized(request: Request, message: str) -> JSONResponse:
    """构造按请求语言渲染的 401 响应

    Args:
        request: 请求对象
        message: 英文源文案

    Returns:
        统一结构的 401 响应
    """
    locale = resolve_request_locale(
        request.headers.get("X-Locale"),
        request.headers.get("Accept-Language"),
    )
    return JSONResponse(
        status_code=401,
        content={"code": 401, "msg": localize_message(message, locale), "data": None},
    )


class AuthMiddleware(BaseHTTPMiddleware):
    """全局JWT认证中间件

    在路由分发前校验请求的Authorization头或token查询参数,
    白名单路径直接放行,其余路径要求有效JWT access_token。
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable]
    ):
        """处理请求分发

        Args:
            request: 请求对象
            call_next: 下游处理器
        """
        path = request.url.path

        # 白名单路径直接放行
        if path.startswith(_PUBLIC_PATH_PREFIXES):
            return await call_next(request)

        # OPTIONS预检请求直接放行(CORS)
        if request.method == "OPTIONS":
            return await call_next(request)

        # 提取token: 优先Authorization头,回退到URL查询参数(用于文件下载等浏览器直接访问场景)
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()
        else:
            token = request.query_params.get("token", "")

        if not token:
            return _unauthorized(request, _TOKEN_MISSING)

        # 校验JWT令牌类型与有效性
        try:
            payload = _validate_token_payload(token, _ACCESS_TOKEN_TYPE)
        except Exception:
            return _unauthorized(request, _TOKEN_INVALID)
        user_id = str(payload["sub"])

        # 校验令牌黑名单(登出失效); Redis 不可用时 fail-open，不阻断已认证请求
        if await is_token_blacklisted(token):
            return _unauthorized(request, _TOKEN_REVOKED)

        # 账户冻结/认证版本校验(fail closed): 注销受理后旧令牌立即失效
        try:
            async with get_uow() as uow:
                user = await uow.user.get_by_id(user_id)
        except Exception as e:
            logger.error("auth state lookup failed, denying request: %s", e)
            return JSONResponse(
                status_code=503,
                content={"code": 503, "msg": "The authentication service is temporarily unavailable", "data": None},
            )
        if not user or not user.is_active:
            return _unauthorized(request, _TOKEN_REVOKED)
        if token_auth_version(payload) != user.auth_version:
            return _unauthorized(request, _TOKEN_REVOKED)

        # 将已认证用户注入request.state,供下游依赖与 RBAC 复用(避免重复查库)
        request.state.user_id = user_id
        request.state.auth_version = user.auth_version
        request.state.user = user
        return await call_next(request)