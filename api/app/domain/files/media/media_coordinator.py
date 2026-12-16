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

"""7.0巨类拆分(AgentTaskRunner → 协作组件): 媒体协调器。

承接Runner原散落的媒体职责(方法体逐字迁移,行为零变化):
- 浏览器截图分级节流(视觉变化优先 + VNC降级 + 关键操作豁免)
- 截图/图片字节上传对象存储(浏览器截图与MCP多模态图片共用存储通道)
- MCP工具结果图片base64剥离上传(防SSE载荷膨胀)
- 浏览器操作结果摘要(无截图时前端降级展示)

渐进拆分中间态: 节流时间戳等状态经宿主Runner属性(self._r._xxx)——
保持既有测试注入语义(runner._last_browser_screenshot_time=0.0)不变。
"""
import base64
import io
import logging
import time
import uuid
from typing import Any, List, TYPE_CHECKING

from fastapi import UploadFile

from app.domain.sessions.models.event import ToolEvent
from app.domain.files.delivery.delivery_coordinator import get_stream_size
from app.domain.files.services.vnc_tracker import VNCStatusTracker

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)

# 截图策略 — 视觉变化优先: 所有改变页面可见内容的操作必须截图
# 会话be7718f5暴露: scroll_down/scroll_to_top等操作因节流被跳过截图,
# 用户看到"浏览器操作已完成"但无画面,无法确认操作结果。
# 优化方向: 按视觉影响分类,视觉变化操作无条件截图,非视觉操作跳过。
SCREENSHOT_THROTTLE_SECONDS = 1.0  # 未知操作的兜底节流间隔(秒)
# 混合方案: VNC连接时截图降级节流间隔(秒)
# VNC实时画面已覆盖操作过程,截图仅用于历史回放,延长间隔减少OSS上传开销
SCREENSHOT_VNC_THROTTLE_SECONDS = 3.0
# 关键视觉操作: VNC连接时也必须截图(不受节流控制)
# 这些操作的结果对用户理解任务进展至关重要,且调用频率低,不会显著增加OSS开销
# 会话34af4e8d暴露: browser_click 4次调用仅2次截图(50%缺失),VNC节流导致关键操作结果丢失
SCREENSHOT_CRITICAL_OPS = frozenset({
    "browser_navigate", "browser_restart",   # 页面切换(用户需确认导航结果)
    "browser_click", "browser_input",        # 交互操作(用户需确认操作效果)
    "browser_select_option",                 # 下拉选择(用户需确认选中结果)
})
# 视觉变化操作: 必截图(页面可见内容发生改变,用户需确认操作结果)
SCREENSHOT_REQUIRED_OPS = frozenset({
    "browser_navigate", "browser_restart", "browser_view",  # 页面切换/查看
    "browser_click", "browser_input", "browser_press_key",   # 交互操作
    "browser_select_option", "browser_respond_dialog",       # 选择/对话框
    "browser_scroll_down", "browser_scroll_up",              # 滚动(改变视口)
    "browser_scroll_to_top", "browser_scroll_to_text",       # 滚动定位
    "browser_console_exec", "browser_wait_for",              # JS执行/等待元素出现
    "browser_move_mouse",                                    # 鼠标移动(可能触发hover效果)
})
# 非视觉操作: 不截图(纯文本数据,无页面可见内容变化)
SCREENSHOT_SKIP_OPS = frozenset({
    "browser_console_view",      # 控制台文本输出
    "browser_wait",              # 定时等待(无视觉变化)
    "browser_network_requests",  # 网络请求数据(纯文本)
})


def extract_browser_op_summary(event: ToolEvent) -> str:
    """从浏览器工具事件提取操作结果摘要(无截图时供前端展示)

    优先取 function_result.message(操作结果文本),截断防止SSE载荷膨胀;
    无结果时返回按操作类型生成的默认文案,避免前端显示"等待页面截图"。

    Args:
        event: 工具事件(CALLED 状态)

    Returns:
        供前端展示的操作摘要文本
    """
    # 优先取工具结果的消息文本
    result = getattr(event, "function_result", None)
    if result is not None:
        msg = getattr(result, "message", None)
        if isinstance(msg, str) and msg.strip():
            # 截断过长的操作结果,前端预览仅展示摘要
            return msg[:200] + ("..." if len(msg) > 200 else "")
    # 无结果消息时按操作类型生成默认文案
    op_defaults = {
        "browser_console_view": "控制台输出已获取",
        "browser_wait": "等待完成",
        "browser_console_exec": "脚本执行完成",
        "browser_view": "页面状态已获取(截图捕获失败,请通过远程桌面查看)",
        "browser_navigate": "页面导航完成(截图捕获失败,请通过远程桌面查看)",
        "browser_click": "点击操作完成(截图捕获失败,请通过远程桌面查看)",
        "browser_input": "输入操作完成(截图捕获失败,请通过远程桌面查看)",
    }
    return op_defaults.get(event.function_name, "浏览器操作已完成(截图捕获失败,请通过远程桌面查看)")


