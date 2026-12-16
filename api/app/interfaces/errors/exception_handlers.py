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

"""全局异常处理器。

把业务异常与未捕获异常映射为统一响应体，并记录必要日志；
响应体中的 `msg` 按请求语言渲染，关闭态恒为 legacy 中文。
"""
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.application.errors.exceptions import AppException
from app.core.i18n import localize_message, resolve_request_locale
from app.domain.agents.errors import DomainError
from app.interfaces.schemas import Response

logger = logging.getLogger(__name__)

# 未捕获异常的兜底文案（英文源）
_SERVER_ERROR_MESSAGE = "Server error, please try again later"


def _request_locale(req: Request) -> str:
    """解析本次请求应使用的语言

    Args:
        req: 请求对象

    Returns:
        受支持语言
    """
    return resolve_request_locale(req.headers.get("X-Locale"), req.headers.get("Accept-Language"))


def _localize(message: Any, req: Request) -> str:
    """按请求语言渲染异常文案

    Args:
        message: 异常文案，可为普通字符串或 `TranslatedText`
        req: 请求对象

    Returns:
        目标语言文案
    """
    return localize_message(message, _request_locale(req))


def register_exception_handlers(app: FastAPI) -> None:
    """处理项目中所有的异常并进行统一处理，涵盖：自定义业务状态异常、HTTP异常、通用异常

    Args:
        app: 应用
    """

    @app.exception_handler(AppException)
    async def app_exception_handler(req: Request, e: AppException) -> JSONResponse:
        """处理业务异常，将所有状态统一响应结构

        Args:
            req: 请求对象
            e: 异常对象
        """
        logger.error(f"AppException: {e.msg}")
        return JSONResponse(
            status_code=e.status_code,
            content=Response(
                code=e.status_code,
                msg=_localize(e.msg, req),
                data={}
            ).model_dump(),
        )

    @app.exception_handler(DomainError)
    async def domain_error_handler(req: Request, e: DomainError) -> JSONResponse:
        """处理领域异常，保持与业务异常一致的响应结构

        Args:
            req: 请求对象
            e: 异常对象
        """
        logger.error(f"DomainError: {e.msg}")
        return JSONResponse(
            status_code=e.status_code,
            content=Response(
                code=e.code,
                msg=_localize(e.msg, req),
                data={}
            ).model_dump(),
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(req: Request, e: HTTPException) -> JSONResponse:
        """处理FastAPI抛出的http异常，将所有状态统一响应结构

        Args:
            req: 请求对象
            e: 异常对象
        """
        logger.error(f"HTTPException: {e.detail}")
        detail = e.detail if isinstance(e.detail, str) else str(e.detail)
        return JSONResponse(
            status_code=e.status_code,
            content=Response(
                code=e.status_code,
                msg=_localize(detail, req),
                data={}
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def exception_handler(req: Request, e: Exception) -> JSONResponse:
        """处理项目中抛出的未定义的任意一场，将状态码统一设置为500

        Args:
            req: 请求对象
            e: 异常对象
        """
        logger.error(f"Exception: {str(e)}")
        return JSONResponse(
            status_code=500,
            content=Response(
                code=500,
                msg=_localize(_SERVER_ERROR_MESSAGE, req),
                data={},
            ).model_dump()
        )