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

"""网页截图适配：基于 Playwright 的异步网页截图捕获。"""
import logging

from ..config import ScreenshotConfig

logger = logging.getLogger(__name__)


class ScreenshotCapture:
    """Playwright 网页截图捕获器，单例浏览器 + 每请求新建页面。"""

    def __init__(self, config: ScreenshotConfig) -> None:
        self._config = config
        self._playwright = None
        self._browser = None

    async def start(self) -> None:
        if self._browser is not None:
            return
        try:
            from playwright.async_api import async_playwright

            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            logger.info("Playwright Chromium browser started")
        except Exception as e:
            logger.error(f"Failed to start Playwright browser: {e}")
            self._playwright = None
            self._browser = None
            raise

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None
        logger.info("Playwright browser closed")

    @property
    def available(self) -> bool:
        return self._browser is not None

    async def capture(self, url: str) -> bytes:
        """对指定 URL 进行网页截图，返回 PNG 格式的截图字节。

        Args:
            url: 目标网页地址

        Returns:
            PNG 截图字节

        Raises:
            RuntimeError: 截图服务未启动
        """
        if not self._browser:
            raise RuntimeError("ScreenshotCapture未启动或启动失败")

        page = await self._browser.new_page(
            viewport={"width": self._config.width, "height": self._config.height}
        )
        try:
            await page.goto(
                url,
                wait_until="networkidle",
                timeout=self._config.timeout_ms,
            )
            screenshot = await page.screenshot(
                full_page=self._config.full_page,
                type="png",
            )
            logger.info(f"Webpage screenshot completed: {url}, size={len(screenshot)} bytes")
            return screenshot
        except Exception as e:
            logger.error(f"Webpage screenshot failed: url={url}, error={e}")
            raise
        finally:
            await page.close()