class MediaCoordinator:
    """媒体协调器(截图节流/图片上传,宿主Runner回指模式,行为与拆分前字节级一致)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    async def get_browser_screenshot(self) -> str:
        """获取浏览器截图并返回截图文件对应的在线URL"""
        # 1.调用浏览器完成截图
        screenshot = await self._r._browser.screenshot()

        # 2.将浏览器截图上传到文件存储中
        file = await self._r._file_storage.upload_file(UploadFile(
            file=io.BytesIO(screenshot),
            # bugfix:添加size尺寸
            size=get_stream_size(io.BytesIO(screenshot)),
        ))

        # 3.生成预签名下载地址(私有桶, 读取时现签)
        return await self._r._file_storage.get_download_url(file.id)

    async def upload_image_bytes_to_storage(self, data: bytes, ext: str = "png") -> str:
        """上传图片字节数据到文件存储,返回在线URL

        供MCP多模态工具结果图片上传复用,与浏览器截图共用同一存储通道。
        单张上传失败时抛出异常,由调用方降级处理(不影响主流程)。

        Args:
            data: 数据
            ext: 扩展名
        """
        file = await self._r._file_storage.upload_file(UploadFile(
            file=io.BytesIO(data),
            filename=f"{str(uuid.uuid4())}.{ext}",
            size=get_stream_size(io.BytesIO(data)),
        ))
        return await self._r._file_storage.get_download_url(file.id)

    async def extract_mcp_images(self, data: Any) -> tuple[Any, List[str]]:
        """从MCP工具结果中剥离图片base64并上传OSS,返回(剥离图片后的结果, 图片URL列表)

        MCP多模态工具返回结构: {"text": "...", "images": [{"data": base64, "mime_type": str}]}
        - 剥离images字段(避免base64膨胀SSE载荷),result仅保留text等文本结构
        - 图片base64解码后上传OSS,返回在线URL列表供前端展示
        - 单张上传失败降级跳过(不影响其他图片与文本结果)

        Args:
            data: MCP工具结果(function_result.data)

        Returns:
            (剥离images后的result_data, 图片URL列表);无图片时返回(原data, [])
        """
        if not isinstance(data, dict) or not isinstance(data.get("images"), list):
            return data, []
        images_raw = data["images"]
        if not images_raw:
            return data, []
        # 剥离images后的result副本(保留text等文本字段)
        result_copy = {k: v for k, v in data.items() if k != "images"}
        image_urls: List[str] = []
        for img in images_raw:
            if not isinstance(img, dict):
                continue
            b64_data = img.get("data")
            if not isinstance(b64_data, str) or not b64_data:
                continue
            mime = img.get("mime_type") or "image/png"
            ext = mime.split("/")[-1].split(";")[0] or "png"
            try:
                img_bytes = base64.b64decode(b64_data)
                url = await self._r._upload_image_bytes_to_storage(img_bytes, ext)
                image_urls.append(url)
            except Exception as e:
                logger.warning(f"MCP image upload to OSS failed, skipping this image: {e}")
        return result_copy, image_urls

    def should_take_screenshot(self, function_name: str) -> bool:
        """判断浏览器工具调用后是否需要截图

        视觉变化优先策略(会话be7718f5优化 + 混合方案VNC降级 + 关键操作豁免):
        1. 关键视觉操作(navigate/click/input/select): VNC连接时也必须截图
           这些操作结果对用户理解任务进展至关重要,且调用频率低,不受节流控制
        2. 视觉变化操作(view/scroll/console_exec等): 必截图,用户需确认操作结果
           - VNC连接时: 降级为节流模式(3秒间隔),实时画面已覆盖,截图仅用于历史回放
        3. 非视觉操作(console_view/wait/network_requests): 不截图,前端展示文本摘要
        4. 未知操作: 兜底节流(1秒间隔),平衡截图覆盖与上传开销
           - VNC连接时: 跳过(实时画面已覆盖,无需额外截图)

        Args:
            function_name: 函数名称
        """
        # 不截图操作: 无视觉变化(无论VNC是否连接)
        if function_name in SCREENSHOT_SKIP_OPS:
            return False

        # 关键视觉操作: VNC连接时也必须截图(不受节流控制)
        # 会话34af4e8d: browser_click 50%截图缺失,关键操作结果丢失影响用户理解
        if function_name in SCREENSHOT_CRITICAL_OPS:
            self._r._last_browser_screenshot_time = time.monotonic()
            return True

        # VNC连接状态检查(混合方案: VNC实时画面已覆盖时降低截图频率)
        vnc_connected = VNCStatusTracker.is_connected(self._r._session_id)

        # 必截图操作: 页面发生重大变化
        if function_name in SCREENSHOT_REQUIRED_OPS:
            if vnc_connected:
                # VNC降级: 节流模式(3秒间隔),截图仅用于历史回放
                now = time.monotonic()
                if now - self._r._last_browser_screenshot_time >= SCREENSHOT_VNC_THROTTLE_SECONDS:
                    self._r._last_browser_screenshot_time = now
                    return True
                return False
            # 完整模式: 无条件截图
            self._r._last_browser_screenshot_time = time.monotonic()
            return True

        # 未知操作: 兜底节流
        if vnc_connected:
            # VNC降级: 跳过未知操作截图(实时画面已覆盖)
            return False

        now = time.monotonic()
        if now - self._r._last_browser_screenshot_time >= SCREENSHOT_THROTTLE_SECONDS:
            self._r._last_browser_screenshot_time = now
            return True

        return False