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
@Time    : 2025/05/10 17:17

@File    : main.py
"""
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.responses import Response

from app.core.config import get_settings
from app.core.matplotlib_config import setup_chinese_fonts
from app.core.middleware import auto_extend_timeout_middleware
from app.core.token_auth import register_token_auth
from app.interfaces.endpoints.routes import router
from app.interfaces.errors.exception_handler import register_exception_handlers


def setup_logging() -> None:
    """设置沙箱API应用日志"""
    # 1.获取项目配置
    settings = get_settings()

    # 2.获取根日志处理器
    root_logger = logging.getLogger()

    # 3.设置根日志处理器等级
    log_level = getattr(logging, settings.log_level)
    root_logger.setLevel(log_level)

    # 4.日志输出格式定义
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # 5.创建控制台日志输出处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(log_level)

    # 6.将控制台日志处理器添加到根日志处理器中
    root_logger.addHandler(console_handler)

    root_logger.info("Sandbox system logging module initialized")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI生命周期上下文管理器"""
    # 1.应用开始运行之前的操作
    logger.info("Sandbox system is initializing")

    try:
        setup_chinese_fonts()

        # 预加载 Python 内核常用模块(pandas/numpy/openpyxl/matplotlib)
        # fork 子进程将继承 sys.modules 缓存,避免重复 import 开销
        # 失败不阻塞启动: 内核服务内部有降级机制
        try:
            from app.services.python_kernel import get_kernel_service
            kernel = get_kernel_service()
            kernel.preload()
        except Exception as e:
            logger.warning(f"Python kernel preload failed (falling back to on-demand loading): {e}")

        yield
    finally:
        # 3.应用结束后的操作
        logger.info("Sandbox system shut down successfully")


# 1.初始化日志系统
setup_logging()
logger = logging.getLogger(__name__)

# 2.定义FastAPI路由tags标签
openapi_tags = [
    {
        "name": "文件模块",
        "description": "包含 **文件增删改查** 等 API 接口，用于实现对沙箱文件的操作。",
    },
    {
        "name": "Shell模块",
        "description": "包含 **执行/查看Shell** 等 API 接口，用于实现操控沙箱内部的 Shell 命令。",
    },
    {
        "name": "Supervisor模块",
        "description": "使用接口+Supervisor实现管理沙箱系统的程序逻辑",
    },
]

# 3.实例化FastAPI项目实例
app = FastAPI(
    title=f"{get_settings().app_name}沙箱系统",
    description="该沙箱系统中预装了Chrome、Python、Node.js，支持运行 Shell 命令、文件管理等功能",
    openapi_tags=openapi_tags,
    lifespan=lifespan,
    version="1.0.0",
)

# 4.注册API令牌认证(S2.1): 含启动期fail-closed配置校验,需先于路由生效
register_token_auth(app)

# 5.自动扩展超时中间件
app.middleware("http")(auto_extend_timeout_middleware)

# 6.CORS收敛(S2.5): 默认不启用(内网同源调用),配置来源后按白名单放行
cors_origins = [o.strip() for o in get_settings().sandbox_cors_origins.split(",") if o.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# 7.注册错误并处理
register_exception_handlers(app)

# 8.集成路由
app.include_router(router, prefix="/api")

# 9.运行时指标端点(S1.5): token中间件已放行该前缀,供内网Prometheus抓取
@app.get("/metrics")
async def metrics_endpoint() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
