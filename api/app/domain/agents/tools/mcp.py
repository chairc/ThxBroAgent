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

"""MCP 客户端管理与工具。

负责 MCP 连接（stdio/SSE/HTTP）、鉴权、健康检查、工具发现与调用。
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
import uuid
from contextlib import AsyncExitStack
from typing import Optional, Dict, List, Any, Callable, Awaitable, TYPE_CHECKING
from urllib.parse import urlparse

import anyio
import httpx

from app.core.config import get_settings

from mcp import ClientSession, Tool, StdioServerParameters, stdio_client
from mcp.client.sse import sse_client
# mcp 1.x: streamablehttp_client 接受 headers/timeout 参数
# mcp 2.0: 改名为 streamable_http_client 且移除 headers/timeout(不兼容),故锁定 mcp<2.0.0
from mcp.client.streamable_http import streamablehttp_client

from app.domain.agents.errors import ToolNotFoundError
from app.domain.agents.language import active_language, pick_localized
from app.core.metrics import observe_mcp_server_health
from app.domain.ports.sandbox.contract import is_sandbox_path
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.agents.core.mcp_event_bus import get_mcp_event_bus

if TYPE_CHECKING:
    from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry
from app.domain.app_config.models.app_config import MCPConfig, MCPServerAuthScheme, MCPServerConfig, MCPTransport
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.mcp_auth import build_auth_headers, needs_auth_headers
from app.domain.observability.profiling.poll_stats import PollStatsCollector
from app.domain.agents.tools.base import BaseTool

"""
MCP客户端管理器的开发思路:
1.在Agent执行的过程中，有可能需要调用多次工具,
  但是因为MCP工具的每次获取都需要调用客户端会话的list_tools()方法,
  非常耗时, 所以需要我们缓存工具的参数信息, 只有在初始化的时候才调用一次,
  并且在销毁MCP客户端管理器的时候一并清除;
2.在前端UI交互中, 无论MCP服务是否启动, 都会显示工具列表信息,
  但是在Agent执行的过程中, 我们只会传递已启动的MCP服务,
  所以对于MCP客户端管理器来说, 可以根据接收的MCP配置的差异加载不同的服务器,
  而不是仅从配置文件中读取数据;
3.MCP客户端管理器会同时管理多个MCP服务, 有可能有stdio、sse、streamable_http等传输协议.
  需要根据传输协议的不同来创建客户端会话(ClientSession), 同时缓存会话;
4.另外有可能有一些环境变量是存储在我们整个系统中的, 在初始化MCP服务的时候，需要将传递进来的
  环境变量与系统的环境变量进行合并后传递给MCP服务;
5.使用AsyncExitStack异步上下文管理器来管理上下文，避免使用with多层嵌套;
6.MCPClientManager的初始化非常耗时, 所以需要有机制可以判断避免重复初始化;
7.由于config.yaml是直接暴露在项目中的, 所以在使用config.yaml进行初始化的时候必须二次校验;
8.同时缓存ClientSession+Tool-Schema, 一个是客户端会话, 一个是工具参数声明;
9.MCP客户端管理器在清除/停止使用的时候, 必须关闭异步上下文管理器、清除资源(ClientSession、Tool-Schema)、
  初始化标识等, 从而避免资源泄露;
