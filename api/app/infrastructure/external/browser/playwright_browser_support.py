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
import logging
import os
import re
from urllib.parse import urlparse



logger = logging.getLogger(__name__)

_MAX_CONTENT_LENGTH = 50000

_DOM_STABLE_TIMEOUT = 10

_LOADING_WAIT_TIMEOUT = 8

_SPA_CONTENT_WAIT_TIMEOUT = 8  # SPA内容渲染等待超时(秒):VitePress/React/Vue等异步渲染兜底

_NAVIGATE_TIMEOUT = 30  # 页面导航超时(秒)

_NAVIGATE_RETRIES = 2  # 页面导航重试次数(总尝试=_NAVIGATE_RETRIES+1),应对瞬时网络抖动

_DOWNLOAD_START_MARKER = "download is starting"

_IMAGE_URL_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")

def _is_image_direct_url(url: str) -> bool:
    """判断URL是否为直链图片(忽略查询串,按路径扩展名判定)"""
    return urlparse(url).path.lower().endswith(_IMAGE_URL_EXTENSIONS)

_SCREENSHOT_RETRIES = 2  # 截图重试次数

_CONSOLE_EXEC_TIMEOUT = 30  # console_exec执行用户JS的超时(秒),防止死循环/巨大计算阻塞浏览器实例

_NEW_TAB_READY_TIMEOUT = 2.0  # 新标签页就绪等待超时(秒),防止操作白屏

_RETURN_SCREENSHOT = os.environ.get("BROWSER_RETURN_SCREENSHOT", "true").lower() == "true"  # view_page是否返回截图(多模态LLM视觉辅助)

_CONTENT_SUMMARY = os.environ.get("BROWSER_CONTENT_SUMMARY", "false").lower() == "true"

_ACCESSIBILITY_MAX_NODES = 200  # accessibility tree最大节点数(防止巨型页面膨胀)

_BLANK_PAGE_URLS = (
    "about:blank", "chrome://newtab/", "chrome://new-tab-page/",
    "chrome-search://", "javascript:", "edge://", "view-source:",
)

_RETURN_STMT_RE = re.compile(r'^return\b')

_STMT_KEYWORD_RE = re.compile(r'^(?:const|let|var)\s+')

_FALLBACK_INTERACTIVE_FUNC = """() => {
    const SELECTOR = 'a,button,input,textarea,select,[role="button"],[role="link"],[role="menuitem"],[role="tab"],[role="option"],[tabindex]:not([tabindex="-1"])';
    const elements = [];
    const found = document.querySelectorAll(SELECTOR);
    let idx = 0;
    for (const el of found) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        const s = window.getComputedStyle(el);
        if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') continue;
        const text = (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim().substring(0, 100);
        elements.push({
            tag: el.tagName.toLowerCase(),
            text: text,
            index: idx++,
            inViewport: r.bottom > 0 && r.top < window.innerHeight,
            inShadowDOM: false,
            inDialog: false,
        });
    }
    return elements;
}"""


__all__ = [name for name in globals() if name.startswith("_")]
