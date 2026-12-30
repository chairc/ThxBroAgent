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

"""MCP 工具共享常量与纯函数辅助。

包含错误码/登录失效判定、工具名前缀、响应截断、schema 构建与退避提示；
原 mcp 模块继续同名再导出。
"""
import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional

from mcp import Tool

from app.domain.agents.language import active_language, pick_localized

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