"""

logger = logging.getLogger(__name__)

_MCP_CONNECT_TIMEOUT = 10  # MCP服务器HTTP连接超时(秒)
_MCP_HEALTH_CHECK_TIMEOUT = 5  # MCP服务器健康检查超时(秒)
# 预检整体超时(秒): 并行预检总上限,单服务5s+1s余量。
# 个别服务DNS/握手异常时整体降级为"不可达",不拖慢初始化、不阻断会话主流程
_MCP_PRECHECK_TIMEOUT = _MCP_HEALTH_CHECK_TIMEOUT + 1

# E5探测侧四成因(+健康/未知)判定口径,同时作为mcp_server_health_total的cause标签值
# 排障动作差异: auth→核对本地凭证; unreachable→查网络与服务状态;
# handshake/zero_tools→需联系对方系统确认MCP实现或工具注册; unknown→查日志定位
MCP_HEALTH_CAUSE_NONE = "none"                # 健康: 连接成功且工具列表非空
MCP_HEALTH_CAUSE_AUTH = "auth"                # 预检401/403鉴权失败
MCP_HEALTH_CAUSE_UNREACHABLE = "unreachable"  # 连接被拒/超时/DNS解析失败
MCP_HEALTH_CAUSE_HANDSHAKE = "handshake"      # 可达但MCP握手或工具列表协议交互失败
MCP_HEALTH_CAUSE_ZERO_TOOLS = "zero_tools"    # 可达且握手成功但服务端注册0个工具
MCP_HEALTH_CAUSE_UNKNOWN = "unknown"          # 未归类的连接异常

# MCP调用层超时常量（使用anyio.fail_after，asyncio.wait_for无法取消anyio cancel scope内的协程）
_MCP_INIT_TIMEOUT = 30        # session.initialize() 握手超时(秒)
_MCP_LIST_TOOLS_TIMEOUT = 15  # session.list_tools() 工具列表获取超时(秒)
_MCP_INVOKE_TIMEOUT = 120     # session.call_tool() 工具调用超时(秒)

# 批次45 同步超时自动转异步开关
# True时同步调用超时后代码层直接启动后台任务,不依赖LLM follow hint文本(批次44验证task_wait=0)
_MCP_SYNC_TIMEOUT_AUTO_ASYNC = True

# 工具响应最大长度(字符): 超限截断保留头尾,避免大响应撑爆上下文窗口
_MAX_TOOL_RESPONSE_LENGTH = 30000

# 登录态失效特征词(业务MCP返回的错误文案,命中即判定凭证过期触发任务暂停)。
# 仅收录强特征词防正常业务文本误判;弱词如"重新登录"必伴随强词出现,不单独收录。
# "请求未授权"/"unauthorized"/"invalid token": gateway对无效token返回的401文案,
# 未收录时被当普通失败透传,LLM盲目重试无法自愈(更多业务系统MCP接入的通用兜底)
_AUTH_EXPIRED_MARKERS = (
    "未登录", "登录已过期", "登录过期", "会话已过期", "会话过期",
    "身份已过期", "token已过期", "token expired", "not logged in",
    "请求未授权", "unauthorized", "invalid token", "invalid_token", "令牌无效",
)
# 错误响应为短文本(整段即错误消息),超长文本视为业务数据不参与判定
_AUTH_EXPIRED_TEXT_MAX_LEN = 300

# 契约层v2结构化错误码: 业务系统在错误文本头部写入[MCP_ERR:CODE]机器标记+顶层errorCode,
# 客户端优先读标记判定(服务端文案变更不影响自愈链路),文本特征词仅兜底未升级服务端
_MCP_ERR_TAG_RE = re.compile(r"^\[MCP_ERR:([A-Z_]+)\]")
MCP_ERROR_AUTH_EXPIRED = "AUTH_EXPIRED"


def _extract_structured_error_code(text: str) -> Optional[str]:
    """提取服务端结构化错误码(文本头部[MCP_ERR:CODE]标记),无标记返回None"""
    if not text:
        return None
    match = _MCP_ERR_TAG_RE.match(text.strip())
    return match.group(1) if match else None


def _is_auth_expired_response(text: str) -> bool:
    """登录态失效判定(契约层v2): 结构化错误码优先,文本特征词兜底

    结构化路径不受响应长度约束(标记位于文本头部,语义由服务端契约保证);
    兜底路径维持原有300字符上限,兼容仅返回文案的存量服务端。
    """
    code = _extract_structured_error_code(text)
    if code:
        return code == MCP_ERROR_AUTH_EXPIRED
    return _is_auth_expired_text(text)

# 登录失效自动重连冷却时间(秒): 同一服务短窗口内只重连一次,
# 防止凭证服务持续故障时每次调用都触发重连形成连接风暴
_RECONNECT_COOLDOWN_SECONDS = 30


def _server_tool_prefix(server_name: str) -> str:
    """服务名→工具名前缀(OpenAI function name仅允许[a-zA-Z0-9_-])

    中文等非法字符压缩为单个下划线;全非法时以名称哈希兜底(防不同中文名碰撞为空)。
    生成(get_all_tools)与解析(invoke/_get_upload_url)必须统一走本函数保证双向一致。
    会话92f7d1f0根因: 中文服务名"腾讯地图"直接拼入工具名,
    LLM API 校验tools[].function.name不匹配pattern返回400中断会话。
    """
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", server_name).strip("_-")
    if not slug:
        slug = hashlib.md5(server_name.encode("utf-8")).hexdigest()[:8]
    return slug if slug.startswith("mcp_") else f"mcp_{slug}"


def _is_auth_expired_text(text: str) -> bool:
    """判定MCP响应文本是否为登录态失效错误(短文本+强特征词双条件防误判)

    生产案例: MCP返回"调用失败: 未登录或登录已过期，请重新登录后再试",
    MCP协议层调用成功(HTTP 200)但业务层拒绝,原实现以success=True透传给LLM,
    导致LLM盲目重试。识别后打结构化标记由ReAct层暂停任务等待用户重新登录。
    """
    if not text or len(text) > _AUTH_EXPIRED_TEXT_MAX_LEN:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in _AUTH_EXPIRED_MARKERS)


def _truncate_tool_response(text: str, max_length: int = _MAX_TOOL_RESPONSE_LENGTH) -> str:
    """截断过长的工具响应文本,保留头尾并插入省略提示

    大响应(如全量数据导出)直接返回会撑爆LLM上下文窗口,
    截断后保留前半段(关键信息通常在开头)和后半段(汇总/结论通常在末尾)。
    """
    if len(text) <= max_length:
        return text
    half = max_length // 2
    return (
        f"{text[:half]}\n\n"
        f"...(已截断,原始长度{len(text)}字符)...\n\n"
        f"{text[-half:]}"
    )


def _append_hint_to_result(data: Any, hint: str) -> Any:
    """在工具结果末尾追加提示文本(提示文本自带前缀,如[系统提示])

    Args:
        data: 原始结果(str或dict或None)
        hint: 追加的提示文本(含前缀)

    Returns:
        追加提示后的结果(保持原类型):
        - str: 末尾追加提示
        - dict且含text字段: text字段末尾追加提示
        - 其他: 原样返回(防御性,不破坏非标准格式)
    """
    if isinstance(data, str):
        return data + f"\n\n{hint}"
    if isinstance(data, dict) and isinstance(data.get("text"), str):
        result = dict(data)
        result["text"] = result["text"] + f"\n\n{hint}"
        return result
    return data


# ---------------------------------------------------------------------------
# 查询类MCP工具重复轮询检测(三重感知:工具类型+参数+结果内容)
# ---------------------------------------------------------------------------

# 查询类工具关键词(名称含这些词的工具才可能触发轮询检测)
_QUERY_TOOL_KEYWORDS = frozenset({"list", "query", "status", "task", "search", "check", "fetch"})
# 排除关键词(名称含这些词的工具不视为查询类,即使包含查询关键词)
# 根因会话72d71cc6: 含get前缀的导出类工具被误判为查询类,导致按月提交被加退避提示
_NON_QUERY_TOOL_KEYWORDS = frozenset({
    "export", "create", "submit", "delete", "update",
    "add", "remove", "modify", "insert", "save", "upload",
})
# 异步任务未完成状态词(结果含这些词时才追加退避提示,避免"狼来了"效应)
_PENDING_STATE_KEYWORDS = frozenset({
    "处理中", "进行中", "未完成", "等待中", "排队中", "生成中",
    "pending", "processing", "running", "queued", "in_progress", "in-progress",
})
# 递增退避等待时间(秒),索引对应(调用次数-3),第3/4/5次分别建议60/120/180秒
_BACKOFF_SECONDS = (60, 120, 180)
# 参数级轮询触发阈值:同一查询(工具+参数完全相同)连续3次触发退避提示
_PARAM_BACKOFF_THRESHOLD = 3
# 工具级轮询触发阈值:同一查询类工具(不论参数)累计4次pending结果触发退避提示
# 根因会话d71e315f: LLM交替查询status=0/status=1规避参数级检测,需工具级累计计数
_TOOL_BACKOFF_THRESHOLD = 4
# 最大轮询次数提示阈值,达到此次数后强制建议停止轮询
_MAX_POLL_THRESHOLD = 10

# MCP 异步任务轮询常量(与退避检测常量对齐)
# 后台轮询递增退避序列(秒),与 _BACKOFF_SECONDS 一致
_MCP_POLL_BACKOFF_SECONDS = (60, 120, 180)
# 后台轮询最大尝试次数,与 _MAX_POLL_THRESHOLD 一致
_MCP_POLL_MAX_ATTEMPTS = 10


def _is_query_tool(tool_name: str) -> bool:
    """判断MCP工具是否为查询类工具(可触发轮询检测)

    精确化检测: 名称含查询关键词且不含排除关键词。
    排除导出/创建/删除类工具,避免对提交异步任务的操作误加退避提示。
    """
    name_lower = tool_name.lower()
    # 先检查排除关键词(优先级高)
    if any(kw in name_lower for kw in _NON_QUERY_TOOL_KEYWORDS):
        return False
    # 再检查查询关键词
    return any(kw in name_lower for kw in _QUERY_TOOL_KEYWORDS)


def _extract_result_text(data: Any) -> str:
    """从ToolResult.data中提取文本内容(用于状态检测)"""
    if isinstance(data, str):
        return data
    if isinstance(data, dict):
        text = data.get("text") or data.get("result") or data.get("data") or ""
        if isinstance(text, str):
            return text
        try:
            return json.dumps(text, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(text)
    return str(data) if data else ""


def _contains_pending_state(text: str) -> bool:
    """检测结果文本是否包含异步任务未完成状态词

    仅在任务确实未完成时返回True,触发退避提示。
    任务已完成或返回正常列表数据时返回False,不追加提示(避免"狼来了"效应)。
    """
    if not text:
        return False
    text_lower = text.lower()
    for keyword in _PENDING_STATE_KEYWORDS:
        if keyword in text_lower:
            return True
    return False


def build_openai_tool_schemas(server_name: str, tools: List[Tool]) -> List[Dict[str, Any]]:
    """把 MCP 原始工具列表转换为 OpenAI 工具声明

    Args:
        server_name: MCP 服务名
        tools: MCP 原始工具列表

    Returns:
        list[dict]: OpenAI function 工具声明
    """
    schemas = []
    for tool in tools:
        tool_name = f"{_server_tool_prefix(server_name)}_{tool.name}"
        schemas.append({
            "type": "function",
            "function": {
                "name": tool_name,
                "description": f"{tool.description or tool.name} [来源: {server_name}]",
                "parameters": tool.inputSchema,
            }
        })
    return schemas


def _build_backoff_hint(call_count: int, tool_name: str, is_tool_level: bool = False) -> str:
    """构建递增退避提示文本

    Args:
        call_count: 当前连续查询次数(>=触发阈值)
        tool_name: MCP工具名称
        is_tool_level: 是否为工具级触发(频繁查询同一工具,含参数切换),True时优先引导更换查询参数

    Returns:
        退避提示文本,包含参数更换建议(工具级)或递增等待建议(参数级)
    """
    language = active_language()
    if call_count >= _MAX_POLL_THRESHOLD:
        stop_zh = "基于已有数据推进任务,或向用户报告当前进度与等待原因"
        stop_en = "proceed with the existing data, or report the current progress and waiting reason to the user"
        if is_tool_level:
            stop_zh = (
                "基于已有数据推进任务,或向用户报告当前进度与等待原因。"
                "如仍需查询,必须更换查询参数(不传status或按fileName精确查询)"
            )
            stop_en = (
                "proceed with the existing data, or report the current progress and waiting "
                "reason to the user. If you still need to query, change the query parameters "
                "(omit status or query the target task by fileName)"
            )
        return pick_localized(
            f"[系统提示] 这是第{call_count}次查询'{tool_name}'且任务仍处理中。"
            f"已超过最大轮询次数({_MAX_POLL_THRESHOLD}次),请**停止轮询**,{stop_zh}。",
            f"[System hint] This is query #{call_count} for '{tool_name}' and the task is still "
            f"processing. The maximum poll count ({_MAX_POLL_THRESHOLD}) has been exceeded; "
            f"**stop polling** — {stop_en}.",
            language,
        )

    # 递增退避: 第3次→60s, 第4次→120s, 第5次→180s
    backoff_idx = min(call_count - _PARAM_BACKOFF_THRESHOLD, len(_BACKOFF_SECONDS) - 1)
    wait_seconds = _BACKOFF_SECONDS[backoff_idx]
    next_wait = _BACKOFF_SECONDS[min(backoff_idx + 1, len(_BACKOFF_SECONDS) - 1)]

    if is_tool_level:
        # 工具级触发:频繁查询同一工具(含参数切换),优先引导更换查询参数而非强制sleep
        # 根因: LLM查status=0发现目标任务消失后,想查status=1确认完成,却被强制sleep 120s
        # 修复: 将参数更换建议作为主要引导,sleep作为次要选项
        return pick_localized(
            f"[系统提示] 这是第{call_count}次查询'{tool_name}'且任务仍处理中"
            f"(检测到频繁查询同一工具)。**建议立即更换查询参数**: "
            f"推荐不传status一次查询所有状态,或按fileName精确查询目标任务——"
            f"任务完成后会从处理中列表消失,继续用相同参数查询无法发现已完成的任务。"
            f"如仍需等待,执行 shell_execute(sleep {wait_seconds}) 后再用**新参数**查询。"
            f"超过{_MAX_POLL_THRESHOLD}次后请停止轮询并报告进度。",
            f"[System hint] This is query #{call_count} for '{tool_name}' and the task is still "
            f"processing (frequent queries on the same tool detected). **Change the query "
            f"parameters now**: query all statuses at once without status, or query the target "
            f"task by fileName — finished tasks disappear from the processing list, so repeating "
            f"the same parameters can never reveal a completed task. If you still need to wait, "
            f"run shell_execute(sleep {wait_seconds}) and query again with **new parameters**. "
            f"After {_MAX_POLL_THRESHOLD} queries, stop polling and report progress.",
            language,
        )

    # 参数级触发:相同参数重复查询,引导退避等待
    return pick_localized(
        f"[系统提示] 这是第{call_count}次查询'{tool_name}'且任务仍处理中。"
        f"请执行 shell_execute(sleep {wait_seconds}) 等待后再查询,"
        f"下次建议等待{next_wait}秒。超过{_MAX_POLL_THRESHOLD}次后请停止轮询并报告进度。",
        f"[System hint] This is query #{call_count} for '{tool_name}' and the task is still "
        f"processing. Run shell_execute(sleep {wait_seconds}) and query again afterwards; the "
        f"next wait is suggested to be {next_wait} seconds. After {_MAX_POLL_THRESHOLD} queries, "
        f"stop polling and report progress.",
        language,
    )


class MCPClientManager:
    """MCP客户端管理器"""

    def __init__(
        self,
        mcp_config: Optional[MCPConfig] = None,
        user_api_key_provider: Optional[Callable[[str], Any]] = None,
        service_token_provider: Optional[Callable[[MCPServerConfig], Any]] = None,
    ) -> None:
        """构造函数，完成MCP客户端管理器的初步初始化

        Args:
            mcp_config: mcp配置信息
            user_api_key_provider: 用户级API Key获取函数(异步,接收server_name返回
                       key或None,user_api_key策略消费)。连接与登录失效自愈重连时
                       实时调用,凭证来源为管理员为用户分配MCP时配置的个人密钥
            service_token_provider: 服务级令牌获取函数(异步,接收MCPServerConfig返回
                       token或None,service_account策略消费)。初始化与自愈重连时实时调用
        """
        self._mcp_config: MCPConfig = mcp_config  # mcp配置信息
        self._user_api_key_provider = user_api_key_provider  # 用户级API Key实时获取函数
        self._service_token_provider = service_token_provider  # 服务级令牌实时获取函数
        self._service_tokens: Dict[str, str] = {}  # 各service_account服务的令牌快照(server_name→token)
        self._user_api_keys: Dict[str, str] = {}  # 各user_api_key服务的密钥快照(server_name→key)
        self._exit_stack: AsyncExitStack = AsyncExitStack()  # 异步上下文管理器
        self._clients: Dict[str, ClientSession] = {}  # 缓存的客户端会话
        self._tools: Dict[str, List[Tool]] = {}  # 缓存的MCP工具参数声明
        self._initialized: bool = False  # 是否初始化标识
        # 初始化所属asyncio Task: anyio要求context进入/退出在同一Task,
        # 登录失效自愈重连(重入context)必须校验调用方Task一致
        self._owner_task: Optional[asyncio.Task] = None
        # 各服务最近一次自愈重连时间戳(monotonic): 冷却窗口防连接风暴
        self._last_reconnect_at: Dict[str, float] = {}
        # 最近一次initialize的结构化失败明细(E5管理端可观测): 服务名→中文原因
        # 与连接日志一一对应,供管理端区分不可达/鉴权拒绝/连接异常,消除ok+tools:[]盲区
        self._last_init_failures: Dict[str, str] = {}
        # 最近一次initialize的成因码(E5四成因): 服务名→MCP_HEALTH_CAUSE_*,失败与零注册均记录
        self._last_init_causes: Dict[str, str] = {}
        # 握手成功但工具列表获取失败的服务(服务名→原因): 用于把"零注册"与"列表协议失败"区分开
        self._tools_listing_failures: Dict[str, str] = {}

    def get_last_init_failures(self) -> Dict[str, str]:
        """返回最近一次initialize的结构化失败明细(服务名→中文原因)副本

        空dict表示全部连接成功;管理端探测据此将"ok+tools:[]"盲区收口为
        unreachable/auth_required/handshake_failed/zero_tools 等可定位状态。
        """
        return dict(self._last_init_failures)

    def get_last_init_cause(self, server_name: str) -> Optional[str]:
        """返回服务最近一次初始化失败的成因码

        Args:
            server_name: MCP 服务名

        Returns:
            str | None: 成因码；未采集返回 None
        """
        return self._last_init_causes.get(server_name)

    @property
    def tools(self) -> Dict[str, List[Tool]]:
        """只读属性，返回缓存的MCP工具参数声明，键就是服务名字，值就是服务对应的工具声明"""
        return self._tools

    def get_active_servers(self) -> List[str]:
        """返回当前已建立会话的服务名(供常驻订阅/健康视图判定连接是否可用)"""
        return list(self._clients.keys())

    async def ping(self, server_name: str) -> bool:
        """探测已建立会话的 MCP 服务连通性

        Args:
            server_name: MCP 服务名

        Returns:
            bool: 可用返回 True
        """
        session = self._clients.get(server_name)
        if session is None:
            return False
        try:
            await session.send_ping()
            return True
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"MCP session [{server_name}] heartbeat failed: {e}")
            return False

    async def initialize(self) -> None:
        """连接所有已配置的 MCP 服务并加载工具"""
        # 1.检查下是否已经初始化成功
        if self._initialized:
            return

        # 2.记录宿主Task并实时获取动态凭证(provider优先,保证连接使用最新密钥)
        self._owner_task = asyncio.current_task()
        await self._refresh_user_api_keys()
        await self._refresh_service_tokens()

        try:
            # 3.记录日志并连接MCP服务器
            logger.info(f"Loaded {len(self._mcp_config.mcpServers)} MCP servers from config.yaml")
            await self._connect_mcp_servers()
            self._initialized = True
            logger.info("MCP client manager loaded successfully")
        except Exception as e:
            # 4.记录错误信息并直接抛出
            logger.error(f"Failed to load MCP client manager: {str(e)}")
            raise

    async def _refresh_user_api_keys(self) -> None:
        """实时获取全部user_api_key策略服务的个人密钥(初始化前调用)

        单服务获取异常隔离不影响其余服务;获取失败保留旧值(可能仍有效),
        由业务系统401触发自愈重连重新获取。
        """
        if not self._mcp_config or not getattr(self, "_user_api_key_provider", None):
            return
        for server_name, server_config in self._mcp_config.mcpServers.items():
            if server_config.resolved_auth_scheme != MCPServerAuthScheme.USER_API_KEY:
                continue
            try:
                api_key = await self._user_api_key_provider(server_name)
                if api_key:
                    self._user_api_keys[server_name] = api_key
                    logger.debug(f"MCP user key fetched in real time: server={server_name}")
            except Exception as e:
                logger.warning(f"Failed to fetch MCP user key (server={server_name}, keeping old value): {e}")

    async def _refresh_service_tokens(self) -> None:
        """实时获取全部service_account策略服务的令牌(初始化前调用)

        单服务获取异常隔离不影响其余服务;获取失败保留旧值(可能仍有效),
        由业务系统401触发自愈重连重新获取。
        """
        if not self._mcp_config or not self._service_token_provider:
            return
        for server_name, server_config in self._mcp_config.mcpServers.items():
            if server_config.resolved_auth_scheme != MCPServerAuthScheme.SERVICE_ACCOUNT:
                continue
            try:
                token = await self._service_token_provider(server_config)
                if token:
                    self._service_tokens[server_name] = token
                    logger.debug(f"MCP service token fetched in real time: server={server_name}")
            except Exception as e:
                logger.warning(f"Failed to fetch MCP service token (server={server_name}, keeping old value): {e}")

    @staticmethod
    async def _check_server_reachable(
        url: str,
        timeout: float = _MCP_HEALTH_CHECK_TIMEOUT,
        headers: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        """探测MCP服务器可达性,返回HTTP状态码(None=网络不可达)

        返回值语义:
        - None: 连接失败/超时(网络不可达)
        - 401/403: 服务可达但鉴权拒绝——连接握手必然失败,且失败路径伴随
          anyio取消泄漏毒化宿主任务调用方应直接跳过连接
        - 其余状态码/-1: 网络层可达,交由正式连接流程处理

        headers: requires_auth服务的鉴权头(用户凭证)。预检与正式连接必须
        使用同一凭证,否则无token预检对鉴权网关必然401,导致有效令牌用户被误杀。

        SSE端点GET为持续推流,等待完整响应体会挂起至超时,被误判不可达
        (腾讯地图mcp.map.qq.com/sse实锤);stream模式收到响应头即返回状态码,
        不读响应体,长连接(SSE)与普通端点(streamable_http)均适用
        """
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("GET", url, headers=headers) as response:
                    return response.status_code
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError):
            return None
        except Exception:
            # 其余异常按"可达但状态未知"处理,交由正式连接判定
            return -1

    @staticmethod
    async def _drain_leaked_cancellations(max_rounds: int = 3) -> None:
        """排干泄漏到当前任务的取消信号(生产cb362859/74f39151根因防御)

        streamablehttp_client对端故障(401鉴权失败/超时)时,其内部anyio
        TaskGroup的取消会逸出到宿主任务: 即使连接层已捕获CancelledError,
        残留取消仍会在宿主后续checkpoint重放击杀runner——且可多次到账
        (74f39151实锤: 单次中和后,清理阶段aclose触发的作用域退出仍重投
        取消,"取消处理被二次中断"仍死亡)。排空策略: 连续yield触发重放并
        经uncancel吸收,直到一轮无取消到账(上限max_rounds防真取消长循环);
        真实停止(用户/跨副本)不依赖取消传播——runner的stop_checker轮询
        停止标记终止,此处吞掉不改变停止语义。
        """
        for _ in range(max_rounds):
            try:
                await asyncio.sleep(0)
            except asyncio.CancelledError:
                current = asyncio.current_task()
                if current is not None and hasattr(current, "uncancel"):
                    current.uncancel()
                    logger.warning("Neutralized cancellation signal leaked into host task during MCP connection (drained)")
                    continue
                raise  # Python<3.11无uncancel,保守传播(由runner取消处理器兜底可见化)

    async def _connect_mcp_servers(self) -> None:
        """根据配置连接所有MCP服务,先并行预检可达性再顺序连接

        并行预检: 多个HTTP可达性检查同时进行,避免串行等待超时。
        顺序连接: AsyncExitStack要求enter_async_context和aclose在同一Task中,
        因此连接操作不能通过asyncio.gather并行(会创建子Task导致anyio cancel scope冲突)。
        """
        if not self._mcp_config or not self._mcp_config.mcpServers:
            return
        # E5: 重置结构化失败明细/成因/工具列表失败(每次initialize重新采集)
        self._last_init_failures = {}
        self._last_init_causes = {}
        self._tools_listing_failures = {}

        # 0.刷新用户密钥快照(预检与正式连接同凭证;初始化外的探测路径同样生效)
        await self._refresh_user_api_keys()

        # 1.并行预检所有HTTP类服务的可达性
        # 预检凭证与正式连接保持一致: 需鉴权策略服务注入对应鉴权头,
        # 防止无token预检对鉴权网关恒401而误杀有效令牌用户(1a38912回归)
        reachability_tasks = {}
        for server_name, server_config in self._mcp_config.mcpServers.items():
            if server_config.url and server_config.transport != MCPTransport.STDIO:
                precheck_headers = (
                    self._build_auth_headers(server_name, server_config)
                    if needs_auth_headers(server_config)
                    else None
                )
                reachability_tasks[server_name] = self._check_server_reachable(
                    server_config.url, headers=precheck_headers
                )

        reachable_results: Dict[str, Any] = {}
        if reachability_tasks:
            try:
                results = await asyncio.wait_for(
                    asyncio.gather(*reachability_tasks.values(), return_exceptions=True),
                    timeout=_MCP_PRECHECK_TIMEOUT,
                )
            except asyncio.TimeoutError:
                # 预检整体超时降级: 未返回的服务按不可达处理,不阻塞初始化与会话主流程
                logger.warning(
                    f"MCP service precheck overall timed out (>{_MCP_PRECHECK_TIMEOUT}s), unfinished services treated as unreachable"
                )
                results = [None] * len(reachability_tasks)
            reachable_results = dict(zip(reachability_tasks.keys(), results))

        # 2.顺序连接可达的服务(AsyncExitStack要求同一Task内连接和清理)
        failed_servers: List[str] = []
        for server_name, server_config in self._mcp_config.mcpServers.items():
            # 跳过预检不可达/鉴权拒绝的HTTP服务
            if server_name in reachable_results:
                result = reachable_results[server_name]
                if isinstance(result, Exception) or result is None:
                    logger.warning(f"MCP server [{server_name}] precheck unreachable, skipping connection")
                    failed_servers.append(server_name)
                    self._record_init_failure(
                        server_name, MCP_HEALTH_CAUSE_UNREACHABLE,
                        "预检不可达(连接被拒/超时/DNS解析失败)",
                    )
                    continue
                if result in (401, 403):
                    # 鉴权拒绝的握手失败伴随anyio取消泄漏(生产cb362859根因),
                    # 直接跳过,不进入连接流程
                    logger.warning(
                        f"MCP server [{server_name}] precheck returned {result} auth rejection, skipping connection "
                        f"(valid credentials required, e.g. SSO user credentials)"
                    )
                    failed_servers.append(server_name)
                    self._record_init_failure(
                        server_name, MCP_HEALTH_CAUSE_AUTH,
                        f"预检返回{result}鉴权拒绝(需有效凭证,如SSO用户凭证)",
                    )
                    continue

            try:
                await self._connect_mcp_server(server_name, server_config)
            except asyncio.CancelledError:
                logger.error(f"Task cancelled while connecting MCP server [{server_name}] (usually service unreachable)")
                failed_servers.append(server_name)
                self._record_init_failure(
                    server_name, MCP_HEALTH_CAUSE_UNREACHABLE,
                    "连接被取消(通常为服务不可达)",
                )
                # 中和anyio取消泄漏: 残留取消会在宿主后续checkpoint重放并击杀
                # 宿主任务,此处排干后继续连接剩余服务器
                await self._drain_leaked_cancellations()
                continue
            except Exception as e:
                cause = self._classify_connect_exception(e)
                logger.error(f"Error connecting MCP server [{server_name}]: {str(e)}")
                failed_servers.append(server_name)
                self._record_init_failure(server_name, cause, f"连接异常: {e}")
                continue

            # E5: 连接成功后再按工具清单状态细分成因——握手后列表失败/零注册/健康
            listing_error = self._tools_listing_failures.get(server_name)
            if listing_error:
                logger.warning(f"MCP server [{server_name}] handshake succeeded but tool listing failed: {listing_error}")
                failed_servers.append(server_name)
                self._record_init_failure(
                    server_name, MCP_HEALTH_CAUSE_HANDSHAKE,
                    f"MCP握手后工具列表获取失败: {listing_error}",
                )
                continue
            if not self._tools.get(server_name):
                logger.warning(
                    f"MCP server [{server_name}] reachable and handshake succeeded, but the server registered 0 tools"
                )
                # 零注册不是连接失败: 不计入failed_servers,但记录成因供管理端与指标区分
                self._record_init_failure(
                    server_name, MCP_HEALTH_CAUSE_ZERO_TOOLS,
                    "服务可达且握手成功,但服务端注册0个工具(需对方系统确认工具注册)",
                )
                continue
            self._record_init_success(server_name)

        # 循环级兜底排干: 末位服务器的泄漏在循环内已无下一个await触发点,
        # 不排干将重放于宿主(runner消息循环)的第一处await(74f39151: 单次
        # 中和后仍有一次重投到账, 多轮排干至静默)
        await self._drain_leaked_cancellations()

        # 3.输出连接汇总日志
        total = len(self._mcp_config.mcpServers)
        succeeded = total - len(failed_servers)
        if failed_servers:
            logger.warning(f"MCP server connection complete: {succeeded}/{total} succeeded, failed: {failed_servers}")
        else:
            logger.info(f"MCP server connection complete: all {succeeded} servers connected successfully")

    def _record_init_failure(self, server_name: str, cause: str, reason: str) -> None:
        """记录单服务探测失败/异常成因(视图明细与指标同源,指标失败不影响业务)

        zero_tools 属"链路成功但服务端空注册",result记为ok,避免与连接失败混算。
        """
        self._last_init_failures[server_name] = reason
        self._last_init_causes[server_name] = cause
        result = "ok" if cause == MCP_HEALTH_CAUSE_ZERO_TOOLS else "failed"
        observe_mcp_server_health(server_name, cause, result)

    def _record_init_success(self, server_name: str) -> None:
        """记录单服务探测健康(连接成功且工具列表非空)"""
        self._last_init_causes[server_name] = MCP_HEALTH_CAUSE_NONE
        observe_mcp_server_health(server_name, MCP_HEALTH_CAUSE_NONE, "ok")

    @staticmethod
    def _classify_connect_exception(error: Exception) -> str:
        """连接异常→成因码(稳定判定依据: 异常类型/异常来源模块/握手超时标记)

        - unreachable: 网络层异常(连接被拒/超时/DNS/OS级错误)
        - handshake:   MCP协议库异常(mcp.*模块)或本模块握手超时标记
        - unknown:     其余异常(配置/参数等,需查日志定位,不与网络故障混归)
        """
        network_errors = (
            ConnectionError,
            TimeoutError,
            OSError,
            httpx.ConnectError,
            httpx.TimeoutException,
            httpx.NetworkError,
        )
        if isinstance(error, network_errors):
            return MCP_HEALTH_CAUSE_UNREACHABLE
        if type(error).__module__.split(".")[0] == "mcp" or "握手" in str(error):
            return MCP_HEALTH_CAUSE_HANDSHAKE
        return MCP_HEALTH_CAUSE_UNKNOWN

    async def _connect_mcp_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据传递的服务名字+服务配置连接到单个MCP服务"""
        try:
            # 1.获取mcp服务的传输协议
            transport = server_config.transport

            # 2.根据不同的传输协议调用不同的方法连接MCP服务器
            if transport == MCPTransport.STDIO:
                await self._connect_stdio_server(server_name, server_config)
            elif transport == MCPTransport.SSE:
                await self._connect_sse_server(server_name, server_config)
            elif transport == MCPTransport.STREAMABLE_HTTP:
                await self._connect_streamable_http_server(server_name, server_config)
            else:
                raise ValueError(f"MCP服务[{server_name}]使用了不支持的传输协议: {transport}")
        except Exception as e:
            # 3.记录日志并抛出异常
            logger.error(f"Error connecting MCP server [{server_name}]: {str(e)}")
            raise

    def _build_auth_headers(
        self, server_name: str, server_config: MCPServerConfig
    ) -> Dict[str, Any]:
        """按鉴权策略构建MCP服务请求头(委托mcp_auth纯函数)

        策略分发: user_api_key注入用户个人密钥; service_account注入服务级
        client_credentials令牌; static_headers/none仅透传配置头。

        Args:
            server_name: MCP服务名(日志定位与密钥快照索引)
            server_config: MCP服务配置

        Returns:
            合并后的请求头字典(原有headers + 按策略注入的鉴权头)
        """
        return build_auth_headers(
            server_name,
            server_config,
            user_api_key=self._user_api_keys.get(server_name),
            service_token=self._service_tokens.get(server_name),
        )

    def _build_message_handler(self, server_name: str) -> Callable[[Any], Awaitable[None]]:
        """构建MCP会话消息处理器: 服务端推送通知转发到进程内事件总线

        仅处理ServerNotification(其他请求/异常消息忽略),总线内部再异步扇出,
        避免阻塞会话接收循环;任何异常都不得影响MCP连接本身。
        """
        async def _handler(message: Any) -> None:
            try:
                get_mcp_event_bus().publish_notification(server_name, message)
            except Exception as e:
                logger.debug(f"Failed to forward MCP notification (ignored): server={server_name}, err={e}")

        return _handler

    async def _connect_stdio_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据服务名字+配置连接stdio服务"""
        # 1.从配置中提取相关命令信息
        command = server_config.command
        args = server_config.args
        env = server_config.env

        # 2.检查command是否存在
        if not command:
            raise ValueError("连接stdio-mcp服务器需要配置command命令")

        # 3.构建stdio连接参数
        server_parameters = StdioServerParameters(
            command=command,
            args=args,
            env={**os.environ, **env},
        )

        try:
            # 4.使用异步上下文管理器创建传输协议
            stdio_transport = await self._exit_stack.enter_async_context(
                stdio_client(server_parameters),
            )
            read_stream, write_stream = stdio_transport

            # 5.根据读取与写入流构建会话(挂载服务端推送通知处理器,供Q4 mcp_event订阅)
            session: ClientSession = await self._exit_stack.enter_async_context(
                ClientSession(
                    read_stream, write_stream,
                    message_handler=self._build_message_handler(server_name),
                ),
            )

            # 6.初始化MCP服务会话（握手超时保护）
            try:
                with anyio.fail_after(_MCP_INIT_TIMEOUT):
                    await session.initialize()
            except TimeoutError:
                raise RuntimeError(f"stdio-mcp服务器[{server_name}]握手超时(>{_MCP_INIT_TIMEOUT}s)")

            # 7.缓存对应的mcp连接客户端
            self._clients[server_name] = session

            # 8.缓存对应mcp服务的工具列表
            await self._cache_mcp_server_tools(server_name, session)
            logger.info(f"Connected to stdio-mcp server successfully: {server_name}")
        except Exception as e:
            # 记录错误日志并直接抛出异常
            logger.error(f"Failed to connect to stdio-mcp server: {str(e)}")
            raise

    async def _connect_sse_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据服务名字+配置连接sse服务"""
        # 1.提取sse服务器的连接url并判断是否存在
        url = server_config.url
        if not url:
            raise ValueError("连接sse-mcp服务器需要配置url")

        # 2.预检：快速检查服务器是否网络可达，避免不可达时anyio任务组抛出CancelledError
        if not await self._check_server_reachable(url):
            raise ConnectionError(f"sse-mcp服务器[{server_name}]不可达: {url}")

        try:
            # 3.按鉴权策略构建请求头(需鉴权策略注入对应凭证头)
            auth_headers = self._build_auth_headers(server_name, server_config)
            # 4.建立sse连接（设置较短连接超时）
            sse_transport = await self._exit_stack.enter_async_context(
                sse_client(url=url, headers=auth_headers, timeout=_MCP_CONNECT_TIMEOUT),
            )
            read_stream, write_stream = sse_transport

            # 4.创建客户端会话(挂载服务端推送通知处理器,供Q4 mcp_event订阅)
            session: ClientSession = await self._exit_stack.enter_async_context(
                ClientSession(
                    read_stream, write_stream,
                    message_handler=self._build_message_handler(server_name),
                ),
            )

            # 5.初始化MCP服务会话（握手超时保护）
            try:
                with anyio.fail_after(_MCP_INIT_TIMEOUT):
                    await session.initialize()
            except TimeoutError:
                raise RuntimeError(f"sse-mcp服务器[{server_name}]握手超时(>{_MCP_INIT_TIMEOUT}s)")

            # 6.缓存对应的mcp连接客户端
            self._clients[server_name] = session

            # 7.缓存对应mcp服务的工具列表
            await self._cache_mcp_server_tools(server_name, session)
            logger.info(f"Connected to sse-mcp server successfully: {server_name}")
        except Exception as e:
            # 8.记录错误日志并直接抛出异常
            logger.error(f"Failed to connect to sse-mcp server: {str(e)}")
            raise

    async def _connect_streamable_http_server(self, server_name: str, server_config: MCPServerConfig) -> None:
        """根据服务名字+配置连接streamable-http服务"""
        # 1.提取streamable-http服务器的连接url并判断是否存在
        url = server_config.url
        if not url:
            raise ValueError("连接streamable-http-mcp服务器需要配置url")

        # 2.预检：快速检查服务器是否网络可达，避免不可达时anyio任务组抛出CancelledError
        if not await self._check_server_reachable(url):
            raise ConnectionError(f"streamable-http-mcp服务器[{server_name}]不可达: {url}")

        try:
            # 3.按鉴权策略构建请求头(需鉴权策略注入对应凭证头)
            auth_headers = self._build_auth_headers(server_name, server_config)
            # 4.连接streamable-http服务（设置较短连接超时）
            streamable_http_transport = await self._exit_stack.enter_async_context(
                streamablehttp_client(url=url, headers=auth_headers, timeout=_MCP_CONNECT_TIMEOUT),
            )

            # 4.streamable-http模型需要解包获取输入与输出流
            if len(streamable_http_transport) == 3:
                read_stream, write_stream, _ = streamable_http_transport
            else:
                read_stream, write_stream = streamable_http_transport

            # 5.创建客户端会话(挂载服务端推送通知处理器,供Q4 mcp_event订阅)
            session: ClientSession = await self._exit_stack.enter_async_context(
                ClientSession(
                    read_stream, write_stream,
                    message_handler=self._build_message_handler(server_name),
                ),
            )

            # 6.初始化MCP服务会话（握手超时保护）
            try:
                with anyio.fail_after(_MCP_INIT_TIMEOUT):
                    await session.initialize()
            except TimeoutError:
                raise RuntimeError(f"streamable-http-mcp服务器[{server_name}]握手超时(>{_MCP_INIT_TIMEOUT}s)")

            # 7.缓存对应的mcp连接客户端
            self._clients[server_name] = session

            # 8.缓存对应mcp服务的工具列表
            await self._cache_mcp_server_tools(server_name, session)
            logger.info(f"Connected to streamable-http-mcp server successfully: {server_name}")
        except Exception as e:
            # 9.记录错误日志并直接抛出异常
            logger.error(f"Failed to connect to streamable-http-mcp server: {str(e)}")
            raise

    async def _cache_mcp_server_tools(self, server_name: str, session: ClientSession) -> None:
        """根据传递的服务名字+会话缓存mcp服务工具列表

        超时时不阻断连接，设置空工具列表允许连接成功（后续可重试获取）。
        """
        try:
            with anyio.fail_after(_MCP_LIST_TOOLS_TIMEOUT):
                tools_response = await session.list_tools()
            tools = tools_response.tools if tools_response else []
            self._tools[server_name] = tools
            # 列表成功: 清掉历史失败标记,空列表才是真正的"服务端零注册"
            self._tools_listing_failures.pop(server_name, None)
            logger.info(f"MCP server [{server_name}] provided {len(tools)} tools")
        except TimeoutError:
            # 超时设置空工具列表，允许连接成功（不阻断整个连接流程）
            logger.warning(f"Timed out fetching tool list for MCP server [{server_name}] (>{_MCP_LIST_TOOLS_TIMEOUT}s), set to empty list")
            self._tools[server_name] = []
            self._tools_listing_failures[server_name] = (
                f"工具列表获取超时(>{_MCP_LIST_TOOLS_TIMEOUT}s)"
            )
        except Exception as e:
            # 记录日志并将缓存设置为空
            logger.error(f"Failed to fetch tool list for MCP server [{server_name}]: {str(e)}")
            self._tools[server_name] = []
            self._tools_listing_failures[server_name] = f"工具列表获取异常: {e}"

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

    async def cleanup(self) -> None:
        """当退出MCP服务时，清除对应资源

        该方法是幂等的，多次调用不会产生副作用。
        注意：必须在初始化MCP的同一个asyncio Task中调用此方法，
        否则anyio会因cancel scope上下文不匹配而抛出RuntimeError。
        """
        # 幂等检查：如果未初始化则跳过清理
        if not self._initialized:
            return

        try:
            await self._exit_stack.aclose()
            logger.info("MCP client manager cleaned up successfully")
        except RuntimeError as e:
            # 防御性处理：anyio.create_task_group() 在不同任务中退出的已知问题
            if "Attempted to exit cancel scope in a different task" in str(e):
                logger.warning(f"Task context switch warning while cleaning up MCP client manager (can be ignored): {str(e)}")
            else:
                logger.error(f"Failed to clean up MCP client manager: {str(e)}")
        except asyncio.CancelledError:
            # 清理过程被取消(真停止触发或泄漏重投): finally排干后照常收尾,
            # 停止语义由runner持有(与连接路径的吞掉策略一致)
            logger.warning("Cancelled while cleaning up MCP client manager (drained and continuing cleanup)")
        except BaseExceptionGroup as e:
            # BT: anyio TaskGroup退出抛的组异常含CancelledError子异常时为
            # BaseExceptionGroup(不继承Exception, except Exception接不住;
            # 生产74f39151: "unhandled errors in a TaskGroup"后宿主仍被
            # 再取消击杀); 捕获后由finally排干重投取消, 会话不被清理误杀。
            # KeyboardInterrupt/SystemExit不匹配任何分支, 自然传播不吞掉
            logger.error(f"Failed to clean up MCP client manager: {type(e).__name__}: {str(e)}")
        except Exception as e:
            logger.error(f"Failed to clean up MCP client manager: {str(e)}")
        finally:
            # 排干aclose期间anyio作用域退出向宿主重投的取消: 不排空则残留
            # 取消在宿主(runner)下一checkpoint复现, 好会话被"内部取消泄漏"误杀
            try:
                await self._drain_leaked_cancellations()
            except asyncio.CancelledError:
                pass  # 真取消(用户停止)场景: 状态重置仍需完成, 停止语义由runner持有
            # 无论aclose()是否成功，都必须清除缓存并重置状态
            self._clients.clear()
            self._tools.clear()
            self._initialized = False


