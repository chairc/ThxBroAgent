#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""E3异步工具事件化: 挂起结果契约与唤醒消息构建(纯函数,无IO)

职责边界:
- ShellTool 发起异步任务时经 RedisAsyncHandleRegistry 绑定 task_id→session_id
- task_wait 对未完成任务返回"挂起标记" ToolResult(本模块构建),
  ReActAgent.execute_step 识别标记后转 ASYNC_WAITING 并结束本轮
- 沙箱回调经 SessionWakeService 唤醒会话,注入本模块构建的唤醒消息续接

设计原则: 领域层只定义数据契约与纯文本构建,Redis 读写全部下沉到
infrastructure(RedisAsyncHandleRegistry),保持分层一致(对齐
idempotent_tool_registry 注入模式)。
"""
from typing import Any, Dict, List

from app.domain.agents.models.tool_result import ToolResult

# ToolResult.data 中标识"会话挂起等待后台任务"的键
ASYNC_SUSPEND_DATA_KEY = "async_suspend"
# 任务完成唤醒消息中单任务输出摘要的截断长度(防止多任务输出膨胀注入消息)
_WAKE_OUTPUT_MAX_CHARS = 1500


def build_suspend_tool_result(task_id: str) -> ToolResult:
    """构建异步挂起标记的工具结果

    Args:
        task_id: 后台任务标识

    Returns:
        ToolResult: 驱动会话转入异步等待的结果
    """
    return ToolResult(
        success=True,
        message=(
            f"后台任务[{task_id}]仍在执行中,会话已挂起等待(ASYNC_WAITING)。"
            f"任务完成后系统将自动唤醒会话并携带结果继续执行后续步骤,"
            f"严禁重新启动相同命令或轮询等待。"
        ),
        data={
            "task_id": task_id,
            "status": "async_waiting",
            ASYNC_SUSPEND_DATA_KEY: True,
        },
    )


def is_async_suspend_result(result: Any) -> bool:
    """判断工具结果是否为异步挂起标记

    Args:
        result: 工具执行结果

    Returns:
        bool: 含挂起标记返回 True
    """
    return (
        isinstance(result, ToolResult)
        and isinstance(result.data, dict)
        and result.data.get(ASYNC_SUSPEND_DATA_KEY) is True
    )


def build_async_wake_message(completed: List[Dict[str, Any]]) -> str:
    """构建后台任务完成唤醒消息(注入会话续接,LLM据此继续推进计划)

    Args:
        completed: 已完成任务载荷列表,每项含 task_id/success/message(可选data)
    """
    lines = [
        "[后台任务完成通知] 以下后台任务已执行完成,请基于结果继续推进当前计划",
        "(严禁重新执行已完成的后台命令,直接进入依赖该结果的后续步骤):",
    ]
    for item in completed:
        task_id = item.get("task_id", "unknown")
        success = item.get("success")
        output = str(item.get("message") or "").strip()
        if len(output) > _WAKE_OUTPUT_MAX_CHARS:
            output = output[:_WAKE_OUTPUT_MAX_CHARS] + "...(已截断)"
        status_text = "成功" if success else "失败"
        lines.append(f"- 任务 {task_id}: {status_text}")
        if output:
            lines.append(f"  输出: {output}")
    return "\n".join(lines)


def build_user_visible_wait_notice(pending_handles: List[Dict[str, str]]) -> str:
    """构建异步挂起时的用户可见提示

    Args:
        pending_handles: 待回收的异步句柄列表

    Returns:
        str: 用户可见的等待提示文案
    """
    ids = "、".join(h.get("task_id", "?") for h in pending_handles) or "后台任务"
    return (
        f"后台任务({ids})执行中,会话已挂起等待。"
        f"任务完成后将自动继续执行,无需回复;若长时间未自动继续,"
        f"可发送任意消息手动恢复。"
    )
