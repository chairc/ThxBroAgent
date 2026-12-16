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

"""
@Time    : 2026/08/22 15:35

@File    : token_auth.py
"""
import logging
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.interfaces.schemas.base import Response

logger = logging.getLogger(__name__)

# 令牌请求头名称(与api侧DockerSandbox默认请求头保持一致)
TOKEN_HEADER = "X-Sandbox-Token"
# 免认证路径前缀: 文档与指标端点不携带业务语义,放行供运维探查
EXEMPT_PATH_PREFIXES = ("/metrics", "/docs", "/openapi.json", "/redoc")


def validate_token_config() -> None:
    """启动期令牌配置校验(fail-closed)

    sandbox_api_token_required=True 且未配置令牌时抛出异常,
    应用拒绝启动(supervisord会持续重启导致容器不健康,由api侧重建),
    防止生产环境在"应认证但未配置"状态下裸奔。
    """
    settings = get_settings()
    if settings.sandbox_api_token_required and not settings.sandbox_api_token:
        raise RuntimeError(
            "SANDBOX_API_TOKEN_REQUIRED=true 但未配置 SANDBOX_API_TOKEN,拒绝启动"
        )


async def api_token_auth_middleware(request: Request, call_next):
    """沙箱API访问令牌认证中间件(S2.1)

    多用户隔离: 每个沙箱容器创建时由api注入唯一令牌,仅持有令牌的
    属主(api实例)可访问该沙箱,防止其他会话/用户直接调用沙箱API
    造成浏览器登录态等运行时状态被越权使用。
    - 未配置令牌时不校验(灰度兼容,旧容器/直连开发模式可平滑过渡)
    - 校验使用 secrets.compare_digest 防时序攻击
    """
    settings = get_settings()
    token = settings.sandbox_api_token

    if (
            token
            and request.url.path.startswith("/api/")
            and not request.url.path.startswith(EXEMPT_PATH_PREFIXES)
    ):
        provided = request.headers.get(TOKEN_HEADER, "")
        if not secrets.compare_digest(provided, token):
            logger.warning(f"Rejected unauthorized sandbox API access: path={request.url.path}")
            return JSONResponse(
                status_code=401,
                content=Response(code=401, msg="无效的沙箱访问令牌", data={}).model_dump(),
            )

    return await call_next(request)


def register_token_auth(app: FastAPI) -> None:
    """注册令牌认证中间件并执行启动期配置校验"""
    validate_token_config()
    app.middleware("http")(api_token_auth_middleware)
