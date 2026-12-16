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

"""A2A 客户端与工具

管理 Agent-to-Agent 连接、鉴权、委派调用与卡片缓存。
"""
import asyncio
import logging
import uuid
from contextlib import AsyncExitStack, suppress
from typing import Optional, Dict, Any, List, Tuple

import httpx

from app.domain.agents.errors import AgentServiceError
from app.domain.agents.language import active_language, pick_localized
from app.domain.app_config.models.app_config import A2AConfig, A2AAuthScheme, A2AServerConfig
from app.domain.agents.models.tool_result import ToolResult
from app.domain.bots.runtime.run_registry import (
    BotRunRegistry,
    HEARTBEAT_INTERVAL_SECONDS,
    STATUS_COMPLETED,
    STATUS_FAILED,
)
from app.domain.agents.tools.a2a_auth import (
    a2a_auth_block_reason,
    build_a2a_auth_headers,
)
from app.domain.agents.tools.a2a_card_cache import (
    load_agent_cards,
    save_agent_cards,
)
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.agents.tools.base import BaseTool, tool

logger = logging.getLogger(__name__)

_A2A_INIT_TIMEOUT = 10  # A2A服务初始化请求超时(秒)

# 调度护栏(借鉴Hermes delegate批次语义: 逐项超时/异常隔离/部分成功显式标注)
_A2A_CALL_FALLBACK_TIMEOUT = 300  # 配置缺失时的单次调用超时兜底(秒)
_A2A_TRANSIENT_RETRIES = 1  # 瞬态错误(网络/5xx)重试次数
_A2A_RESULT_TEXT_MAX_CHARS = 4000  # 归一化文本截断上限(上下文护栏)
_A2A_DELEGATE_MAX_TASKS = 10  # 单次并行委派任务数上限
_A2A_DELEGATE_FALLBACK_CONCURRENCY = 5  # 配置缺失时的委派并发兜底

"""
A2A客户端管理器的开发思路:
1.在Agent执行过程中, 有可能需要多次调用Remote-Agent，
  但是a2a中的agent-card.json请求是网络io, 相对耗时，
  所以需要缓存agent-card的相关信息, 只有在初始化A2A客户端的时候才初始化一次,
  更新a2a服务器的时候更新, 清除a2a客户端管理器时删除;
2.在前端UI交互中, 无论A2A服务器是否启动, 都会展示Card信息,
  但是呢, 在执行/规划Agent中, 我们只传递启用的A2A服务, 所以A2A客户端管理器必须动态接受配置;
3.一个A2A客户端会同时管理多个Agent, 但是不同的A2A服务有可能他们的name是一样的，
  需要考虑传递给Agent信息时的唯一性, 会配置多一个唯一的id;
4.由于使用httpx客户端, 这个客户端需要创建上下文/释放资源, 所以可以使用AsyncExitStack来管理
  异步上下文, 避免大量使用with..as的嵌套组合;
5.A2AClientManager的初始化非常耗时, 一次请求中只初始化一次;
6.A2A配置是写在config.yaml中的并直接暴露给开发者, 有可能开发者会手动修改config.yaml
  所以在使用的时候, 最多需要做多一次校验;
7.A2A客户端管理器只实现两个方法, 一个是get_remote_agent_cards、call_remote_agent;
8.A2A客户端管理器停止时必须清除对应资源, 涵盖了缓存, 异步上下文管理器避免资源泄露;
"""


