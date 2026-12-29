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

"""MCPClientManager 调用 Mixin。

负责任务级客户端的工具列表获取、invoke 调用与解析、参数类型纠正、
登录失效自愈重连与 MCP 内容解析。
"""
import asyncio
import json
import logging
import time
from typing import (
    Any,
    Dict,
    List,
    Optional,
    TYPE_CHECKING,
)

import anyio

from app.domain.agents.errors import ToolNotFoundError
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.mcp_runtime.helpers import (
    _MCP_INVOKE_TIMEOUT,
    _RECONNECT_COOLDOWN_SECONDS,
    _is_auth_expired_response,
    _server_tool_prefix,
    _truncate_tool_response,
    build_openai_tool_schemas,
)
from app.domain.app_config.models.app_config import (
    MCPServerAuthScheme,
)

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry


logger = logging.getLogger(__name__)


class MCPClientInvokeMixin:
    """MCPClientManager 调用与重连职责"""

    async def get_all_tools(self) -> List[Dict[str, Any]]:
        """获取所有MCP工具列表，返回LLM可以使用的工具参数声明列表并处理MCP的名字"""
        # 1.定义一个变量存储所有结果
        all_tools = []

        # 2.循环遍历所有缓存的工具
        for server_name, tools in self._tools.items():
            # 3.复用模块级schema构建(与连接池模式共享同一实现,防两套格式漂移)
            all_tools.extend(build_openai_tool_schemas(server_name, tools))

        return all_tools

    async def invoke(self, tool_name: str, arguments: Dict[str, Any]) -> ToolResult:
        """调用 MCP 工具

        Args:
            tool_name: 工具名
            arguments: 工具参数

        Returns:
            ToolResult: 调用结果
        """
        try:
            # 1.定义变量存储原始的服务名字+工具
            original_server_name = None
            original_tool_name = None

            # 2.循环遍历当前的所有mcp服务配置
            for server_name in self._mcp_config.mcpServers.keys():
                # 3.规范化前缀与生成侧一致(中文服务名slug化,双向可逆匹配)
                expected_prefix = _server_tool_prefix(server_name)

                # 4.判断工具名字是否以该服务名字为开头
                if tool_name.startswith(f"{expected_prefix}_"):
                    # 5.取出原始的服务名字+工具名字
                    original_server_name = server_name
                    original_tool_name = tool_name[len(expected_prefix) + 1:]
                    break

            # 6.判断服务名字+工具是否都存在
            if not original_server_name or not original_tool_name:
                raise ToolNotFoundError(f"服务器解析MCP工具不存在: {tool_name}")

            # 7.获取该工具所属的会话
            session = self._clients.get(original_server_name)
            if not session:
                return ToolResult(success=False, message=pick_localized(
                    f"MCP服务器[{original_server_name}]未连接",
                    f"MCP server [{original_server_name}] is not connected",
                    active_language(),
                ))

            # 8.强制转换LLM参数类型，匹配工具inputSchema声明
            #    防止LLM传thoughtNumber="1"(字符串)导致MCP类型校验失败无限重试(会话154ee551: 235次连续失败)
            tool_schema = None
            for cached_tool in self._tools.get(original_server_name, []):
                if cached_tool.name == original_tool_name:
                    tool_schema = cached_tool.inputSchema
                    break
            if tool_schema:
                arguments = self._coerce_arguments_by_schema(arguments, tool_schema)

            # 9.使用会话调用工具（超时保护：anyio.fail_after可取消anyio cancel scope内的协程，
            #    asyncio.wait_for无法取消，会话184bcad0验证3min+不超时）
            #    超时返回含 _timeout 标记的 ToolResult,由上层 MCPTool.invoke() 决策异步回退
            #    (MCPClientManager 不持有 callback_manager/background_tasks,无法自行转异步)
            try:
                with anyio.fail_after(_MCP_INVOKE_TIMEOUT):
                    result = await session.call_tool(original_tool_name, arguments)
            except TimeoutError:
                logger.error(f"Calling MCP tool [{tool_name}] timed out (>{_MCP_INVOKE_TIMEOUT}s)")
                # 返回含超时标记的 ToolResult,由 MCPTool.invoke() 调用 _auto_fallback_to_async
                return ToolResult(
                    success=False,
                    message=pick_localized(
                        f"调用MCP工具[{tool_name}]超时(>{_MCP_INVOKE_TIMEOUT}s)。"
                        f"此工具可能为异步任务,系统将自动转异步并返回task_id,"
                        f"请用 task_wait(task_id) 等待完成,避免同步阻塞。",
                        f"Calling MCP tool [{tool_name}] timed out (>{_MCP_INVOKE_TIMEOUT}s). "
                        f"This tool may be an async task; the system will switch to async mode and "
                        f"return a task_id. Use task_wait(task_id) to wait instead of blocking "
                        f"synchronously.",
                        active_language(),
                    ),
                    data={
                        "_timeout": True,
                        "_tool_name": original_tool_name,
                        "_arguments": arguments,
                    },
                )

            # 10.判断结果是否存在执行不同的操作
            if result:
                # 10.处理MCP工具生成的content：分离文本与图片
                text_parts, images = self._parse_mcp_content(result)
                text_data = "\n".join(text_parts) if text_parts else "工具执行成功"
                # 登录态失效守卫: 优先识别结构化错误码(契约层v2),文本特征词兜底;
                # 业务MCP返回未登录/登录已过期时优先尝试自愈重连
                # (长任务中token轮换导致的连接级失效,重连+新token即可恢复,无需暂停任务),
                # 自愈失败再打结构化标记由ReAct层暂停任务等待用户重新登录
                if _is_auth_expired_response(text_data):
                    logger.warning(
                        f"MCP tool [{tool_name}] returned a login-expired response (server={original_server_name}), "
                        f"attempting self-healing reconnect with new credentials"
                    )
                    healed = await self._reconnect_and_retry(
                        original_server_name, original_tool_name, arguments
                    )
                    if healed is not None:
                        return healed
                    logger.warning(
                        f"MCP tool [{tool_name}] self-healing reconnect failed, task will pause awaiting user re-login"
                    )
                    return ToolResult(
                        success=False,
                        message=pick_localized(
                            "业务系统登录状态已过期,任务已暂停等待用户重新登录;"
                            "用户重新登录并继续任务后,请重试本工具调用。"
                            f"原始响应: {text_data}",
                            "The business system login has expired; the task is paused waiting for "
                            "the user to log in again. After the user logs in and continues, retry "
                            f"this tool call. Original response: {text_data}",
                            active_language(),
                        ),
                        data={
                            "_auth_expired": True,
                            "_server": original_server_name,
                            "text": text_data,
                        },
                    )
                # 截断大响应,避免撑爆上下文窗口(保留头尾+省略提示)
                text_data = _truncate_tool_response(text_data)
                if images:
                    # 含图片：返回结构化data，供多模态消息构建器提取image_url块
                    return ToolResult(success=True, data={
                        "text": text_data,
                        "images": images,
                    })
                return ToolResult(success=True, data=text_data)
            else:
                return ToolResult(success=True, data="工具执行成功")
        except Exception as e:
            # 记录错误日志并返回失败的工具结果
            logger.error(f"Failed to call MCP tool [{tool_name}]: {str(e)}")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用MCP工具[{tool_name}]失败: {str(e)}",
                    f"Failed to call MCP tool [{tool_name}]: {str(e)}",
                    active_language(),
                ),
            )

    async def _reconnect_and_retry(
        self, server_name: str, original_tool_name: str, arguments: Dict[str, Any]
    ) -> Optional[ToolResult]:
        """登录失效自愈: 获取新凭证重连服务并重试一次调用

        场景: 任务初始化时建立的MCP连接持有token快照,长任务(定时任务/深度研究)
        运行期间token被续期轮换后,业务系统按请求头校验token导致连接失效。
        重连使用provider实时获取的最新凭证(读取路径含临期自动续期)即可恢复。

        守卫条件(全部满足才尝试,防止连接风暴与anyio上下文破坏):
        - 服务为sso_user/service_account策略且配置了对应provider
          (static_headers/none无动态凭证,重连无意义);
        - 与initialize同一asyncio Task(anyio要求context进出同Task);
        - 距上次自愈重连超过冷却窗口;
        - provider返回了与当前不同的新凭证(相同token重连必然同样失败)。

        Returns:
            自愈成功: 重试调用的ToolResult;自愈不适用或失败: None
            (调用方降级为标准登录失效流程: 任务暂停等待用户重新登录)
        """
        server_config = self._mcp_config.mcpServers.get(server_name) if self._mcp_config else None
        if not server_config:
            return None
        # 按策略守卫: 仅动态凭证策略可自愈,且须注入对应provider
        auth_scheme = server_config.resolved_auth_scheme
        if auth_scheme == MCPServerAuthScheme.USER_API_KEY:
            if not self._user_api_key_provider:
                return None
        elif auth_scheme == MCPServerAuthScheme.SERVICE_ACCOUNT:
            if not self._service_token_provider:
                return None
        else:
            return None
        if self._owner_task is not asyncio.current_task():
            # anyio cancel scope约束: 跨Task重入context会破坏上下文管理
            # (后台轮询Task等场景),跳过自愈走标准失效流程
            return None
        now = time.monotonic()
        if now - self._last_reconnect_at.get(server_name, 0.0) < _RECONNECT_COOLDOWN_SECONDS:
            return None

        # 1.按策略获取新凭证(无新凭证或与当前相同则重连无意义)
        try:
            if auth_scheme == MCPServerAuthScheme.SERVICE_ACCOUNT:
                fresh_token = await self._service_token_provider(server_config)
                current_token = self._service_tokens.get(server_name)
            else:
                fresh_token = await self._user_api_key_provider(server_name)
                current_token = self._user_api_keys.get(server_name)
        except Exception as e:
            logger.warning(f"Self-healing reconnect failed to fetch credentials (server={server_name}): {e}")
            return None
        if not fresh_token or fresh_token == current_token:
            return None

        # 2.更新凭证并重连服务(新连接的请求头携带新凭证)
        self._last_reconnect_at[server_name] = now
        if auth_scheme == MCPServerAuthScheme.SERVICE_ACCOUNT:
            self._service_tokens[server_name] = fresh_token
        else:
            self._user_api_keys[server_name] = fresh_token
        try:
            await self._connect_mcp_server(server_name, server_config)
        except asyncio.CancelledError:
            logger.warning(f"Self-healing reconnect cancelled (server={server_name})")
            await self._drain_leaked_cancellations()
            return None
        except Exception as e:
            logger.warning(f"Self-healing reconnect failed (server={server_name}): {e}")
            await self._drain_leaked_cancellations()
            return None

        session = self._clients.get(server_name)
        if not session:
            return None

        # 3.用新会话重试一次调用
        try:
            with anyio.fail_after(_MCP_INVOKE_TIMEOUT):
                result = await session.call_tool(original_tool_name, arguments)
        except TimeoutError:
            logger.warning(f"Retry call after self-healing reconnect timed out (server={server_name}, tool={original_tool_name})")
            return None
        if not result:
            return None

        text_parts, images = self._parse_mcp_content(result)
        text_data = "\n".join(text_parts) if text_parts else "工具执行成功"
        if _is_auth_expired_response(text_data):
            # 新token仍被拒绝: 凭证链可能已断裂,走标准失效流程
            logger.warning(f"Still returns login-expired response after self-healing reconnect (server={server_name})")
            return None

        logger.info(f"MCP login-expiry self-healing succeeded (server={server_name}, tool={original_tool_name})")
        text_data = _truncate_tool_response(text_data)
        if images:
            return ToolResult(success=True, data={"text": text_data, "images": images})
        return ToolResult(success=True, data=text_data)

    def _coerce_arguments_by_schema(
        self, arguments: Dict[str, Any], input_schema: Dict[str, Any]
    ) -> Dict[str, Any]:
        """根据工具inputSchema强制转换LLM参数类型

        LLM频繁将数值/布尔参数传为字符串(如thoughtNumber="1"而非1)，
        导致MCP服务器类型校验失败。本方法按schema properties的类型声明做转换。

        转换规则：
        - string→integer: 仅当字符串为纯数字
        - string→number: 仅当字符串为合法数值
        - string→boolean: "true"/"false"(不区分大小写)→True/False
        - string→array: JSON数组字符串→list
        - string→object: JSON对象字符串→dict
        - schema无type字段时: 按参数名关键词推断数值类型
        """
        if not arguments or not input_schema:
            return arguments

        properties = input_schema.get("properties", {})
        if not properties:
            return arguments

        coerced = dict(arguments)
        for key, value in coerced.items():
            if key not in properties:
                continue
            prop_schema = properties[key]
            coerced[key] = self._coerce_single_value(key, value, prop_schema)
        return coerced

    def _coerce_single_value(
        self, key: str, value: Any, prop_schema: Dict[str, Any]
    ) -> Any:
        """转换单个参数值"""
        # 非字符串值无需转换
        if not isinstance(value, str):
            return value

        prop_type = prop_schema.get("type")
        if not prop_type:
            # schema无type字段：按参数名关键词推断
            return self._infer_untyped_value(key, value)

        try:
            if prop_type == "integer":
                if value.strip().lstrip("-").isdigit():
                    return int(value)
            elif prop_type == "number":
                return float(value)
            elif prop_type == "boolean":
                if value.lower() == "true":
                    return True
                if value.lower() == "false":
                    return False
            elif prop_type == "array":
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            elif prop_type == "object":
                parsed = json.loads(value)
                if isinstance(parsed, dict):
                    return parsed
        except (ValueError, TypeError, json.JSONDecodeError):
            # 转换失败保留原值，让MCP服务器报具体错误
            pass
        return value

    @staticmethod
    def _infer_untyped_value(key: str, value: str) -> Any:
        """schema无type字段时，按参数名关键词推断数值类型

        参数名含number/count/total/index/seq/thought等关键词时推断为整数。
        """
        numeric_keywords = ("number", "count", "total", "index", "seq", "thought", "step", "limit", "size")
        if any(kw in key.lower() for kw in numeric_keywords):
            try:
                if value.strip().lstrip("-").isdigit():
                    return int(value)
                return float(value)
            except ValueError:
                pass
        return value

    @staticmethod
    def _parse_mcp_content(result: Any) -> tuple[List[str], List[Dict[str, str]]]:
        """解析MCP工具返回的content列表，分离文本与图片内容
        MCP协议支持TextContent(type=text)与ImageContent(type=image,data=base64,mimeType)。
        图片以{"data": base64, "mime_type": str}结构返回，供多模态消息构建器使用。"""
        text_parts: List[str] = []
        images: List[Dict[str, str]] = []
        if not hasattr(result, "content") or not result.content:
            return text_parts, images
        for item in result.content:
            item_type = getattr(item, "type", None)
            if item_type == "image" or (hasattr(item, "data") and not hasattr(item, "text")):
                img_data = getattr(item, "data", "")
                img_mime = getattr(item, "mimeType", None) or getattr(item, "mime_type", None) or "image/png"
                if isinstance(img_data, str) and img_data:
                    images.append({"data": img_data, "mime_type": img_mime})
            elif hasattr(item, "text"):
                text_parts.append(item.text)
            else:
                text_parts.append(str(item))
        return text_parts, images
