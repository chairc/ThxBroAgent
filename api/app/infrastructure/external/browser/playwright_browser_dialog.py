#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""工业级DOM浏览器实现 - 纯DOM结构驱动、CDP原生连接、SPA适配、上下文压缩、五级容错、并发安全、操作指标"""
import logging
import time
from typing import List


from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)


class PlaywrightBrowserDialogMixin:
    """Playwright 浏览器适配器的dialog职责。"""

    def _get_pending_dialogs(self) -> List[dict]:
        """获取当前待处理对话框列表(supervisor未绑定或无对话框时返回空列表)"""
        if not self._dialog_supervisor:
            return []
        return self._dialog_supervisor.get_pending_dialogs()

    def _get_dialog_history(self) -> List[dict]:
        """获取已处理对话框历史记录(supervisor未绑定时返回空列表)"""
        if not self._dialog_supervisor:
            return []
        return self._dialog_supervisor.get_dialog_history()

    async def respond_dialog(
            self, dialog_id: str, accept: bool, prompt_text: str = "",
    ) -> ToolResult:
        """响应浏览器原生对话框(alert/confirm/prompt)
        must_respond策略下由LLM调用此方法对指定对话框作出接受/取消决策。

        Args:
            dialog_id: 对话框 ID
            accept: 是否接受
            prompt_text: 提示词文本
        auto_dismiss/auto_accept策略下对话框已自动响应,此方法返回提示信息。"""
        start = time.monotonic()
        async with self._operation_lock:
            if not self._dialog_supervisor:
                result = ToolResult(
                    success=False,
                    message="对话框监督器未初始化,无法响应对话框",
                )
            else:
                ok = await self._dialog_supervisor.respond(dialog_id, accept, prompt_text)
                if ok:
                    result = ToolResult(
                        success=True,
                        data={"dialog_id": dialog_id, "accept": accept, "prompt_text": prompt_text},
                    )
                else:
                    result = ToolResult(
                        success=False,
                        message=f"对话框[{dialog_id}]不存在或已被响应",
                    )
        self._log_action(
            "respond_dialog", result.success, time.monotonic() - start,
            dialog_id=dialog_id, accept=accept,
        )
        return result