class A2AClientManager:
    """A2A客户端管理器"""

    def __init__(
            self,
            a2a_config: Optional[A2AConfig] = None,
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        """构造函数，完成A2A客户端的初始化

        Args:
            a2a_config: A2A服务配置
            prompt_cache: 会话级提示词缓存(可选),用于持久化agent cards到Redis,
                避免每次初始化都发起网络请求;None时降级为纯内存(向后兼容)
        """
        self._a2a_config = a2a_config  # 配置
        self._server_configs: Dict[str, A2AServerConfig] = {
            cfg.id: cfg for cfg in (a2a_config.a2a_servers if a2a_config else [])
        }  # 服务配置索引(鉴权头/启停/委派前置校验)
        self._exit_stack: AsyncExitStack = AsyncExitStack()  # 上下文管理器
        self._httpx_client: Optional[httpx.AsyncClient] = None  # httpx客户端
        self._agent_cards: Dict[str, Any] = {}  # agent卡片
        self._initialized: bool = False  # 是否初始化
        self._prompt_cache = prompt_cache  # 提示词缓存(可选,agent cards Redis持久化)

    @property
    def agent_cards(self) -> Dict[str, Any]:
        """只读属性，返回agent卡片信息"""
        return self._agent_cards

    async def initialize(self, card_timeout_seconds: Optional[float] = None) -> None:
        """初始化所有已配置的 A2A 服务

        Args:
            card_timeout_seconds: Agent Card 获取超时秒数；None 使用默认值
        """
        # 1.检测是否已经初始化
        if self._initialized:
            return

        try:
            owned_ids = {
                cfg.id for cfg in (self._a2a_config.a2a_servers if self._a2a_config else [])
                if cfg.owner_user_id
            }
            # 2.尝试读取全局缓存的agent cards(跨会话共享)
            if self._prompt_cache:
                cached_cards = await load_agent_cards(self._prompt_cache)
                if cached_cards:
                    # 用户自建服务的卡片不得进入跨用户共享缓存,读缓存时同样剔除
                    self._agent_cards = {
                        card_id: card for card_id, card in cached_cards.items()
                        if card_id not in owned_ids
                    }
                    logger.info(
                        f"Loaded A2A agent cards from cache successfully: {len(self._agent_cards)}"
                    )
                    if not owned_ids:
                        self._initialized = True
                        return

            # 3.初始化httpx客户端
            self._httpx_client = await self._exit_stack.enter_async_context(
                httpx.AsyncClient(timeout=600),
            )

            # 4.记录日志并连接所有配置的a2a服务获取卡片信息
            logger.info(f"Loading {len(self._a2a_config.a2a_servers)} A2A services")
            blocked = [
                cfg.id for cfg in self._a2a_config.a2a_servers
                if a2a_auth_block_reason(cfg)
            ]
            if blocked:
                logger.warning(
                    f"A2A service outbound auth not configured, delegation disabled: {blocked} "
                    f"(an administrator must set auth_scheme and credentials in A2A config)"
                )
            await self._get_a2a_agent_cards(card_timeout_seconds)
            self._initialized = True
            logger.info("A2A client loaded successfully")

            # 5.回写agent cards到缓存(跨会话共享,加速后续初始化)
            # 用户自建卡片仅本次会话可见,只回写全局服务卡片
            await save_agent_cards(
                self._prompt_cache,
                {k: v for k, v in self._agent_cards.items() if k not in owned_ids},
            )
        except Exception as e:
            logger.error(f"Failed to load A2A client manager: {str(e)}")
            raise AgentServiceError(f"A2A客户端管理器加载失败: {str(e)}")

    async def _get_a2a_agent_cards(
            self,
            card_timeout_seconds: Optional[float] = None,
    ) -> None:
        """并发拉取尚未获得卡片的A2A服务AgentCard,单个失败不影响其它服务

        已有卡片的服务(全局缓存命中)不重复拉取;用户自建服务恒不在缓存中,必然拉取。
        """
        pending = [
            cfg for cfg in self._a2a_config.a2a_servers
            if cfg.id not in self._agent_cards
        ]
        if not pending:
            return
        timeout_seconds = card_timeout_seconds or _A2A_INIT_TIMEOUT
        results = await asyncio.gather(*(
            self._fetch_agent_card(cfg, timeout_seconds)
            for cfg in pending
        ))
        for cfg, agent_card in zip(pending, results):
            if agent_card is not None:
                self._agent_cards[cfg.id] = agent_card

    async def _fetch_agent_card(
            self,
            a2a_server_config: A2AServerConfig,
            timeout_seconds: float,
    ) -> Optional[Dict[str, Any]]:
        """拉取单个服务的AgentCard,失败返回None并记录告警"""
        try:
            # 出站鉴权: agent-card拉取同步携带该服务的凭证头(未配置时为空,委派阶段仍会拦截)
            response = await self._httpx_client.get(
                f"{a2a_server_config.base_url}/.well-known/agent-card.json",
                timeout=timeout_seconds,
                headers=build_a2a_auth_headers(a2a_server_config) or None,
            )
            response.raise_for_status()
            agent_card = response.json()
            agent_card["enabled"] = a2a_server_config.enabled
            return agent_card
        except Exception as e:
            logger.warning(f"Failed to load A2A service [{a2a_server_config.id}]: {str(e)}")
            return None

    async def invoke(self, agent_id: str, query: str, timeout_seconds: Optional[int] = None) -> ToolResult:
        """调用远程 Agent 完成一次请求

        Args:
            agent_id: 远程 Agent 标识
            query: 任务描述或问题
            timeout_seconds: 单次调用超时秒数；None 使用配置默认值

        Returns:
            ToolResult: 远程 Agent 的响应或失败信息
        """
        # 1.判断传递的agent_id是否存在
        if agent_id not in self._agent_cards:
            return ToolResult(success=False, message=pick_localized(
                "该远程Agent不存在", "This remote agent does not exist", active_language(),
            ))

        # 2.Agent存在，则取出端点信息
        agent_card = self._agent_cards.get(agent_id, {})
        url = agent_card.get("url", "")

        # 3.判断端点是否存在
        if url == "":
            return ToolResult(success=False, message=pick_localized(
                "该远程Agent调用端点不存在",
                "This remote agent has no call endpoint",
                active_language(),
            ))

        # 3.1 出站鉴权硬前置: 未配置/凭证缺失/服务停用一律拒绝,不发出任何请求
        blocked = self.delegation_block(agent_id)
        if blocked is not None:
            reason_code, reason_message = blocked
            from app.core.metrics import observe_a2a_delegation_blocked
            observe_a2a_delegation_blocked(reason_code)
            logger.warning(f"Refused to call remote Agent [{agent_id}]: {reason_message}")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用被A2A安全策略拦截: {reason_message}",
                    f"Call blocked by the A2A security policy: {reason_message}",
                    active_language(),
                ),
            )

        # 4.带超时+瞬态重试地发起调用(注入该服务的鉴权头)
        timeout = timeout_seconds or self._resolve_call_timeout()
        headers = self._build_headers(agent_id)
        try:
            payload = await self._send_message_with_retry(url, query, timeout, headers)
        except (httpx.TimeoutException, asyncio.TimeoutError):
            logger.warning(f"Calling remote Agent [{agent_id}:{url}] timed out ({timeout}s)")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用远程Agent[{agent_id}]超时({timeout}s), 可稍后重试或缩小任务范围",
                    f"Calling remote agent [{agent_id}] timed out ({timeout}s); retry later or "
                    f"reduce the task scope",
                    active_language(),
                ),
            )
        except Exception as e:
            logger.error(f"Error calling remote Agent [{agent_id}:{url}]: {str(e)}")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用远程Agent[{agent_id}:{url}]出错: {str(e)}",
                    f"Error calling remote agent [{agent_id}:{url}]: {str(e)}",
                    active_language(),
                ),
            )

        # 5.识别JSON-RPC协议级错误(HTTP 200但body为{"error":{...}}): 协议错误不判成功,
        # 避免LLM把远端拒绝/方法不存在等错误当成功结果继续推理
        payload_error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(payload_error, dict):
            error_detail = (
                payload_error.get("message")
                or payload_error.get("code")
                or "未知协议错误"
            )
            logger.warning(f"Remote Agent [{agent_id}:{url}] returned JSON-RPC protocol error: {error_detail}")
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"远程Agent[{agent_id}]返回协议错误: {error_detail}",
                    f"Remote agent [{agent_id}] returned a protocol error: {error_detail}",
                    active_language(),
                ),
            )

        # 6.归一化响应(text/state提取+raw保留), 供LLM直接消费
        normalized = self._normalize_a2a_response(payload)
        return ToolResult(success=True, message=pick_localized(
            "调用远程Agent成功", "Remote agent call succeeded", active_language(),
        ), data=normalized)

    async def _send_message_with_retry(
        self, url: str, query: str, timeout: int, headers: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """发送message/send请求(瞬态错误重试,借鉴Hermes连接级/命令级错误分类)

        瞬态=网络传输错误(TransportError)与服务端5xx,重试间隔1秒;
        超时已达完整窗口不重试;业务级失败(4xx/JSON-RPC error)不重试直接抛出。
        """
        last_error: Optional[Exception] = None
        for attempt in range(_A2A_TRANSIENT_RETRIES + 1):
            try:
                agent_response = await self._httpx_client.post(
                    url,
                    json=self._build_message_send_payload(query),
                    timeout=timeout,
                    headers=headers or None,
                )
                agent_response.raise_for_status()
                return agent_response.json()
            except httpx.TimeoutException as e:
                last_error = e  # 超时已耗尽完整窗口: 不再重试
                break
            except httpx.TransportError as e:
                last_error = e  # 其他网络级瞬态错误: 退避后重试
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500:
                    last_error = e  # 服务端5xx: 视为瞬态
                else:
                    raise  # 业务级失败不重试
            if attempt < _A2A_TRANSIENT_RETRIES:
                await asyncio.sleep(1)
                logger.info(f"A2A call transient error, retrying attempt {attempt + 1}: {url}")
        raise last_error  # type: ignore[misc]

    @staticmethod
    def _build_message_send_payload(query: str) -> dict:
        """构建A2A message/send JSON-RPC请求体"""
        return {
            "id": str(uuid.uuid4()),
            "jsonrpc": "2.0",
            "method": "message/send",
            "params": {
                "message": {
                    "messageId": str(uuid.uuid4()),
                    "role": "user",
                    "parts": [
                        {"kind": "text", "text": query},
                    ],
                },
            },
        }

    @staticmethod
    def _extract_text_from_parts(parts: Any) -> str:
        """从A2A parts数组中提取kind=text的文本(忽略非法结构)"""
        if not isinstance(parts, list):
            return ""
        texts = []
        for part in parts:
            if isinstance(part, dict) and part.get("kind") == "text":
                text = part.get("text")
                if isinstance(text, str) and text.strip():
                    texts.append(text.strip())
        return "\n".join(texts)

    @classmethod
    def _extract_text(cls, result: Any) -> str:
        """从A2A响应result中提取文本(兼容parts/message.parts/artifacts/history多形态)"""
        if not isinstance(result, dict):
            return ""
        # 候选文本来源按优先级排序(全部容错: 非dict/缺字段均跳过)
        sources: List[Any] = [result.get("parts")]
        message = result.get("message")
        if isinstance(message, dict):
            sources.append(message.get("parts"))
        artifacts = result.get("artifacts")
        if isinstance(artifacts, list):
            sources.extend(
                artifact.get("parts") for artifact in artifacts if isinstance(artifact, dict)
            )
        history = result.get("history")
        if isinstance(history, list) and history and isinstance(history[-1], dict):
            sources.append(history[-1].get("parts"))
        for source in sources:
            text = cls._extract_text_from_parts(source)
            if text:
                return text
        return ""

    @staticmethod
    def _extract_state(result: Any) -> str:
        """从A2A响应result中提取任务状态(兼容status.state/state/task.status.state)"""
        if not isinstance(result, dict):
            return ""
        for source in (
                result.get("status"),
                result,
                (result.get("task") or {}).get("status") if isinstance(result.get("task"), dict) else None,
        ):
            if isinstance(source, dict) and isinstance(source.get("state"), str):
                return source["state"]
        return ""

    def _normalize_a2a_response(self, payload: Any) -> dict:
        """归一化A2A响应: {state, text, raw}

        - text: 响应中的文本parts(≤_A2A_RESULT_TEXT_MAX_CHARS截断,上下文护栏)
        - state: 任务状态(working/completed/failed等,未知时为unknown)
        - raw: 原始响应(兼容既有消费方/排障)
        """
        result = payload.get("result") if isinstance(payload, dict) else None
        text = self._extract_text(result if result is not None else payload)
        if len(text) > _A2A_RESULT_TEXT_MAX_CHARS:
            text = text[:_A2A_RESULT_TEXT_MAX_CHARS] + "…(内容已截断)"
        state = self._extract_state(result if result is not None else payload) or "unknown"
        return {"state": state, "text": text, "raw": payload}

    def _resolve_call_timeout(self) -> int:
        """解析单次调用超时(配置优先,异常/缺失时兜底默认值)"""
        try:
            return int(self._a2a_config.call_timeout_seconds)
        except (AttributeError, TypeError, ValueError):
            return _A2A_CALL_FALLBACK_TIMEOUT

    def delegation_block(self, agent_id: str) -> Optional[Tuple[str, str]]:
        """判定远程Agent是否可出站调用

        Returns:
            None表示可调用;否则返回(拦截原因码, 可操作提示)
        """
        server_config = self._server_configs.get(agent_id)
        if server_config is None:
            return (
                "auth_unconfigured",
                "该A2A服务未找到有效配置(可能已删除),禁止委派",
            )
        if not server_config.enabled:
            return "service_disabled", f"该A2A服务[{agent_id}]已停用,禁止委派"
        reason = a2a_auth_block_reason(server_config)
        if reason:
            code = (
                "auth_unconfigured"
                if server_config.auth_scheme == A2AAuthScheme.NONE
                else "auth_missing"
            )
            return code, reason
        return None

    def is_delegation_allowed(self, agent_id: str) -> bool:
        """判断远程 Agent 当前是否允许委派

        Args:
            agent_id: 远程 Agent 标识

        Returns:
            bool: 允许委派返回 True
        """
        return self.delegation_block(agent_id) is None

    def _build_headers(self, agent_id: str) -> Dict[str, Any]:
        """构建该远程服务的出站鉴权头(配置缺失时为空,调用前已拦截)"""
        server_config = self._server_configs.get(agent_id)
        return build_a2a_auth_headers(server_config) if server_config else {}

    def _resolve_delegate_concurrency(self) -> int:
        """解析并行委派并发上限(配置优先,异常/缺失时兜底默认值)"""
        try:
            return max(1, int(self._a2a_config.delegate_max_concurrency))
        except (AttributeError, TypeError, ValueError):
            return _A2A_DELEGATE_FALLBACK_CONCURRENCY

    async def cleanup(self) -> None:
        """当退出A2A客户端管理器时，清除对应资源"""
        try:
            await self._exit_stack.aclose()
            self._agent_cards.clear()
            self._initialized = False
            logger.info("A2A client manager cleared successfully")
        except Exception as e:
            logger.error(f"Failed to clean up A2A client manager: {str(e)}")


class A2ATool(BaseTool):
    """A2A工具包，根据传递的完成A2A工具包的初始化"""
    name: str = "a2a"

    def __init__(
        self,
        prompt_cache: Optional[ISessionPromptCache] = None,
        session_id: str = "",
        bot_run_registry: Optional[BotRunRegistry] = None,
    ) -> None:
        """构造函数，完成工具包初始化

        Args:
            prompt_cache: 会话级提示词缓存(可选),用于持久化agent cards到Redis;
                None时降级为纯内存(向后兼容)
            session_id: 所属会话(委派运行实例归属,未提供时跳过注册表)
            bot_run_registry: Bot运行实例注册表(可选),用于心跳/终态/深度护栏;
                None时仅保留既有委派语义(向后兼容单测与直接调用方)
        """
        super().__init__()
        self._initialized: bool = False
        self.manager: Optional[A2AClientManager] = None
        self._prompt_cache = prompt_cache
        self._session_id = session_id
        self._bot_run_registry = bot_run_registry

    async def initialize(self, a2a_config: Optional[A2AConfig] = None) -> None:
        """初始化所有已配置的 A2A 服务

        Args:
            card_timeout_seconds: Agent Card 获取超时秒数；None 使用默认值
        """
        # 1.判断下是否已初始化
        if not self._initialized:
            # 2.初始化A2A客户端管理器(透传prompt_cache用于agent cards持久化)
            self.manager = A2AClientManager(a2a_config, prompt_cache=self._prompt_cache)
            await self.manager.initialize()
            self._initialized = True

    def get_capability_hint(self) -> Optional[str]:
        """返回A2A远程Agent能力摘要,供Planner规划阶段感知A2A能力

        类似MCP的capability_hint,让Planner在规划阶段能识别可委托的远程Agent,
        在步骤描述中引用"使用call_remote_agent委托XXX Agent完成XXX"。

        Returns:
            A2A能力摘要文本,无可用Agent时返回None
        """
        if not self._initialized or not self.manager or not self.manager.agent_cards:
            return None
        allowed = [
            (agent_id, card) for agent_id, card in self.manager.agent_cards.items()
            if self.manager.is_delegation_allowed(agent_id)
        ]
        if not allowed:
            return None
        lines = [
            f"[A2A远程Agent,共{len(allowed)}个,"
            f"使用get_remote_agent_cards查看详情,call_remote_agent调用,"
            f"多个独立子任务可delegate_remote_agents并行委派]"
        ]
        for agent_id, card in allowed:
            name = card.get("name", agent_id)
            desc = (card.get("description") or "")[:80]
            lines.append(f"  - {name}(id={agent_id}): {desc}")
        return "\n".join(lines)

    @tool(
        name="get_remote_agent_cards",
        description="获取可远程调用的Agent卡片信息, 包含Agent id、名称、描述、技能、请求端点等。",
        parameters={},
        required=[]
    )
    async def get_remote_agent_cards(self) -> ToolResult:
        """获取远程Agent卡片信息列表"""
        # 1.重组结构，将id填充到agent_card中
        agent_cards = []
        for id, agent_card in self.manager.agent_cards.items():
            block = self.manager.delegation_block(id)
            agent_cards.append({
                "id": id,
                **agent_card,
                # 委派前置状态透传给LLM: 不可委派时附原因,避免反复试错
                "delegation_allowed": block is None,
                "delegation_blocked_reason": block[1] if block else "",
            })

        # 2.组装ToolResult响应
        return ToolResult(
            success=True,
            message=pick_localized(
                "获取Agent卡片信息列表成功",
                "Agent card list loaded",
                active_language(),
            ),
            data=agent_cards,
        )

    @tool(
        name="call_remote_agent",
        description="根据传递的id+query(分配给远程Agent完成的任务query)调用远程Agent完成对应需求",
        parameters={
            "id": {
                "type": "string",
                "description": "需要调用远程agent的id, 格式参考get_remote_agent_cards()返回的数据结构",
            },
            "query": {
                "type": "string",
                "description": "需要分配给该远程Agent实现的任务/需求query",
            },
        },
        required=["id", "query"],
    )
    async def call_remote_agent(self, id: str, query: str) -> ToolResult:
        """调用远程 Agent 完成指定需求

        Args:
            id: 远程 Agent 标识
            query: 任务描述

        Returns:
            ToolResult: 调用结果
        """
        return await self.manager.invoke(agent_id=id, query=query)

    @tool(
        name="delegate_remote_agents",
        description=(
            "将多个相互独立的子任务一次性并行委派给多个远程Agent执行(批量调度), "
            "每项任务独立超时与错误隔离, 返回逐项结果与成功/失败统计。"
            "仅用于彼此无依赖的子任务;有依赖的任务请逐个call_remote_agent串行调用。"
        ),
        parameters={
            "tasks": {
                "type": "array",
                "description": (
                    "委派任务列表(最多10项), 每项为{agent_id: 远程Agent的id, "
                    "query: 分配给该Agent的任务query}"
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "agent_id": {"type": "string", "description": "远程Agent的id"},
                        "query": {"type": "string", "description": "分配给该Agent的任务query"},
                    },
                },
            },
        },
        required=["tasks"],
    )
    async def delegate_remote_agents(self, tasks: List[Dict[str, Any]]) -> ToolResult:
        """并行委派多个远程 Agent 任务

        Args:
            tasks: 委派任务列表，每项包含 agent_id 与 query

        Returns:
            ToolResult: 各子任务结果汇总
        """
        # 1.参数护栏: 结构校验+数量上限
        validated, error_message = self._validate_delegate_tasks(tasks)
        if error_message:
            return ToolResult(success=False, message=error_message)

        # 2.并发限流下逐项执行(单/多任务统一走batch路径,逐项超时+异常隔离)
        semaphore = asyncio.Semaphore(self.manager._resolve_delegate_concurrency())
        results = await asyncio.gather(
            *(self._delegate_one(item, semaphore) for item in validated)
        )

        # 3.聚合统计: 部分完成≠全部完成, 失败清单显式标注(对齐项目完备性红线)
        succeeded = [r for r in results if r["success"]]
        failed = [r for r in results if not r["success"]]
        if not succeeded:
            # 失败原因随汇总透传: Runner/Worker 只拿到 message, 丢掉单项 error 会让
            # 超时/鉴权/连接失败在交付摘要里退化成"全部失败"而无法排障
            reasons = [str(r.get("error") or "") for r in failed if r.get("error")]
            detail = f"; 失败原因: {reasons}" if reasons else ""
            summary = pick_localized(
                f"并行委派全部失败({len(failed)}/{len(results)}), "
                f"请检查远程Agent可用性{detail}",
                f"Parallel delegation failed entirely ({len(failed)}/{len(results)}). "
                f"Check remote agent availability"
                + (f"; failure reasons: {reasons}" if reasons else ""),
                active_language(),
            )
        elif failed:
            failed_desc = [(r["agent_id"], r.get("error") or "") for r in failed]
            summary = pick_localized(
                f"并行委派部分完成: 成功{len(succeeded)}/{len(results)}, "
                f"失败项{failed_desc}(结果中已标注,不可声明全部完成)",
                f"Parallel delegation partially completed: {len(succeeded)}/{len(results)} "
                f"succeeded; failed items {failed_desc} (marked in the result; do not claim full "
                f"completion)",
                active_language(),
            )
        else:
            summary = pick_localized(
                f"并行委派全部成功({len(succeeded)}/{len(results)})",
                f"All parallel delegations succeeded ({len(succeeded)}/{len(results)})",
                active_language(),
            )

        return ToolResult(
            success=bool(succeeded),
            message=summary,
            data={
                "succeeded": len(succeeded),
                "failed": len(failed),
                "results": results,
            },
        )

    @staticmethod
    def _validate_delegate_tasks(
            tasks: Any,
    ) -> tuple[List[Dict[str, str]], Optional[str]]:
        """校验并规范化委派任务列表

        Returns:
            (规范化任务列表, 错误信息); 校验通过时错误信息为None
        """
        if not isinstance(tasks, list) or not tasks:
            return [], pick_localized(
                "tasks参数必须为非空数组",
                "tasks must be a non-empty array",
                active_language(),
            )
        if len(tasks) > _A2A_DELEGATE_MAX_TASKS:
            return [], pick_localized(
                f"单次委派任务数超过上限({_A2A_DELEGATE_MAX_TASKS}), 请拆分后多次委派",
                f"Too many tasks in one delegation (max {_A2A_DELEGATE_MAX_TASKS}); split them "
                f"into several calls",
                active_language(),
            )

        validated: List[Dict[str, str]] = []
        for index, item in enumerate(tasks):
            if not isinstance(item, dict):
                return [], pick_localized(
                    f"第{index + 1}项任务格式错误, 每项须为含agent_id与query的对象",
                    f"Task #{index + 1} has an invalid format; each item must be an object with "
                    f"agent_id and query",
                    active_language(),
                )
            agent_id = item.get("agent_id")
            query = item.get("query")
            if not isinstance(agent_id, str) or not agent_id.strip():
                return [], pick_localized(
                    f"第{index + 1}项任务缺少有效的agent_id",
                    f"Task #{index + 1} is missing a valid agent_id",
                    active_language(),
                )
            if not isinstance(query, str) or not query.strip():
                return [], pick_localized(
                    f"第{index + 1}项任务缺少有效的query",
                    f"Task #{index + 1} is missing a valid query",
                    active_language(),
                )
            validated.append({"agent_id": agent_id.strip(), "query": query.strip()})
        return validated, None

    async def _delegate_one(
            self, item: Dict[str, str], semaphore: asyncio.Semaphore,
    ) -> Dict[str, Any]:
        """执行单个委派项(异常隔离: 任何异常转为该项失败,不影响兄弟项)"""
        agent_id, query = item["agent_id"], item["query"]

        # 出站鉴权前置校验: 未配置鉴权的服务不登记运行实例、不发起请求
        block = self.manager.delegation_block(agent_id) if self.manager else None
        if block:
            from app.core.metrics import observe_a2a_delegation_blocked
            observe_a2a_delegation_blocked(block[0])
            return self._failed_item(agent_id, query, pick_localized(
                f"委派被安全策略拦截: {block[1]}",
                f"Delegation blocked by the security policy: {block[1]}",
                active_language(),
            ))

        # Bot运行实例登记(深度护栏);注册表不可用时降级放行,不阻断委派主链路
        run_id = ""
        if self._bot_run_registry is not None:
            record, depth_error = await self._bot_run_registry.prepare_delegation(
                self._session_id, agent_id,
            )
            if depth_error:
                from app.core.metrics import observe_a2a_delegation_blocked
                observe_a2a_delegation_blocked("depth_exceeded")
                return self._failed_item(agent_id, query, depth_error)
            run_id = (record or {}).get("run_id", "")

        heartbeat_task = (
            asyncio.create_task(self._heartbeat_loop(run_id)) if run_id else None
        )
        result = ToolResult(success=False, message=pick_localized(
            "委派任务被取消", "Delegation task was cancelled", active_language(),
        ))
        async with semaphore:
            try:
                result = await self.manager.invoke(agent_id=agent_id, query=query)
            except Exception as e:
                logger.warning(f"Delegated task [{agent_id}] raised an error (isolated): {e}")
                result = ToolResult(success=False, message=pick_localized(
                    f"执行异常: {e}",
                    f"Execution error: {e}",
                    active_language(),
                ))
            finally:
                if heartbeat_task is not None:
                    heartbeat_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await heartbeat_task
                if run_id:
                    await self._bot_run_registry.finish(
                        run_id,
                        STATUS_COMPLETED if result.success else STATUS_FAILED,
                    )

        # 归一化单项结果(data为{state,text,raw}或None)
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "agent_id": agent_id,
            "query": query,
            "success": bool(result.success),
            "state": data.get("state", ""),
            "text": data.get("text", "") if result.success else "",
            "error": "" if result.success else result.message,
        }

    async def _heartbeat_loop(self, run_id: str) -> None:
        """委派执行期间周期刷新运行实例心跳(取消即停止)"""
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
            await self._bot_run_registry.heartbeat(run_id)

    @staticmethod
    def _failed_item(agent_id: str, query: str, error: str) -> Dict[str, Any]:
        """构造单项失败结果(与其他失败项结构一致)"""
        return {
            "agent_id": agent_id,
            "query": query,
            "success": False,
            "state": "",
            "text": "",
            "error": error,
        }
