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

"""FastAPI 应用入口

只负责"应用实例 + 中间件 + 路由注册 + 指标端点"，其余装配交给组合根：

- 依赖工厂：`app.bootstrap.wiring.<domain>`
- 启动/关闭编排：`app.bootstrap.lifecycle.lifespan`
- 路由聚合：`app.interfaces.http.router`
"""
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app.bootstrap.lifecycle import lifespan
from app.bootstrap.wiring.agents import get_sandbox_pool
from app.core.config import get_settings
from app.core.metrics import refresh_runtime_gauges
from app.infrastructure.logging import setup_logging
from app.infrastructure.observability.runtime_gauges import RuntimeGaugeProvider
from app.interfaces.errors.exception_handlers import register_exception_handlers
from app.interfaces.http.router import router
from app.interfaces.middleware import AuthMiddleware

# 1.加载配置信息
settings = get_settings()

# 运行时指标采集器(装配层注入基础设施实现,共享指标模块不感知具体依赖)
_runtime_gauge_provider = RuntimeGaugeProvider(sandbox_pool_supplier=get_sandbox_pool)

# 2.初始化日志系统
setup_logging()
logger = logging.getLogger()

# 3.定义FastAPI路由tags标签
openapi_tags = [
    {
        "name": "状态模块",
        "description": "包含 **状态监测** 等API 接口，用于监测系统的运行状态。"
    }
]


# 4.创建API应用实例
app = FastAPI(
    title=f"{settings.app_name}通用智能体",
    description="这是一个通用的AI Agent系统，可以完全私有部署，使用A2A+MCP连接Agent/Tool，同时支持在沙箱中运行各种内置工具和操作",
    lifespan=lifespan,
    openapi_tags=openapi_tags,
    version="1.0.0",
)

# 5.配置CORS中间件,解决跨域问题
# 开发环境默认*(便于本地调试);生产环境通过.env的CORS_ALLOWED_ORIGINS显式指定前端域名
# _assert_production_secrets()会在env=production时拒绝沿用默认*启动
_cors_origins = [o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 6.注册全局认证中间件(强制所有业务接口携带JWT,白名单放行登录/健康检查/内部回调)
app.add_middleware(AuthMiddleware)

# 7.注册错误处理器
register_exception_handlers(app)

# 8.集成路由
app.include_router(router, prefix="/api")


# 9.T4.1: Prometheus指标端点(白名单放行+nginx限制内网,聚合uvicorn多worker指标)
@app.get("/api/metrics", include_in_schema=False)
async def prometheus_metrics() -> Response:
    """暴露 Prometheus 指标
    """
    from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
    from prometheus_client import multiprocess as mp

    refresh_runtime_gauges(_runtime_gauge_provider)  # 抓取时刷新pubsub池/预热池/DB池水位
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        mp.MultiProcessCollector(registry)
        body = generate_latest(registry)
    else:
        body = generate_latest()
    return Response(content=body, media_type=CONTENT_TYPE_LATEST)