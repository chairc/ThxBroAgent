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

"""MCP运行时配置版本号(AgentService单例白名单热更新)

背景(会话2e836493根因):
- ToolResultCache/IdempotentToolRegistry 的MCP白名单(cacheable_tools/idempotent_tools)
  在AgentService单例构建(进程启动)时从DB一次性加载;
- get_agent_service的配置签名热更新仅覆盖config.yaml文件, 不含DB白名单,
  管理端移除可缓存工具后运行副本仍用旧白名单继续缓存 → 轮询类工具
  "处理中"中间态被冻结缓存, 后续轮询永远命中旧快照, 导出流程卡死。

一致性策略(对齐user_tool_config_cache失效模式):
- 管理端任意MCP服务变更(增/删/改/启停) → Redis INCR版本号;
- get_agent_service将版本号纳入配置签名, 版本变化即重建单例,
  新会话立即使用新白名单(重建安全性由既有rebuild_lock+引用隔离保障);
- 失败语义: Redis异常仅warning, 签名退化为仅YAML内容(不阻塞变更主流程,
  最终一致兜底=进程重启)。
"""
import logging

logger = logging.getLogger(__name__)

# 版本号Key(多副本共享,任一副本INCR全局可见)
MCP_RUNTIME_VERSION_KEY = "mcp_runtime_config_version"


async def bump_mcp_runtime_version() -> None:
    """递增MCP运行时配置版本号(幂等递增, 静默失败)"""
    try:
        from app.infrastructure.storage.redis import get_redis
        await get_redis().client.incr(MCP_RUNTIME_VERSION_KEY)
        logger.info("MCP runtime config version incremented (whitelist and other runtime configs will hot reload)")
    except Exception as e:
        logger.warning(f"MCP runtime version increment failed (fallback to process restart): {e}")


async def get_mcp_runtime_version() -> str:
    """读取MCP运行时配置版本号(Redis异常返回空串,签名退化为仅YAML)"""
    try:
        from app.infrastructure.storage.redis import get_redis
        version = await get_redis().client.get(MCP_RUNTIME_VERSION_KEY)
        return str(version) if version is not None else "0"
    except Exception as e:
        logger.warning(f"MCP runtime version read failed (signature degrades to YAML only): {e}")
        return ""
