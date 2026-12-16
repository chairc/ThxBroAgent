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

"""浏览器自动化端口。

抽象页面打开、快照、点击与截图等浏览器能力。
"""
from typing import Protocol, Optional

from app.domain.agents.models.tool_result import ToolResult


class Browser(Protocol):
    """浏览器服务扩展，涵盖：访问页面、URL跳转、输入、移动鼠标、滚动、截图、执行js代码等"""

    async def view_page(self, include_diff: bool = False) -> ToolResult:
        """浏览获取当前浏览器的页面内容

        Args:
            include_diff: 是否返回与上一次快照的差异(SPA重渲染检测)。操作后重新查看时传true,
                可识别新增/消失/变化的元素;首次查看或导航后无前次快照,返回has_diff=false。
        """
        ...

    async def navigate(self, url: str) -> ToolResult:
        """导航到指定 URL

        Args:
            url: 目标页面 URL

        Returns:
            ToolResult: 导航结果与页面快照
        """
        ...

    async def restart(self, url: str) -> ToolResult:
        """重启浏览器并访问指定 URL

        Args:
            url: 目标页面 URL

        Returns:
            ToolResult: 重启后的页面状态
        """
        ...

    async def click(
            self,
            ref: Optional[str] = None,
            text: Optional[str] = None,
            index: Optional[int] = None,
            coordinate_x: Optional[float] = None,
            coordinate_y: Optional[float] = None,
    ) -> ToolResult:
        """点击页面元素

        Args:
            ref: 可访问性树语义引用，优先级最高
            text: 按可见文本定位，ref 缺失时使用
            index: 按元素索引定位
            coordinate_x: 按坐标点击时的 X 坐标
            coordinate_y: 按坐标点击时的 Y 坐标

        Returns:
            ToolResult: 点击结果与页面状态
        """
        ...

    async def input(
            self,
            text: str,
            press_enter: bool,
            ref: Optional[str] = None,
            text_locator: Optional[str] = None,
            index: Optional[int] = None,
            coordinate_x: Optional[float] = None,
            coordinate_y: Optional[float] = None,
    ) -> ToolResult:
        """向页面输入框写入文本

        Args:
            text: 要输入的文本
            press_enter: 输入后是否按回车
            ref: 语义引用，优先级最高
            text_locator: 按文本定位兜底
            index: 按元素索引定位
            coordinate_x: 按坐标定位时的 X 坐标
            coordinate_y: 按坐标定位时的 Y 坐标

        Returns:
            ToolResult: 输入结果与页面状态
        """
        ...

    async def respond_dialog(
            self, dialog_id: str, accept: bool, prompt_text: str = "",
    ) -> ToolResult:
        """响应浏览器原生对话框

        Args:
            dialog_id: 对话框 ID
            accept: 是否接受（确认/取消）
            prompt_text: prompt 类型对话框的输入文本

        Returns:
            ToolResult: 对话框响应结果
        """
        ...

    async def move_mouse(self, coordinate_x: float, coordinate_y: float) -> ToolResult:
        """移动鼠标到指定坐标

        Args:
            coordinate_x: 目标 X 坐标
            coordinate_y: 目标 Y 坐标

        Returns:
            ToolResult: 操作结果
        """
        ...

    async def press_key(self, key: str) -> ToolResult:
        """模拟按键

        Args:
            key: 按键标识，如 Enter、Escape、Meta+A

        Returns:
            ToolResult: 操作结果
        """
        ...

    async def select_option(
            self, index: int, option: Optional[int] = None, text: Optional[str] = None,
    ) -> ToolResult:
        """在下拉菜单中选择选项

        Args:
            index: 下拉框元素索引
            option: 选项序号
            text: 选项文本

        Returns:
            ToolResult: 选择结果
        """
        ...

    async def scroll_up(self, to_top: Optional[bool] = None) -> ToolResult:
        """向上滚动页面

        Args:
            to_top: True 时滚动到顶部；否则滚动一屏

        Returns:
            ToolResult: 滚动后的页面状态
        """
        ...

    async def scroll_down(self, to_down: Optional[bool] = None) -> ToolResult:
        """向下滚动页面

        Args:
            to_down: True 时滚动到底部；否则滚动一屏

        Returns:
            ToolResult: 滚动后的页面状态
        """
        ...

    async def scroll_to_text(self, text: str) -> ToolResult:
        """滚动到包含指定文本的元素

        Args:
            text: 目标文本

        Returns:
            ToolResult: 滚动结果
        """
        ...

    async def screenshot(self, full_page: Optional[bool] = None) -> bytes:
        """截取当前页面

        Args:
            full_page: True 时截取整页

        Returns:
            bytes: PNG 截图字节
        """
        ...

    async def console_exec(self, javascript: str) -> ToolResult:
        """在浏览器控制台执行 JavaScript

        Args:
            javascript: 要执行的脚本

        Returns:
            ToolResult: 执行结果
        """
        ...

    async def console_view(self, max_lines: Optional[int] = None) -> ToolResult:
        """读取浏览器控制台输出

        Args:
            max_lines: 最大返回行数；None 表示全部

        Returns:
            ToolResult: 控制台输出
        """
        ...

    async def wait(self, seconds: float = 2.0) -> ToolResult:
        """等待指定秒数

        Args:
            seconds: 等待秒数，默认 2.0

        Returns:
            ToolResult: 等待结果
        """
        ...

    async def wait_for(
            self,
            text: Optional[str] = None,
            disappear_text: Optional[str] = None,
            selector: Optional[str] = None,
            timeout: float = 10.0,
    ) -> ToolResult:
        """等待文本出现、文本消失或选择器可见

        Args:
            text: 等待出现的文本
            disappear_text: 等待消失的文本
            selector: 等待可见的 CSS 选择器
            timeout: 超时秒数，默认 10.0

        Returns:
            ToolResult: 条件满足或超时的结果
        """
        ...

    async def network_requests(
            self,
            max_entries: int = 20,
            url_filter: Optional[str] = None,
            clear: bool = False,
    ) -> ToolResult:
        """获取已捕获的 XHR/fetch 请求

        Args:
            max_entries: 最多返回的请求条数
            url_filter: URL 子串过滤
            clear: 获取后是否清空日志

        Returns:
            ToolResult: 请求列表
        """
        ...
