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

"""沙箱运行时安全配置生成(S2安全纵深)

统一生成创建沙箱时注入的运行时环境变量与容器标签,
供 Standalone/Swarm 两个调度后端复用,保证行为一致:
- API访问令牌: 每沙箱唯一,写入env(沙箱侧校验)与标签(api侧回读)
- VNC密码: 按需注入,默认关闭
"""
import os
import uuid

from app.core.config import Settings

# 沙箱运行时标识前缀(默认 web-app, 可用 SANDBOX_LABEL_PREFIX 覆盖;
# 沿用旧部署的沙箱资源时请在 .env 设为旧名称, 否则旧资源无法被识别清理)
SANDBOX_LABEL_PREFIX = os.environ.get("SANDBOX_LABEL_PREFIX", "web-app")

# API访问令牌的容器标签键(get()时回读,供DockerSandbox构造请求头)
API_TOKEN_LABEL = f"{SANDBOX_LABEL_PREFIX}.sandbox.api-token"

# 沙箱归属标签: 所有动态创建的沙箱容器均携带,供部署/清理脚本按项目精确筛选,
# 避免共享Docker主机上按全局容器名误删其他项目的同名容器
SANDBOX_MANAGED_LABEL = f"{SANDBOX_LABEL_PREFIX}.sandbox.managed"


def build_runtime_security(settings: Settings) -> tuple[dict, dict]:
    """生成沙箱运行时安全环境变量与容器标签

    Returns:
        (env, labels): env为容器环境变量增量,labels为容器标签增量
    """
    env: dict = {}
    labels: dict = {SANDBOX_MANAGED_LABEL: "true"}

    if settings.sandbox_api_token_enabled:
        # 每沙箱唯一令牌: env供沙箱侧中间件校验,label供api侧get()回读
        token = uuid.uuid4().hex
        env["SANDBOX_API_TOKEN"] = token
        labels[API_TOKEN_LABEL] = token

    if settings.sandbox_vnc_password_enabled:
        env["VNC_PASSWORD"] = uuid.uuid4().hex

    return env, labels


def split_csv(value: str | None) -> list[str]:
    """按逗号切分配置值并去除空项

    Args:
        value: 原始配置值

    Returns:
        list[str]: 切分后的非空项
    """
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]