# 按需补装(P2启动检查三段式): 首探5s被剔除的慢服务, 在真正需要MCP能力的
# 步骤起点再等一个短窗口; 会话累计等待设上限, 避免每步都为空转建连付等待成本
_PENDING_TOOLS_WAIT_SECONDS = 10.0
_PENDING_TOOLS_WAIT_BUDGET_SECONDS = 15.0


class MCPTool(BaseTool):
    """MCP工具包，包含所有已配置+已启动的MCP工具

    直接加载模式:
        MCP工具在初始化时全量加载,直接作为LLM可用工具暴露。
        配合工具按需装配机制(base.py的_TOOL_KEYWORD_MAP),
        按步骤描述关键词过滤MCP工具,控制单轮token消耗。

    设计权衡(移除懒加载桥接架构):
        原桥接架构每次MCP调用需search→describe→call三步,
        额外LLM轮次token远大于schema节省量(会话7ae8a99f验证)。
        按步骤过滤已能有效控制token,无需桥接工具间接调用。
        直接加载让LLM一眼看到工具schema,减少调用步骤与认知负担。
    """

    name: str = "mcp"

    def __init__(
        self,
        sandbox=None,
        callback_manager: Optional[TaskCallbackManager] = None,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        user_api_key_provider: Optional[Callable] = None,
        service_token_provider: Optional[Callable] = None,
        async_handle_registry: Optional["IAsyncHandleRegistry"] = None,
        async_completion_notifier: Optional[Callable[[str, dict], Awaitable[None]]] = None,
    ) -> None:
        """构造函数,完成MCP工具包初始化

        Args:
            sandbox: 沙箱实例(用于沙箱路径自动上传)
            callback_manager: 异步任务回调管理器(可选)
                - 已注入: 同步超时自动转异步,后台轮询完成时通知 task_wait
                - None: 同步超时降级为超时引导文本(向后兼容)
            session_id: 会话 ID(批次 26,用于 PollStatsCollector 会话级统计)
                - 已注入: 启用 MCP_POLL_STATS 结构化日志与统计收集
                - None: 不收集统计(向后兼容,不影响核心功能)
            user_id: 用户ID(B模式: 按(用户,服务)注入其个人MCP API Key)
            user_api_key_provider: 用户个人API Key获取函数(异步,接收
                user_id与server_name返回key字符串),由上层注入避免domain层
                直接依赖application层;凭证来源为管理员分配MCP时的统一配置
            service_token_provider: 服务级令牌获取函数(异步,接收MCPServerConfig返回
                client_credentials令牌),供service_account策略服务鉴权,同为上层注入
        """
        super().__init__()
        self._initialized: bool = False
        self._tools = []
        self._manager: MCPClientManager = None
        # 连接池模式(P2): 进程级注册表引用+完整工具名→服务名索引;
        # None=任务级管理器模式(默认,mcp_pool_enabled=False)
        self._pool = None
        self._tool_server_index: Dict[str, str] = {}
        self._sandbox = sandbox
        self._mcp_config: Optional[MCPConfig] = None
        # /异步任务回调管理器(用于同步超时自动转异步)
        self._callback_manager = callback_manager
        # E3白名单扩展: 句柄注册表+进程内完成回流通知器(MCP后台轮询为进程内
        # 完成路径,两者同注入才登记绑定,防挂起后无人唤醒)
        self._async_registry = async_handle_registry
        self._async_completion_notifier = async_completion_notifier
        # 批次 26: 会话 ID 与统计收集器(用于退避机制覆盖率统计)
        self._session_id = session_id
        self._poll_stats = PollStatsCollector.get_or_create(session_id) if session_id else None
        # B模式集成: 用户ID与个人API Key获取函数(供user_api_key策略MCP服务鉴权)
        self._user_id = user_id
        self._user_api_key_provider = user_api_key_provider
        # 服务级令牌获取函数(供service_account策略MCP服务鉴权)
        self._service_token_provider = service_token_provider
        # 按需补装(P2启动检查): 池模式下留存本轮启用服务,
        # 供步骤执行前对慢服务做一次有界补等并合并新就绪工具
        self._pool_servers: Dict[str, MCPServerConfig] = {}
        self._pending_wait_used: float = 0.0
        # 后台异步任务追踪表: task_id -> asyncio.Task(用于会话停止时取消)
        self._background_tasks: Dict[str, "asyncio.Task"] = {}
        # 重复轮询检测,记录最近一次查询类MCP调用的工具名+参数key
        # 参数级:同一工具+同一参数的连续调用计数(精确相同查询)
        self._last_query_key: Optional[str] = None
        self._query_call_count: int = 0
        # 工具级:同一查询类工具的pending结果累计计数(不论参数)
        # 根因会话d71e315f: LLM交替查询status=0/status=1规避参数级检测
        self._last_poll_tool: Optional[str] = None
        self._tool_pending_count: int = 0
        # 连续非pending结果计数,连续2次非pending才认为任务完成并重置工具级计数
        # 避免单次非pending查询(如查status=1已完成任务)误重置计数器
        self._consecutive_non_pending: int = 0
        # 批次 29 新增: 非查询类工具(导出/生成类)的连续失败重试检测
        # 根因会话0e57b5a4: getWarehousingDetailExport 同步重试 32 次无任何系统提示
        self._last_fail_key: Optional[str] = None
        self._non_query_fail_count: int = 0

    async def initialize(self, mcp_config: Optional[MCPConfig] = None) -> None:
        """连接所有已配置的 MCP 服务并加载工具

        Args:
            mcp_config: MCP 服务配置；None 表示使用当前实例已有配置
        """
        if not self._initialized:
            self._mcp_config = mcp_config
            enabled_servers = {
                name: cfg for name, cfg in mcp_config.mcpServers.items()
                if cfg.enabled
            }
            skipped = set(mcp_config.mcpServers.keys()) - set(enabled_servers.keys())
            if skipped:
                logger.info(f"Skipped disabled MCP services: {skipped}")
            filtered_config = MCPConfig(mcpServers=enabled_servers)

            # 鉴权集成: 传递用户个人密钥/服务级令牌获取闭包(供需鉴权策略的MCP服务)。
            # 闭包在连接建立时实时调用(而非初始化时预取快照);密钥被管理员重置后,
            # 登录失效自愈重连复用同一闭包获取新值
            key_provider: Optional[Callable[[str], Any]] = None
            if self._user_api_key_provider and self._user_id:
                user_id, key_fetcher = self._user_id, self._user_api_key_provider

                async def resolve_user_api_key(server_name: str) -> Optional[str]:
                    """解析指定 MCP 服务的用户个人 API Key

                    Args:
                        server_name: MCP 服务名

                    Returns:
                        str | None: 个人 Key；未配置返回 None
                    """
                    return await key_fetcher(user_id, server_name)

                key_provider = resolve_user_api_key

            # 连接池模式分流(P2灰度): 开关开启且全部启用服务为streamable_http时
            # 经进程级注册表复用连接(心跳/重连/熔断/背压/令牌轮换编排);
            # 否则维持任务级MCPClientManager全量路径(混合模式:SSE/stdio不入池)
            use_pool = (
                get_settings().mcp_pool_enabled
                and enabled_servers
                and all(
                    cfg.transport == MCPTransport.STREAMABLE_HTTP
                    for cfg in enabled_servers.values()
                )
            )
            if use_pool:
                # 局部导入防环(mcp_registry单向依赖本模块)
                from app.domain.agents.tools.mcp_registry import get_mcp_connection_registry

                self._pool = get_mcp_connection_registry()
                self._pool_servers = dict(enabled_servers)
                tools_map = await self._pool.ensure_servers(
                    enabled_servers,
                    user_id=self._user_id,
                    user_key_provider=key_provider,
                    service_token_provider=self._service_token_provider,
                )
                self._tool_server_index = {}
                pool_schemas: List[Dict[str, Any]] = []
                for pool_server_name, pool_tools in tools_map.items():
                    for schema in build_openai_tool_schemas(pool_server_name, pool_tools):
                        pool_schemas.append(schema)
                        self._tool_server_index[schema["function"]["name"]] = pool_server_name
                self._tools = pool_schemas
            else:
                self._manager = MCPClientManager(
                    mcp_config=filtered_config,
                    user_api_key_provider=key_provider,
                    service_token_provider=self._service_token_provider,
                )
                await self._manager.initialize()

                self._tools = await self._manager.get_all_tools()
            self._initialized = True
            logger.info(f"MCP tool direct load complete: {len(self._tools)} tools (pool={use_pool})")

    async def ensure_pending_tools(
        self, wait_seconds: float = _PENDING_TOOLS_WAIT_SECONDS
    ) -> int:
        """按需补装: 对启动检查被剔除的慢服务再等一个窗口并合并新就绪工具

        仅在池模式、且该租户仍有后台启动名单条目时生效; 已就绪连接命中缓存
        零等待, 建连失败的条目立即返回, 真正消耗预算的只有"仍在握手"的服务。
        会话累计等待不超过 _PENDING_TOOLS_WAIT_BUDGET_SECONDS, 防止每步空转。

        Returns:
            本次新增的工具数量(0表示无需补装或仍不可用)
        """
        if not self._initialized or self._pool is None or not self._pool_servers:
            return 0
        if not self._pool.has_background_startup(self._user_id):
            return 0
        # 预算耗尽后仍以0秒调用: 只收割已就绪连接, 不再产生新增等待
        remaining = max(
            0.0, _PENDING_TOOLS_WAIT_BUDGET_SECONDS - self._pending_wait_used
        )

        started = time.monotonic()
        try:
            # 不重传user_key_provider: 避免每步重复预取密钥快照(初始化已注册),
            # 慢服务建连复用已注册的凭证来源
            tools_map = await self._pool.ensure_servers(
                self._pool_servers,
                user_id=self._user_id,
                service_token_provider=self._service_token_provider,
                wait_timeout=min(wait_seconds, remaining),
            )
        finally:
            self._pending_wait_used += time.monotonic() - started

        existing = {schema["function"]["name"] for schema in self._tools}
        added = 0
        for server_name, tools in tools_map.items():
            if not tools:
                continue
            for schema in build_openai_tool_schemas(server_name, tools):
                tool_name = schema["function"]["name"]
                if tool_name in existing:
                    continue
                existing.add(tool_name)
                self._tools.append(schema)
                self._tool_server_index[tool_name] = server_name
                added += 1
        if added:
            logger.info(
                f"MCP on-demand tool loading complete: {added} new tools, "
                f"waited {int((time.monotonic() - started) * 1000)}ms"
            )
        return added

    def get_tools(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取工具包下的所有工具列表(直接加载,返回全部MCP工具schema)

        Args:
            language: 工作语言；MCP 描述由外部服务提供，不参与本地覆盖
        """
        return self._tools

    def get_tools_summary(self) -> str:
        """获取MCP工具摘要文本(用于Planner系统提示,不含完整schema)

        直接加载模式下返回完整工具名+描述摘要,
        ReAct阶段通过按需装配机制加载匹配步骤的工具schema。
        """
        if not self._tools:
            return ""
        lines = []
        for tool_schema in self._tools:
            fn = tool_schema["function"]
            name = fn["name"]
            # 去除[来源: xxx]后缀,摘要更简洁
            desc = (fn["description"] or "").split("[来源:")[0].strip()
            lines.append(f"  - {name}: {desc}")
        return "可用MCP工具:\n" + "\n".join(lines)

    def has_tool(self, tool_name: str) -> bool:
        """判断 MCP 工具是否存在

        Args:
            tool_name: 工具名

        Returns:
            bool: 存在返回 True
        """
        for tool in self._tools:
            if tool["function"]["name"] == tool_name:
                return True
        return False

    async def _invoke_backend(self, tool_name: str, arguments: Dict[str, Any]) -> ToolResult:
        """统一后端调用分发: 连接池模式走注册表(熔断/背压/自愈编排),否则走任务级管理器

        解析失败语义与MCPClientManager.invoke保持一致(含auto-async回退裸工具名
        路径的既有行为),双模式对上层完全透明。
        """
        if getattr(self, "_pool", None) is None:
            return await self._manager.invoke(tool_name, arguments)
        server_name = getattr(self, "_tool_server_index", {}).get(tool_name)
        if not server_name:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"调用MCP工具[{tool_name}]失败: 服务器解析MCP工具不存在: {tool_name}",
                    f"Failed to call MCP tool [{tool_name}]: the server-resolved MCP tool does not exist",
                    active_language(),
                ),
            )
        bare_tool_name = tool_name[len(_server_tool_prefix(server_name)) + 1:]
        return await self._pool.call(
            server_name, bare_tool_name, arguments, user_id=self._user_id
        )

    async def invoke(self, tool_name: str, **kwargs) -> ToolResult:
        """调用 MCP 工具

        Args:
            tool_name: 工具名
            arguments: 工具参数

        Returns:
            ToolResult: 调用结果
        """
        # 自动解析沙箱路径(如参数含/home/ubuntu/xxx路径,自动上传到MCP服务)
        kwargs = await self._resolve_sandbox_paths(tool_name, kwargs)
        # 直接调用MCP工具(经统一后端分发:连接池/任务级管理器)
        result = await self._invoke_backend(tool_name, kwargs)
        # 超时检测: MCPClientManager返回_timeout标记时,尝试自动转异步
        if (
            isinstance(result.data, dict)
            and result.data.get("_timeout") is True
            and _MCP_SYNC_TIMEOUT_AUTO_ASYNC
        ):
            timeout_tool = result.data.get("_tool_name", tool_name)
            timeout_args = result.data.get("_arguments", kwargs)
            async_result = await self._auto_fallback_to_async(timeout_tool, timeout_args)
            if async_result is not None:
                return async_result
            # 自动转异步失败(无callback_manager或异常),降级为原超时引导
        # 重复轮询检测:查询类工具的pending状态连续查询时追加退避提示
        self._detect_and_hint_repeated_query(tool_name, kwargs, result)
        # 记录MCP工具调用统计(批次26)
        self._record_invoke_stats(tool_name, result)
        return result

    def _detect_and_hint_repeated_query(
        self, tool_name: str, args: Dict[str, Any], result: ToolResult
    ) -> None:
        """检测查询类MCP工具的重复轮询,在结果中追加递增退避提示

        四重感知机制(根因会话72d71cc6/5c8d9c88/d71e315f):
        1. 工具类型感知: 仅查询类工具(list/query/status/task等)生效,
           排除导出/创建类工具(含export/create等),避免误判含get前缀的导出类工具
        2. 结果内容感知: 仅当返回结果含"处理中/pending/processing"等未完成状态词时
           才追加退避提示,任务已完成时不追加(避免"狼来了"效应降低提示信任度)
        3. 参数级感知: 工具名+参数序列化作为key,相同key的连续调用计数,
           达3次触发退避提示(精确相同查询的重复检测)
        4. 工具级感知: 同一查询类工具的pending结果累计计数(不论参数),
           达4次触发退避提示(参数切换轮询检测)
           根因会话d71e315f: LLM交替查询status=0/status=1规避参数级检测

        计数器重置策略:
        - 参数级: 不同参数或非pending结果立即重置
        - 工具级: 工具切换时重置;非pending结果时不立即重置,
          需连续2次非pending才认为任务完成并重置(避免查status=1误重置)

        递增退避: 第3次起提示,建议等待时间递增(60s→120s→180s),
        第5次起强制建议停止轮询并基于已有数据推进任务。

        Args:
            tool_name: MCP工具名称
            args: 调用参数(用于参数感知的重复检测)
            result: 工具调用结果(会被原地修改,追加退避提示)
        """
        # 1.工具类型感知: 仅查询类工具的 pending 状态检测生效
        if not _is_query_tool(tool_name):
            # 批次 29 修复: 非查询类工具(导出/生成类)的连续失败也需检测,
            # 避免同步重试陷入循环(会话1 getWarehousingDetailExport 重复调用 32 次无任何提示)。
            # 仅对失败结果计数,成功结果重置计数。
            self._maybe_hint_failed_retry(tool_name, args, result)
            return
        if not result.success or not result.data:
            return

        # 工具切换时重置工具级计数(不同工具的轮询独立计数)
        if tool_name != self._last_poll_tool:
            self._last_poll_tool = tool_name
            self._tool_pending_count = 0
            self._consecutive_non_pending = 0

        # 2.结果内容感知
        result_text = _extract_result_text(result.data)
        is_pending = _contains_pending_state(result_text)

        # 3.参数级key构建
        args_key = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
        query_key = f"{tool_name}:{args_key}"

        if is_pending:
            # pending结果:重置连续非pending计数,累计工具级计数
            self._consecutive_non_pending = 0
            self._tool_pending_count += 1

            # 参数级计数:相同key连续调用才累计
            if query_key == self._last_query_key:
                self._query_call_count += 1
            else:
                self._last_query_key = query_key
                self._query_call_count = 1

            # 4.退避提示触发:参数级3次或工具级4次,取较大值
            if self._query_call_count >= _PARAM_BACKOFF_THRESHOLD:
                hint = _build_backoff_hint(self._query_call_count, tool_name)
                result.data = _append_hint_to_result(result.data, hint)
                # 批次 26: 记录参数级退避触发统计
                if self._poll_stats:
                    self._poll_stats.record_backoff_trigger(tool_name, "param")
                logger.info(
                    f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                    f"level=param call_count={self._query_call_count}"
                )
            elif self._tool_pending_count >= _TOOL_BACKOFF_THRESHOLD:
                hint = _build_backoff_hint(
                    self._tool_pending_count, tool_name, is_tool_level=True
                )
                result.data = _append_hint_to_result(result.data, hint)
                # 批次 26: 记录工具级退避触发统计
                if self._poll_stats:
                    self._poll_stats.record_backoff_trigger(tool_name, "tool")
                logger.info(
                    f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                    f"level=tool call_count={self._tool_pending_count}"
                )
        else:
            # 非pending结果:重置参数级计数
            self._last_query_key = None
            self._query_call_count = 0
            # 工具级计数:连续2次非pending才重置(避免查status=1误重置)
            self._consecutive_non_pending += 1
            if self._consecutive_non_pending >= 2:
                self._tool_pending_count = 0
                self._consecutive_non_pending = 0

    def _maybe_hint_failed_retry(
        self, tool_name: str, args: Dict[str, Any], result: ToolResult
    ) -> None:
        """对非查询类工具(导出/生成类)的连续失败调用注入 task_wait 异步回退引导

        批次 29 新增: 原代码对导出/生成类工具完全跳过退避检测,
        导致 getWarehousingDetailExport 同步重试 32 次无任何系统提示,LLM 陷入循环。

        策略:
        - 成功结果: 重置计数,不提示
        - 失败结果: 累计计数,第3次起注入 task_wait 异步回退引导
        - 参数变化: 重置计数(不同参数是不同业务调用)

        Args:
            tool_name: MCP工具名称
            args: 调用参数(用于参数感知的重复检测)
            result: 工具调用结果(会被原地修改,追加引导提示)
        """
        # 成功结果: 重置计数,不提示
        if result.success:
            self._non_query_fail_count = 0
            self._last_fail_key = None
            return

        # 参数级 key 构建: 相同工具+相同参数才累计(不同参数是不同业务调用)
        args_key = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
        fail_key = f"{tool_name}:{args_key}"

        if fail_key != self._last_fail_key:
            # 参数变化,重置计数
            self._last_fail_key = fail_key
            self._non_query_fail_count = 1
        else:
            self._non_query_fail_count += 1

        # 第3次起注入异步重试引导
        if self._non_query_fail_count >= 3:
            hint = pick_localized(
                f"\n\n[系统提示] 工具[{tool_name}]已连续失败"
                f"{self._non_query_fail_count}次。同步超时后系统会自动转异步并返回task_id,"
                f"请用 task_wait(task_id) 等待完成,避免同步重试循环。",
                f"\n\n[System hint] Tool [{tool_name}] has failed "
                f"{self._non_query_fail_count} consecutive times. After a sync timeout the system "
                f"automatically switches to async and returns a task_id; use task_wait(task_id) to "
                f"wait, avoiding a synchronous retry loop.",
                active_language(),
            )
            result.message = (result.message or "") + hint
            if self._poll_stats:
                self._poll_stats.record_backoff_trigger(tool_name, "non_query_retry")
            logger.info(
                f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                f"level=non_query_retry fail_count={self._non_query_fail_count}"
            )

    def _record_invoke_stats(self, tool_name: str, result: ToolResult) -> None:
        """记录 MCP 工具调用统计(批次 26)

        根据 result.data 内容判断是否为 pending 状态,记录到 PollStatsCollector。
        仅当 session_id 已注入(即 _poll_stats 非 None)时生效。

        Args:
            tool_name: MCP 工具名
            result: 工具调用结果
        """
        if not self._poll_stats:
            return
        result_text = _extract_result_text(result.data)
        is_pending = _contains_pending_state(result_text)
        self._poll_stats.record_invoke(tool_name, is_pending)

    async def _auto_fallback_to_async(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Optional[ToolResult]:
        """同步超时自动转异步(批次45 )

        同步调用超时后,代码层直接启动后台轮询任务,返回 task_id + task_wait 引导,
        不依赖 LLM follow hint 文本(批次44验证 LLM 不主动使用 async_mode)。

        复用 _run_mcp_async_polling 后台轮询逻辑(与同步超时自动转异步路径一致)。

        Args:
            tool_name: MCP工具名(已解析后的 original_tool_name)
            arguments: 工具参数

        Returns:
            含 task_id 的成功 ToolResult; 无 callback_manager 或异常时返回 None,
            调用方降级为原超时引导(向后兼容)
        """
        if not self._callback_manager:
            logger.info(f"Skipped auto async fallback: no callback_manager, tool={tool_name}")
            return None
        try:
            mcp_task_id = f"mcp_{uuid.uuid4().hex[:12]}"
            await self._callback_manager.register(mcp_task_id)
            # E3白名单扩展: 注册表+回流通知器同注入时登记句柄绑定(MCP后台轮询
            # 为进程内完成路径,挂起会话由通知器唤醒;缺失任一不绑定,保持阻塞等待)
            async_registry = getattr(self, "_async_registry", None)
            completion_notifier = getattr(self, "_async_completion_notifier", None)
            if async_registry is not None and completion_notifier is not None and self._session_id:
                from app.core.metrics import observe_async_tool
                if await async_registry.bind(mcp_task_id, self._session_id):
                    observe_async_tool("bound")
            background_task = asyncio.create_task(
                self._run_mcp_async_polling(
                    task_id=mcp_task_id, target_name=tool_name, target_args=arguments,
                ),
                name=f"mcp_async_{mcp_task_id}",
            )
            self._background_tasks[mcp_task_id] = background_task
            if self._poll_stats:
                self._poll_stats.record_async_task(tool_name)
            logger.info(
                f"MCP_POLL_STATS: session={self._session_id} tool={tool_name} "
                f"event=auto_async_fallback task_id={mcp_task_id}"
            )
            return ToolResult(
                success=True,
                message=pick_localized(
                    f"调用MCP工具[{tool_name}]同步超时,已自动转为异步任务(task_id={mcp_task_id})。"
                    f"请调用 task_wait(task_id='{mcp_task_id}') 等待完成并获取结果。",
                    f"MCP tool [{tool_name}] timed out synchronously and was converted to an async "
                    f"task (task_id={mcp_task_id}). Call task_wait(task_id='{mcp_task_id}') to wait "
                    f"for completion and get the result.",
                    active_language(),
                ),
                data={
                    "task_id": mcp_task_id,
                    "status": "running",
                    "tool_name": tool_name,
                    "auto_async": True,
                },
            )
        except Exception as e:
            logger.warning(f"Auto async fallback failed, reverting to original timeout guidance: tool={tool_name}, error={e}")
            return None

    async def _run_mcp_async_polling(
        self,
        task_id: str,
        target_name: str,
        target_args: Dict[str, Any],
    ) -> None:
        """后台轮询 MCP 异步任务,完成时通知 task_wait()

        策略:
        1. 立即调用MCP工具获取初始结果
        2. 若含 pending 状态,按递增退避(60/120/180s)再次调用相同参数查询
        3. 当返回非 pending 状态时,任务完成,notify task_wait
        4. 超过 _MCP_POLL_MAX_ATTEMPTS 次仍 pending,notify 失败状态

        异常隔离: 任何异常都不会抛出,统一转为失败 payload 通知等待方
        """
        payload: Dict[str, Any]
        try:
            attempt = 0
            result = await self._invoke_backend(target_name, target_args)
            result_text = _extract_result_text(result.data)
            is_pending = _contains_pending_state(result_text)

            while is_pending and attempt < _MCP_POLL_MAX_ATTEMPTS:
                wait_seconds = _MCP_POLL_BACKOFF_SECONDS[
                    min(attempt, len(_MCP_POLL_BACKOFF_SECONDS) - 1)
                ]
                logger.info(
                    f"MCP async task polling: task_id={task_id}, "
                    f"attempt={attempt + 1}/{_MCP_POLL_MAX_ATTEMPTS}, "
                    f"wait={wait_seconds}s, tool={target_name}"
                )
                await asyncio.sleep(wait_seconds)
                attempt += 1
                result = await self._invoke_backend(target_name, target_args)
                result_text = _extract_result_text(result.data)
                is_pending = _contains_pending_state(result_text)

            if is_pending:
                logger.warning(
                    f"MCP async task timed out: task_id={task_id}, tool={target_name}, "
                    f"still processing after {_MCP_POLL_MAX_ATTEMPTS} polls"
                )
                payload = {
                    "success": False,
                    "message": (
                        f"MCP 异步任务[{target_name}]已轮询"
                        f"{_MCP_POLL_MAX_ATTEMPTS}次仍处理中,"
                        f"建议向用户报告进度或基于已有数据推进任务。"
                    ),
                    "data": result.data,
                }
            else:
                logger.info(
                    f"MCP async task completed: task_id={task_id}, tool={target_name}"
                )
                payload = {
                    "success": result.success,
                    "message": result.message or "",
                    "data": result.data,
                }
        except asyncio.CancelledError:
            logger.info(f"MCP async task cancelled: task_id={task_id}")
            payload = {"success": False, "message": "任务已取消", "data": None}
            raise
        except Exception as e:
            logger.exception(
                f"MCP async task raised an error: task_id={task_id}, tool={target_name}, error={e}"
            )
            payload = {
                "success": False,
                "message": f"MCP 异步任务异常: {str(e)}",
                "data": None,
            }
        finally:
            try:
                await self._callback_manager.notify(task_id, payload)
            except Exception as notify_err:
                logger.error(
                    f"Failed to notify MCP async task: task_id={task_id}, error={notify_err}"
                )
            # E3白名单扩展: 进程内完成回流(挂起会话由此通知器驱动唤醒,
            # 未注入/异常均不影响notify已完成的事实)
            completion_notifier = getattr(self, "_async_completion_notifier", None)
            if completion_notifier is not None:
                try:
                    await completion_notifier(task_id, payload)
                except Exception as wake_err:
                    logger.warning(
                        f"Failed to schedule MCP async task wake-up: task_id={task_id}, error={wake_err}"
                    )
            self._background_tasks.pop(task_id, None)

    def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用,)

        同步操作,不等待任务完成。已取消的任务会通过 _run_mcp_async_polling
        的 finally 块通知等待方(若存在)。
        """
        if not self._background_tasks:
            return
        for task_id, task in list(self._background_tasks.items()):
            if not task.done():
                task.cancel()
                logger.info(f"Cancelled MCP async task: task_id={task_id}")
        self._background_tasks.clear()

    async def _resolve_sandbox_paths(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """检测并解析参数中的沙箱路径，自动上传文件到MCP服务

        当MCP工具参数包含沙箱路径时，MCP服务无法直接访问。
        此方法自动将沙箱文件上传到对应MCP服务的/upload端点，
        并将参数中的沙箱路径替换为upload://引用，对调用方透明。
        """
        if not self._sandbox or not self._mcp_config:
            return arguments

        resolved = dict(arguments)
        for key, value in resolved.items():
            if not is_sandbox_path(value):
                continue

            upload_url = self._get_upload_url(tool_name)
            if not upload_url:
                logger.warning(f"Cannot determine upload endpoint for MCP tool [{tool_name}], skipping sandbox path resolution")
                continue

            try:
                upload_ref = await self._upload_sandbox_file(value, upload_url)
                if upload_ref:
                    logger.info(f"Sandbox file auto-uploaded: {value} -> {upload_ref}")
                    resolved[key] = upload_ref
            except Exception as e:
                logger.error(f"Sandbox file upload failed [{value}]: {e}")

        return resolved

    def _get_upload_url(self, tool_name: str) -> Optional[str]:
        """根据工具名推导对应MCP服务的上传端点URL"""
        if not self._mcp_config:
            return None

        for server_name, server_config in self._mcp_config.mcpServers.items():
            # 规范化前缀与生成侧一致(中文服务名slug化)
            expected_prefix = _server_tool_prefix(server_name)
            if tool_name.startswith(f"{expected_prefix}_") and server_config.url:
                parsed = urlparse(server_config.url)
                return f"{parsed.scheme}://{parsed.netloc}/upload"

        return None

    async def _upload_sandbox_file(self, sandbox_path: str, upload_url: str) -> Optional[str]:
        """从沙箱下载文件并上传到MCP服务，返回upload://引用"""
        file_data = await self._sandbox.download_file(sandbox_path)
        if not file_data:
            raise RuntimeError(f"沙箱文件下载失败: {sandbox_path}")

        filename = os.path.basename(sandbox_path)
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                upload_url,
                files={"file": (filename, file_data)},
            )
            resp.raise_for_status()
            data = resp.json()

        upload_ref = data.get("upload_ref")
        if not upload_ref:
            raise RuntimeError(f"上传响应缺少upload_ref: {data}")
        return upload_ref

    async def cleanup(self) -> None:
        """清除MCP工具资源"""
        if self._manager:
            await self._manager.cleanup()
