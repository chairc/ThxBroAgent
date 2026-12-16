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
import html
import logging
import time
from typing import Optional, List
from urllib.parse import urlparse

from playwright.async_api import async_playwright

from app.domain.agents.models.tool_result import ToolResult
from .dialog_supervisor import DialogSupervisor, POLICY_AUTO_DISMISS
from .playwright_browser_fun import (
    GET_PAGE_STATE_FUNC,
    WAIT_DOM_STABLE_FUNC,
    DETECT_BLOCKING_ELEMENTS_FUNC,
    DISMISS_BLOCKING_ELEMENT_FUNC,
    CHECK_SPA_CONTENT_READY_FUNC,
)

logger = logging.getLogger(__name__)

from app.infrastructure.external.browser.playwright_browser_support import (
    _BLANK_PAGE_URLS,
    _DOM_STABLE_TIMEOUT,
    _DOWNLOAD_START_MARKER,
    _LOADING_WAIT_TIMEOUT,
    _NAVIGATE_RETRIES,
    _NAVIGATE_TIMEOUT,
    _NEW_TAB_READY_TIMEOUT,
    _SPA_CONTENT_WAIT_TIMEOUT,
    _is_image_direct_url,
)

class PlaywrightBrowserLifecycleMixin:
    """Playwright 浏览器适配器的lifecycle职责。"""

    @staticmethod
    def _validate_url(url: str) -> bool:
        """校验URL格式合法性，必须包含http/https协议前缀"""
        try:
            parsed = urlparse(url)
            return parsed.scheme in ("http", "https") and bool(parsed.netloc)
        except Exception:
            return False

    async def _ensure_browser(self) -> None:
        if not self.browser or not self.page:
            if not await self.initialize():
                raise RuntimeError("初始化Playwright浏览器失败")

    async def _ensure_page(self) -> None:
        await self._ensure_browser()
        if not self.page:
            self.page = await self.browser.new_page()
            return
        contexts = self.browser.contexts
        if contexts:
            pages = contexts[0].pages
            if pages and self.page != pages[-1]:
                self.page = pages[-1]

    async def _wait_dom_stable(self, timeout: int = _DOM_STABLE_TIMEOUT) -> None:
        # JS函数接受timeout参数(ms),用位置参数传递(Playwright evaluate的arg参数)
        try:
            await self.page.evaluate(WAIT_DOM_STABLE_FUNC, timeout * 1000)
        except Exception:
            await asyncio.sleep(1)

    async def _wait_for_loading_disappear(self, timeout: int = _LOADING_WAIT_TIMEOUT) -> None:
        # 加载遮罩选择器:覆盖element-plus/ant全家桶+通用兜底(自研组件库)
        loading_selectors = [
            '[class*="loading-mask"]', '[class*="spinner-overlay"]',
            '.el-loading-mask', '.ant-spin', '[class*="skeleton"]',
            '[class*="loading-container"]', '[class*="page-loading"]',
        ]
        start = asyncio.get_event_loop().time()
        while asyncio.get_event_loop().time() - start < timeout:
            any_loading = False
            for sel in loading_selectors:
                try:
                    el = await self.page.query_selector(sel)
                    if el:
                        visible = await el.evaluate(
                            """(el) => { const s=window.getComputedStyle(el); return s.display!=='none' && s.visibility!=='hidden'; }"""
                        )
                        if visible:
                            any_loading = True
                            break
                except Exception:
                    continue
            if not any_loading:
                return
            await asyncio.sleep(0.3)

    async def _wait_for_content_ready(self, timeout: int = _SPA_CONTENT_WAIT_TIMEOUT) -> None:
        """等待SPA页面内容渲染完成,支持VitePress/Vue/React等框架

        VitePress/React/Vue等SPA框架在domcontentloaded后异步加载JS模块渲染内容,
        _wait_dom_stable可能因DOM短暂稳定(空app div)提前返回,导致内容提取为空。
        此方法轮询SPA框架内容容器,确保渲染完成后再提取,避免LLM误判页面未加载。

        检测策略(按优先级):
        1. VitePress专用: .vp-doc/.VPContent容器文本长度>20
        2. Vue3: [data-v-app]容器文本长度>20
        3. 通用SPA: #app容器文本长度>20
        4. 通用回退: body.innerText长度>50

        关键修复(会话e5cce96a根因):
        - evaluate异常try/except移入循环内部,SPA路由切换中execution context
          可能暂时不可用,旧版except在循环外导致单次异常即退出等待
        - 内容稳定性检查: 连续2次检测到内容才返回,防止路由切换中旧内容
          短暂出现后消失的误判
        - about:blank等无内容页面不会阻塞(超时后静默返回)
        """
        try:
            deadline = asyncio.get_event_loop().time() + timeout
            stable_count = 0  # 连续检测到内容的次数(稳定性检查)
            while asyncio.get_event_loop().time() < deadline:
                try:
                    result = await self.page.evaluate(CHECK_SPA_CONTENT_READY_FUNC)
                    if result and result.get("ready"):
                        stable_count += 1
                        if stable_count >= 2:  # 连续2次确认内容稳定
                            await self._wait_dom_stable(timeout=3)
                            return
                    else:
                        stable_count = 0
                except Exception:
                    # SPA路由切换中execution context可能暂时不可用,继续轮询
                    stable_count = 0
                await asyncio.sleep(0.5)
        except Exception:
            # 轮询失败不阻塞主流程(页面可能是about:blank等无内容页面)
            pass

    async def _auto_dismiss_blocking_elements(self) -> List[str]:
        dismissed = []
        try:
            blocking_list = await self.page.evaluate(DETECT_BLOCKING_ELEMENTS_FUNC)
            for item in blocking_list:
                category = item.get("category", "")
                close_selectors = item.get("closeSelectors", [])
                if category == "loading_overlay":
                    await self._wait_for_loading_disappear()
                    dismissed.append(category)
                    continue
                for close_sel in close_selectors:
                    try:
                        closed = await self.page.evaluate(DISMISS_BLOCKING_ELEMENT_FUNC, close_sel)
                        if closed:
                            await asyncio.sleep(0.5)
                            dismissed.append(category)
                            break
                    except Exception:
                        continue
            if blocking_list and not dismissed:
                try:
                    await self.page.keyboard.press("Escape")
                    await asyncio.sleep(0.5)
                    dismissed.append("escape_key")
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"Blocking element detection failed: {str(e)}")
        return dismissed

    async def _post_action_sync(self) -> None:
        await self._sync_new_tab()
        await self._wait_dom_stable()
        await self._wait_for_loading_disappear()
        # SPA内容渲染等待: click/input等操作可能触发SPA路由切换(VitePress/Vue/React),
        # _wait_dom_stable可能因DOM短暂稳定(空app div)提前返回,补充内容就绪检测
        # 确保SPA已渲染。(会话e5cce96a根因: click导航后console_exec/view返回空,
        # LLM被迫多次探测,增加操作步骤)
        await self._wait_for_content_ready()
        # 操作后立即刷新交互元素缓存，避免下次操作"取不到→刷新重试"的额外往返
        await self._refresh_interactive_cache()

    async def _sync_new_tab(self) -> None:
        """同步新标签页:关闭空白旧标签,self.page跟随最新标签页
        切换前等待新page的readyState达到interactive以上(最多_NEW_TAB_READY_TIMEOUT秒),
        防止智能体点击target=_blank后立即操作白屏失败。"""
        try:
            contexts = self.browser.contexts
            if not contexts:
                return
            pages = contexts[0].pages
            if len(pages) > 1:
                for p in pages[:-1]:
                    if self._is_blank_page_url(p.url):
                        try:
                            await p.close()
                        except Exception:
                            pass
                new_page = pages[-1]
                # 等待新标签页就绪,避免操作白屏
                ready = await self._wait_page_interactive(new_page, _NEW_TAB_READY_TIMEOUT)
                if not ready:
                    logger.warning(f"Timed out waiting for new tab readiness, switching anyway (page may still be loading): {new_page.url}")
                self.page = new_page
        except Exception as e:
            logger.warning(f"Failed to sync new tab: {str(e)}")

    @staticmethod
    def _is_blank_page_url(url: str) -> bool:
        """判断URL是否属于空白/浏览器内置页面,需关闭以避免标签页堆积"""
        if not url:
            return True
        return any(url == prefix or url.startswith(prefix) for prefix in _BLANK_PAGE_URLS)

    async def _wait_page_interactive(self, page, timeout: float = _NEW_TAB_READY_TIMEOUT) -> bool:
        """等待page的readyState达到interactive以上,防止操作白屏
        超时返回False,调用方决定是否仍切换。"""
        try:
            start = asyncio.get_event_loop().time()
            while asyncio.get_event_loop().time() - start < timeout:
                ready = await page.evaluate(
                    "() => document.readyState === 'interactive' || document.readyState === 'complete'"
                )
                if ready:
                    return True
                await asyncio.sleep(0.2)
            return False
        except Exception:
            return False

    async def initialize(self) -> bool:
        """初始化浏览器
        """
        max_retries = 5
        retry_interval = 1
        for attempt in range(max_retries):
            try:
                self.playwright = await async_playwright().start()
                self.browser = await self.playwright.chromium.connect_over_cdp(self.cdp_url)
                contexts = self.browser.contexts
                if contexts and len(contexts[0].pages) == 1:
                    page = contexts[0].pages[0]
                    if page.url in ("about:blank", "chrome://newtab/", "chrome://new-tab-page/", ""):
                        self.page = page
                    else:
                        self.page = await contexts[0].new_page()
                else:
                    context = contexts[0] if contexts else await self.browser.new_context()
                    self.page = await context.new_page()
                self._last_url = ""
                # 创建并绑定对话框监督器(默认auto_dismiss策略,避免页面阻塞)
                self._dialog_supervisor = DialogSupervisor(policy=POLICY_AUTO_DISMISS)
                await self._dialog_supervisor.attach(self.page)
                # 挂载XHR/fetch请求监听,供browser_network_requests工具查询SPA异步通信
                self._attach_network_listeners()
                return True
            except Exception as e:
                await self.cleanup()
                if attempt == max_retries - 1:
                    logger.error(f"Failed to initialize Playwright browser (retried {max_retries} times): {str(e)}")
                    return False
                retry_interval = min(retry_interval * 2, 10)
                logger.warning(f"Failed to initialize Playwright browser, retry {attempt + 1}: {str(e)}")
                await asyncio.sleep(retry_interval)
        return False

    async def cleanup(self) -> None:
        """清理浏览器资源
        """
        try:
            if self.browser:
                for ctx in self.browser.contexts:
                    for p in ctx.pages:
                        if not p.is_closed():
                            await p.close()
            if self.page and not self.page.is_closed():
                await self.page.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
        except Exception as e:
            logger.error(f"Error cleaning up Playwright browser resources: {str(e)}")
        finally:
            self.page = None
            self.browser = None
            self.playwright = None
            # 清空对话框监督器状态,防止跨生命周期残留
            if self._dialog_supervisor:
                self._dialog_supervisor.clear()
                self._dialog_supervisor = None
            # 清空快照差异基准与网络日志,防止跨生命周期残留
            self._prev_ref_map = {}
            self._ref_map = {}
            self._network_log.clear()

    async def wait_for_page_load(self, timeout: int = 15) -> bool:
        """等待页面加载完成

        Args:
            timeout: 超时时间
        """
        await self._ensure_page()
        start = asyncio.get_event_loop().time()
        while asyncio.get_event_loop().time() - start < timeout:
            ready = await self.page.evaluate("() => document.readyState === 'complete'")
            if ready:
                return True
            await asyncio.sleep(0.5)
        return False

    async def _navigate_impl(self, url: str) -> ToolResult:
        """导航实现(无锁)，供navigate和restart复用，避免锁重入死锁
        导航本身带重试(总尝试_NAVIGATE_RETRIES+1次),与initialize重试策略对称,
        应对瞬时网络抖动;重试仅覆盖page.goto,后续DOM稳定等步骤不重试。"""
        await self._ensure_page()
        try:
            self.page.interactive_elements_cache = []
            # 导航前清空 ref_map 与 diff 基准,避免旧页面引用残留导致误操作/误判diff
            self._ref_map = {}
            self._prev_ref_map = {}
            # 导航是全新页面,旧网络日志无意义,清空防残留
            self._network_log.clear()
            # 导航前清空对话框监督器状态,避免旧页面待处理对话框残留
            if self._dialog_supervisor:
                self._dialog_supervisor.clear()
            # 导航重试:仅覆盖page.goto,应对瞬时网络抖动
            last_nav_error: Optional[Exception] = None
            download_blocked = False  # 直链触发下载语义标记(转入包装页兜底)
            for attempt in range(_NAVIGATE_RETRIES + 1):
                try:
                    await self.page.goto(
                        url, wait_until="domcontentloaded", timeout=_NAVIGATE_TIMEOUT * 1000,
                    )
                    last_nav_error = None
                    break
                except Exception as nav_e:
                    # 下载语义直链(如图片URL)重试结果确定,立即转入包装页兜底
                    if _DOWNLOAD_START_MARKER in str(nav_e).lower():
                        download_blocked = True
                        last_nav_error = nav_e
                        break
                    last_nav_error = nav_e
                    if attempt < _NAVIGATE_RETRIES:
                        retry_delay = 2 ** attempt  # 1s, 2s
                        logger.warning(
                            f"Browser navigation to [{url}] failed (attempt {attempt + 1}), "
                            f"retrying in {retry_delay}s: {str(nav_e)}"
                        )
                        await asyncio.sleep(retry_delay)
            if download_blocked and _is_image_direct_url(url):
                return await self._render_image_preview_page(url)
            if last_nav_error is not None:
                if download_blocked:
                    # 非图片类下载直链(如PDF/压缩包): 包装页无意义,明确报错不重试
                    return ToolResult(
                        success=False,
                        message=(
                            f"浏览器导航到[{url}]失败(直链资源触发下载语义,"
                            f"非图片类不支持包装页预览): {str(last_nav_error)}"
                        ),
                    )
                return ToolResult(
                    success=False,
                    message=(
                        f"浏览器导航到[{url}]失败(已重试{_NAVIGATE_RETRIES + 1}次): "
                        f"{str(last_nav_error)}"
                    ),
                )
            await self._wait_dom_stable()
            await self._wait_for_loading_disappear()
            # SPA内容渲染等待: VitePress/React/Vue等框架在domcontentloaded后异步渲染,
            # _wait_dom_stable可能因DOM短暂稳定(空app div)提前返回,导致内容提取为空
            await self._wait_for_content_ready()
            await self._auto_dismiss_blocking_elements()
            elements = await self._extract_interactive_elements()
            state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
            self._last_url = state.get("url", url)
            return ToolResult(success=True, data={
                "url": state.get("url", url),
                "title": state.get("title", ""),
                "interactive_elements": await self._format_elements(elements),
                "ref_map": self._format_ref_map_for_llm(),
                "page_state": state,
                "pending_dialogs": self._get_pending_dialogs(),
                "dialog_history": self._get_dialog_history(),
            })
        except Exception as e:
            return ToolResult(success=False, message=f"浏览器导航到[{url}]失败: {str(e)}")

    async def _render_image_preview_page(self, url: str) -> ToolResult:
        """以HTML包装页渲染直链图片(直链导航触发下载语义时的兜底)

        子资源<img>加载不触发Chromium下载语义,包装页可正常渲染与截图;
        data结构与常规导航对齐,保证后续browser_view/视觉兜底链路可用。
        """
        try:
            wrapper = (
                '<!DOCTYPE html><html><head><meta charset="utf-8">'
                '<title>Image Preview</title></head>'
                '<body style="margin:0;padding:8px;background:#ffffff;'
                'display:flex;justify-content:center">'
                f'<img src="{html.escape(url, quote=True)}" '
                'style="max-width:100%;height:auto" alt="image"></body></html>'
            )
            await self.page.set_content(
                wrapper, wait_until="load", timeout=_NAVIGATE_TIMEOUT * 1000,
            )
            # 等待图片解码完成,避免截图时图片尚未渲染(img.complete/onload兜底)
            await self.page.evaluate(
                "() => { const img = document.querySelector('img');"
                "return img ? (img.complete ? true : new Promise("
                "res => { img.onload = () => res(true); img.onerror = () => res(false); }))"
                " : false; }"
            )
            state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
            self._last_url = url  # 保持_last_url指向真实图片地址(页面URL是about:blank)
            logger.info(f"Direct image URL triggered download semantics, rendered with wrapper page: {url}")
            return ToolResult(success=True, data={
                "url": url,
                "title": state.get("title", ""),
                "image_preview": True,
                "interactive_elements": [],
                "ref_map": {},
                "page_state": state,
                "pending_dialogs": self._get_pending_dialogs(),
                "dialog_history": self._get_dialog_history(),
            })
        except Exception as e:
            logger.warning(f"Failed to render wrapper page for direct image URL [{url}]: {e}")
            return ToolResult(
                success=False,
                message=(
                    f"浏览器导航到[{url}]失败(图片直链触发下载语义,包装页渲染也失败): {str(e)}"
                ),
            )

    async def navigate(self, url: str) -> ToolResult:
        """导航到指定 URL

        Args:
            url: URL 地址
        """
        if not self._validate_url(url):
            return ToolResult(success=False, message=f"URL格式不合法: {url}，必须包含http/https协议前缀")
        start = time.monotonic()
        async with self._operation_lock:
            result = await self._navigate_impl(url)
        self._log_action("navigate", result.success, time.monotonic() - start, url=url)
        return result

    async def restart(self, url: str) -> ToolResult:
        """重启浏览器

        Args:
            url: URL 地址
        """
        if not self._validate_url(url):
            return ToolResult(success=False, message=f"URL格式不合法: {url}，必须包含http/https协议前缀")
        start = time.monotonic()
        async with self._operation_lock:
            await self.cleanup()
            result = await self._navigate_impl(url)
        self._log_action("restart", result.success, time.monotonic() - start, url=url)
        return result

    async def wait(self, seconds: float = 2.0) -> ToolResult:
        """等待指定条件

        Args:
            seconds: 秒数
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                await asyncio.sleep(seconds)
                await self._wait_dom_stable()
                await self._wait_for_loading_disappear()
                # 等待后刷新可交互元素缓存，适配SPA异步渲染产生的新元素
                await self._refresh_interactive_cache()
                state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
                result = ToolResult(success=True, data={"page_state": state})
            except Exception as e:
                result = ToolResult(success=False, message=f"等待操作失败: {str(e)}")
        self._log_action("wait", result.success, time.monotonic() - start, seconds=seconds)
        return result

    async def wait_for(
            self,
            text: Optional[str] = None,
            disappear_text: Optional[str] = None,
            selector: Optional[str] = None,
            timeout: float = 10.0,
    ) -> ToolResult:
        """增量等待: 文本出现/文本消失/选择器可见。SPA异步渲染的精准信号

        任一指定条件满足即返回,优于wait的固定延时;超时返回失败。
        - text: 等待文本出现(get_by_text,可见即返回)
        - disappear_text: 等待文本消失(元素隐藏/移除即返回,不存在视为已消失)
        - selector: 等待CSS选择器元素可见

        Args:
            text: 文本内容
            disappear_text: 消失文本
            selector: 选择器
            timeout: 超时时间
        """
        start = time.monotonic()
        async with self._operation_lock:
            try:
                await self._ensure_page()
                timeout_ms = int(timeout * 1000)
                # 文本出现: get_by_text(exact=False).first.wait_for(state="visible")
                if text:
                    locator = self.page.get_by_text(text, exact=False)
                    await locator.first.wait_for(state="visible", timeout=timeout_ms)
                # 文本消失: 元素不存在/隐藏均视为已消失,异常静默吞掉(已消失)
                if disappear_text:
                    locator = self.page.get_by_text(disappear_text, exact=False)
                    try:
                        await locator.first.wait_for(state="hidden", timeout=timeout_ms)
                    except Exception:
                        pass
                # 选择器可见
                if selector:
                    await self.page.wait_for_selector(selector, state="visible", timeout=timeout_ms)
                # 等待条件满足后刷新交互元素缓存,捕获异步渲染产生的新元素
                await self._refresh_interactive_cache()
                state = await self.page.evaluate(GET_PAGE_STATE_FUNC)
                result = ToolResult(success=True, data={
                    "page_state": state,
                    "waited_for": {
                        "text": text,
                        "disappear_text": disappear_text,
                        "selector": selector,
                    },
                })
            except asyncio.TimeoutError:
                result = ToolResult(
                    success=False,
                    message=(
                        f"等待条件未在{timeout}s内满足(text={text}, "
                        f"disappear_text={disappear_text}, selector={selector})"
                    ),
                )
            except Exception as e:
                result = ToolResult(success=False, message=f"增量等待失败: {str(e)}")
        self._log_action(
            "wait_for", result.success, time.monotonic() - start,
            text=text, disappear_text=disappear_text, selector=selector, timeout=timeout,
        )
        return result

