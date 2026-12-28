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

"""Agent 工具调用解析与工具消息组装。

负责将 LLM 返回的 tool_call 解析为内部结构、组装错误/正常工具消息，
并生成工具事件内容（多维文本截断、图片块数量约束）。
"""
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool
from app.domain.files.media.image_types import is_llm_safe_image_mime
from app.domain.memory.models.memory import Memory

logger = logging.getLogger(__name__)


@dataclass
class _ParsedToolCall:
    """单个 tool_call 解析结果(重构提取)

    统一串行/并行路径的解析逻辑输出,调用方据此决定:
    - error_content 非 None: 解析失败(畸形/未知工具),生成错误 tool_message,不产出 CALLING 事件
    - error_content 为 None: 正常路径,产出 CALLING 事件并执行工具
    """
    tool_call_id: str
    tool: Optional[BaseTool]  # None 表示解析失败(畸形/未知工具)
    function_name: str
    function_args: Dict[str, Any] = field(default_factory=dict)
    error_content: Optional[str] = None  # 非 None 表示需要生成错误 tool_message


class AgentToolMessageMixin:
    """Agent 工具调用解析与消息组装职责"""

    @staticmethod
    def _build_tool_message_content(
        result: ToolResult, function_name: str, supports_images: bool = True,
        max_len: Optional[int] = None,
    ) -> Any:
        """组装工具响应内容。结果含图片时构建多模态内容数组，
        图片通过image_url内容块传递给多模态LLM(如GLM-5.2)；其余场景返回截断后的文本。
        图片base64始终从文本部分剔除(替换为标记)，避免上下文膨胀；
        strip_image_data会在压缩阶段清理image_url块。

        supports_images=False时(非多模态LLM如deepseek-v4-flash),跳过image_url块构建,
        仅返回含[screenshot attached]标记的文本,避免API返回400错误
        (会话a34fcdc1根因: deepseek-v4-flash拒绝image_url变体)。

        支持的图片来源(统一按data字段类型判定，与工具名解耦)：
        - 浏览器工具: result.data["screenshot"] (base64 jpeg字符串)
        - MCP工具: result.data["images"] (List[{"data": base64, "mime_type": str}])
        """
        # 提取图片：浏览器截图字段 / MCP图片列表字段
        screenshot_b64: Optional[str] = None
        raw_images: List[Any] = []
        extra_images: List[Dict[str, str]] = []
        if isinstance(result.data, dict):
            shot = result.data.get("screenshot")
            if isinstance(shot, str) and shot:
                screenshot_b64 = shot
            imgs = result.data.get("images")
            if isinstance(imgs, list):
                raw_images = imgs
                # 白名单过滤: MCP返回的MIME不可信,image/svg+xml等矢量/文本类
                # 直发LLM会400中断会话(会话4e380a3a同类根因)
                extra_images = [
                    i for i in imgs
                    if isinstance(i, dict) and isinstance(i.get("data"), str) and i["data"]
                    and is_llm_safe_image_mime(i.get("mime_type") or "image/png")
                ]

        # has_images基于原始图片数: 被过滤图片的base64同样需要从文本清洗
        has_images = bool(screenshot_b64 or raw_images)
        # 构造不含图片base64的副本用于文本序列化，确保上下文不膨胀
        text_result = result
        if has_images and isinstance(result.data, dict):
            data_copy = dict(result.data)
            if screenshot_b64:
                data_copy["screenshot"] = "[attached]"
            if raw_images:
                data_copy["images"] = f"[{len(raw_images)} attached]"
            text_result = ToolResult(success=result.success, message=result.message, data=data_copy)

        # 动态截断: max_len由调用方基于剩余token预算计算(上下文充足时扩展,紧张时缩减)
        # max_len=None时降级为静态固定阈值(向后兼容)
        # supports_images透传给_truncate_content_internal,控制浏览器结果content预算分配
        # (会话437cbc75根因修复: 文本LLM无截图通道,content需更多预算)
        raw_json = text_result.model_dump_json()
        if max_len is not None:
            tool_text = Memory._truncate_content_internal(raw_json, function_name, max_len, supports_images)
        else:
            tool_text = Memory.truncate_tool_result(raw_json, function_name)
        # 无图片 或 LLM不支持图像输入时: 仅返回文本(含[attached]标记让LLM知道截图存在);
        # 过滤后无可渲染图片(如MCP仅返回SVG)同样走纯文本,避免空多模态块
        if not has_images or not supports_images or not (screenshot_b64 or extra_images):
            return tool_text
        content: List[Dict[str, Any]] = [{"type": "text", "text": tool_text}]
        if screenshot_b64:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{screenshot_b64}"},
            })
        for img in extra_images:
            mime = img.get("mime_type") or "image/png"
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{img['data']}"},
            })
        return content

    async def _parse_tool_call(self, tool_call: Dict[str, Any]) -> _ParsedToolCall:
        """解析单个 tool_call,返回解析结果(含错误信息)

        统一串行/并行路径的解析逻辑,包括:
        - 畸形 tool_call 检测(无 function 字段): 生成错误消息,不产出 CALLING 事件
        - 参数 JSON 解析 + 类型修正(list→{"items":list}, 其他→{})
        - 工具查找 + 未知工具错误提示(包含可用工具列表前10个)

        Args:
            tool_call: LLM 返回的单个 tool_call 字典

        Returns:
            _ParsedToolCall: 解析结果,error_content 非 None 表示解析失败
        """
        # 1.畸形 tool_call 检测: 无 function 字段时必须生成错误 tool_message
        #    否则 assistant(tool_calls) 的该 tool_call_id 无对应 tool 消息, 触发 API 400
        if not tool_call.get("function"):
            malformed_id = tool_call.get("id") or str(uuid.uuid4())
            logger.warning(f"LLM returned malformed tool_call (missing function field): id={malformed_id}")
            return _ParsedToolCall(
                tool_call_id=malformed_id,
                tool=None,
                function_name="(malformed)",
                error_content="错误: 工具调用格式异常(缺少function字段),请使用正确的工具调用格式重试。",
            )

        # 2.解析 tool_call_id 与 function_name
        tool_call_id = tool_call.get("id") or str(uuid.uuid4())
        function_name = tool_call["function"]["name"]

        # 3.解析参数 JSON,失败时降级为空字典
        # 流式改造诊断: 记录原始参数字符串,便于定位流式累积导致的空参数问题
        raw_arguments = tool_call["function"].get("arguments") or ""
        try:
            function_args = await self._json_parser.invoke(raw_arguments)
        except Exception as e:
            logger.warning(
                f"Failed to parse arguments for tool [{function_name}], using empty dict: {e} "
                f"(raw arguments length: {len(raw_arguments)}, content: {raw_arguments[:200]})"
            )
            function_args = {}

        # 4.参数类型修正: list → {"items": list}, 其他非 dict → {}
        if isinstance(function_args, list):
            logger.warning(f"Tool [{function_name}] arguments are in list format, auto-converted to dict")
            function_args = {"items": function_args}
        elif not isinstance(function_args, dict):
            logger.warning(f"Tool [{function_name}] argument type is invalid ({type(function_args).__name__}), using empty dict")
            function_args = {}

        # 5.工具查找,未知工具时返回错误消息(含可用工具列表提示)
        try:
            tool = self._get_tool(function_name)
        except ValueError as e:
            logger.warning(f"LLM called unknown tool [{function_name}]: {e}")
            available_names = [t["function"]["name"] for t in self._get_available_tools()]
            hint = pick_localized(
                f"工具[{function_name}]不存在。可用工具列表: {available_names[:10]}"
                f"{'...' if len(available_names) > 10 else ''}",
                f"Tool [{function_name}] does not exist. Available tools: {available_names[:10]}"
                f"{'...' if len(available_names) > 10 else ''}",
                active_language(),
            )
            return _ParsedToolCall(
                tool_call_id=tool_call_id,
                tool=None,
                function_name=function_name,
                function_args=function_args,
                error_content=pick_localized("错误: ", "Error: ", active_language()) + hint,
            )

        # 6.正常解析结果
        return _ParsedToolCall(
            tool_call_id=tool_call_id,
            tool=tool,
            function_name=function_name,
            function_args=function_args,
        )

    @staticmethod
    def _build_error_tool_message(parsed: _ParsedToolCall) -> Dict[str, Any]:
        """根据解析失败结果构建错误 tool_message(重构提取)

        用于畸形 tool_call 和未知工具场景,确保 assistant(tool_calls) 的每个
        tool_call_id 都有对应 tool 消息,避免触发 API 400。

        Args:
            parsed: 解析失败的 _ParsedToolCall(error_content 非 None)

        Returns:
            错误 tool_message 字典
        """
        return {
            "role": "tool",
            "tool_call_id": parsed.tool_call_id,
            "function_name": parsed.function_name,
            "content": parsed.error_content,
        }

    @staticmethod
    def _build_tool_result_message(
        parsed: _ParsedToolCall, result: ToolResult, supports_images: bool = True,
        max_len: Optional[int] = None,
    ) -> Dict[str, Any]:
        """根据执行结果构建正常 tool_message(重构提取)

        supports_images透传给_build_tool_message_content,控制是否构建image_url块。
        max_len透传给_build_tool_message_content,控制动态截断阈值(None=静态降级)。
        """
        return {
            "role": "tool",
            "tool_call_id": parsed.tool_call_id,
            "function_name": parsed.function_name,
            "content": AgentToolMessageMixin._build_tool_message_content(
                result, parsed.function_name, supports_images=supports_images,
                max_len=max_len,
            ),
        }
