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
@Time    : 2026/08/22 16:05

@File    : exception_handler.py
"""
import logging
import uuid

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.interfaces.schemas.base import Response
from .exceptions import AppException

logger = logging.getLogger(__name__)


def _new_trace_id() -> str:
    """生成本次异常的追踪ID(8位hex),用于响应与日志的关联检索"""
    return uuid.uuid4().hex[:8]


def _error_response(status_code: int, msg: str, trace_id: str, data=None) -> JSONResponse:
    """构建统一错误响应: 对外保留简洁文案,data中携带trace_id供排障检索"""
    payload = data if isinstance(data, dict) else {}
    payload = {**payload, "trace_id": trace_id}
    return JSONResponse(
        status_code=status_code,
        content=Response(code=status_code, msg=msg, data=payload).model_dump(),
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def app_exception_handler(req: Request, e: AppException) -> JSONResponse:
        """处理沙箱系统自定义业务异常，将所有状态统一响应结构"""
        trace_id = _new_trace_id()
        logger.error(f"AppException[trace_id={trace_id}]: {e.msg}")
        return _error_response(e.status_code, e.msg, trace_id, e.data)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(req: Request, e: HTTPException) -> JSONResponse:
        """处理FastAPI抛出的http异常，将所有状态统一响应结构"""
        trace_id = _new_trace_id()
        logger.error(f"HttpException[trace_id={trace_id}]: {e.detail}")
        return _error_response(e.status_code, str(e.detail), trace_id)

    @app.exception_handler(Exception)
    async def exception_handler(req: Request, e: Exception) -> JSONResponse:
        """处理沙箱系统中抛出的任意未定义异常，将所有状态码统一响应结构"""
        trace_id = _new_trace_id()
        logger.error(f"Exception[trace_id={trace_id}]: {str(e)}", exc_info=True)
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"服务器出现异常请稍后尝试(追踪ID: {trace_id})",
            trace_id,
        )
