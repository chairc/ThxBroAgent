#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全局异常处理器。

把业务异常与未捕获异常映射为统一响应体，并记录必要日志。
"""
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.application.errors.exceptions import AppException
from app.domain.agents.errors import DomainError
from app.interfaces.schemas import Response

logger = logging.getLogger(__name__)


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
                msg=e.msg,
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
                msg=e.msg,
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
        return JSONResponse(
            status_code=e.status_code,
            content=Response(
                code=e.status_code,
                msg=e.detail,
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
                msg="服务器出现异常请稍后重试",
                data={},
            ).model_dump()
        )