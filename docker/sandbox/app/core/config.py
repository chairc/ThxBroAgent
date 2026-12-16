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
@Time    : 2026/08/22 15:30

@File    : config.py
"""
from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """沙箱API服务基础配置信息"""
    # 应用品牌名称(与主项目共用APP_NAME环境变量, 由API创建沙箱时注入)
    app_name: str = "NoName"
    log_level: str = "INFO"
    server_timeout_minutes: int = 60
    shell_default_timeout: int = 300
    shell_max_timeout: int = 600

    # === S1.1 Shell会话与内存资源治理 ===
    # 单沙箱活跃会话上限(业务实际1会话/沙箱,上限用于防御异常客户端;
    # 16为挤兑事故校准值: api侧省略session_id时每命令新建会话,8在长任务
    # 80+命令下于2分钟内耗尽,16+快速回收为双层缓冲,方案B落地后可回落)
    shell_max_active_sessions: int = 16
    # 空闲会话回收阈值(秒): 进程已结束且无新命令的会话超过此时长后回收。
    # 60s为挤兑事故校准值: 同步路径输出在completed时已收割,会话仅剩
    # console回读价值,60s足以覆盖api轮询窗口;1800s曾致容量耗尽后
    # 软锁死30分钟(会话c85db23a实测)
    shell_session_idle_ttl_seconds: int = 60
    # 单会话输出环形截断上限(字符): 超限保留末尾,防止长任务内存膨胀
    shell_max_session_output: int = 1048576
    # 单会话控制台记录条数上限: 超限淘汰最旧记录
    shell_max_console_records: int = 200

    # === S2.1 API访问令牌认证 ===
    # 非空时启用令牌校验: 请求头 X-Sandbox-Token 必须与之匹配(api侧创建容器时注入)
    sandbox_api_token: Optional[str] = None
    # 强制要求令牌(fail-closed): True且未配置令牌时应用拒绝启动,防止生产环境裸奔
    sandbox_api_token_required: bool = False

    # === S2.5 CORS收敛 ===
    # 逗号分隔的允许来源;空字符串=不启用CORS(内网同源调用),开发环境可设为 *
    sandbox_cors_origins: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()
