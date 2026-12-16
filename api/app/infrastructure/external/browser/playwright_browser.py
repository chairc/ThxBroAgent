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

"""工业级DOM浏览器实现 - 纯DOM结构驱动、CDP原生连接、SPA适配、上下文压缩、五级容错、并发安全、操作指标"""
import asyncio
import logging
import time
from collections import deque
from typing import Optional, Dict

from playwright.async_api import Playwright, Browser, Page

from app.domain.ports.integration.browser import Browser as BrowserProtocol
from app.domain.ports.llm.llm import LLM
from app.domain.agents.models.tool_result import ToolResult
from .dialog_supervisor import DialogSupervisor

from app.infrastructure.external.browser.playwright_browser_lifecycle import PlaywrightBrowserLifecycleMixin
from app.infrastructure.external.browser.playwright_browser_snapshot import PlaywrightBrowserSnapshotMixin
from app.infrastructure.external.browser.playwright_browser_interaction import PlaywrightBrowserInteractionMixin
from app.infrastructure.external.browser.playwright_browser_network import PlaywrightBrowserNetworkMixin
from app.infrastructure.external.browser.playwright_browser_dialog import PlaywrightBrowserDialogMixin

logger = logging.getLogger(__name__)

# 直链资源导航兜底(会话d7316424): 部分OSS对图片类URL响应下载语义(Content-Disposition或
# Chromium下载嗅探),page.goto直接抛"Download is starting"且重试无意义。浏览器看图是
# 非多模态LLM视觉兜底与附件识别的合法路径,对图片类直链用HTML包装页承载
# (子资源<img>加载不触发下载语义),保证截图/视觉兜底链路可用



# 长页面(>5000字符)是否调用文本LLM生成摘要。默认关闭:摘要会丢失导航菜单等元素信息,
# 导致LLM找不到目标元素后滥用console_exec(会话c66c5ff2根因);文档模式主张"返回结构而非摘要"。
# 需要降低超长页面上下文占用时可设为true开启。
# 截图压缩策略已收敛至image_compressor.jpeg_bytes_within_budget(cbfaf8d7:
# 512KB字节预算+质量阶梯+宽度折半, 防大请求体被中间设备截断致网关拒图400)
# 空白/浏览器内置页面URL前缀集合,识别需关闭的旧标签页(智能体打开新页面场景)
# 顶层return语句检测正则: 匹配return关键字后跟单词边界(覆盖return空格/return{/return(/return[等所有变体)
# \b确保不匹配returnValue等标识符; 仅匹配语句开头,不解析AST(启发式优先保障可用性)
# 语句声明关键字检测: const/let/var声明是语句而非表达式,Playwright evaluate无法直接执行
# 匹配语句开头的声明关键字(后跟空格),用于触发IIFE包装
# 交互元素基础回退查询: 主选择器(GET_INTERACTIVE_ELEMENTS_FUNC)因Shadow DOM/CSP/复杂SPA
# 返回空时使用。仅查询原生交互元素(a/button/input/textarea/select)和ARIA角色,
# 不含UI框架类名(.el-*/.ant-*),确保在极端环境下仍能获取基本交互能力。


class PlaywrightBrowser(
        PlaywrightBrowserLifecycleMixin,
        PlaywrightBrowserSnapshotMixin,
        PlaywrightBrowserInteractionMixin,
        PlaywrightBrowserNetworkMixin,
        PlaywrightBrowserDialogMixin,
        BrowserProtocol,
):
    """工业级Playwright浏览器实现 - 并发安全、操作指标监控、五级点击容错、SPA适配"""

    def __init__(
            self,
            cdp_url: str,
            llm: Optional[LLM] = None,
            multimodal_llm: Optional[LLM] = None,
    ) -> None:
        # 文本LLM: 长页面内容摘要(受_CONTENT_SUMMARY开关控制)
        self.llm: Optional[LLM] = llm
        # 多模态LLM: visual_click视觉兜底(五级DOM策略失败后分析截图定位坐标)。
        # 必须是支持图像输入的视觉模型,None时visual_click优雅降级返回False,绝不复用纯文本self.llm避免误点。
        self.multimodal_llm: Optional[LLM] = multimodal_llm
        self.cdp_url: str = cdp_url
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self._last_url: str = ""
        self._operation_lock: asyncio.Lock = asyncio.Lock()
        # 可交互元素快照版本号：每次刷新递增，操作结果携带该版本供LLM对齐
        self._snapshot_version: int = 0
        # ref 引用映射表: 基于accessibility tree为可交互元素分配的语义引用(@e1/@e2)
        # 每次刷新交互元素缓存后重建,导航后清空避免引用过期导致误操作
        self._ref_map: Dict[str, dict] = {}
        # 上一次完整快照的ref_map,用于include_diff检测SPA两次快照差异;
        # 导航后清空(新页面无前次可比),_extract_interactive_elements刷新前保存前次
        self._prev_ref_map: Dict[str, dict] = {}
        # JS原生对话框监督器: 拦截alert/confirm/prompt,支持LLM延迟响应(must_respond策略)
        # 默认auto_dismiss策略避免阻塞页面,由view_page/navigate暴露pending_dialogs
        self._dialog_supervisor: Optional[DialogSupervisor] = None
        # XHR/fetch请求日志: page.on监听捕获,供browser_network_requests工具查询SPA异步通信。
        # 仅记xhr/fetch类型(排除图片/脚本),deque上限防膨胀,导航/清理时清空防残留。
        self._network_log: deque = deque(maxlen=100)

    # ==================== 辅助方法 ====================

    def _log_action(self, action: str, success: bool, duration: float, **extra) -> None:
        """结构化记录浏览器操作指标，便于监控与排查"""
        status = "success" if success else "failed"
        extra_str = " ".join(f"{k}={v}" for k, v in extra.items() if v is not None)
        logger.info(f"browser_action|{action}|{status}|{duration:.3f}s|{extra_str}")







    # ==================== 浏览器内部管理 ====================
































    # ==================== 网络请求监听(SPA异步信号) ====================







    # ==================== 浏览器操作实现(无锁内部方法) ====================











    # ==================== Browser协议公共方法(并发安全+操作指标) ====================
















    async def console_view(self, max_lines: Optional[int] = None) -> ToolResult:
        """控制台查看

        Args:
            max_lines: 最大行数
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                logs = await self.page.evaluate("() => window.__consoleLogs || []")
                if max_lines is not None:
                    logs = logs[-max_lines:]
                result = ToolResult(success=True, data={"logs": logs})
            except Exception as e:
                result = ToolResult(success=False, message=f"获取控制台日志失败: {str(e)}")
        self._log_action("console_view", result.success, time.monotonic() - start, max_lines=max_lines)
        return result




    # ==================== JS原生对话框响应 ====================



