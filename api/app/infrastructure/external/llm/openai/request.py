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

"""基于 OpenAI SDK 的 OpenAI 兼容协议请求构建（DeepSeek/GLM/Qwen/Kimi 等通用）。

按配置注入厂商思考参数（extra_body.thinking / reasoning_effort），处理思考
模式与 tool_choice 的兼容性，并在请求出口完成图片降级、reasoning_content
回填等兜底，避免兼容网关因未知参数或缺失字段返回 400 中断会话。
"""
import logging
from typing import List, Dict, Any, Optional


from app.domain.ports.llm.llm import REASONING_BACKFILL_PLACEHOLDER

logger = logging.getLogger(__name__)

# 可重试的 HTTP 状态码：限流与服务端瞬时错误
from app.infrastructure.external.llm.http_message_codec import (
    classify_image_rejection,
    contains_image_url,
    downscale_image_url_blocks,
    strip_image_url_blocks,
)
from app.infrastructure.external.llm.openai.support import (
    _REASONING_EFFORT_REJECT_MARKERS,
    _TOOL_CHOICE_REJECT_MARKERS,
)


class OpenaiLlmRequestMixin:
    """OpenAI LLM 适配器的request职责。"""

    def _build_extra_body(self) -> Optional[Dict[str, Any]]:
        """构建思考模式 extra_body 参数（DeepSeek/GLM 等）

        thinking_mode=off时返回None(完全不注入),适配拒绝未知body参数的
        第三方/视觉模型网关(qwen-vl-max/gpt-4o等)。

        始终思考模型(GLM-5.3-Flash系)enabled时附clear_thinking=false
        (官方建议,保留思考内容防reasoning_content被服务端清空导致
        思考流式/记忆回放退化);仅该系发送,其他厂商网关收到
        未知参数可能400。
        """
        if not self._send_thinking_param:
            return None
        if not self._thinking_enabled:
            return {"thinking": {"type": "disabled"}}
        if getattr(self, "_thinking_always_on", False):
            return {"thinking": {"type": "enabled", "clear_thinking": False}}
        return {"thinking": {"type": "enabled"}}

    @classmethod
    def _is_reasoning_effort_rejection(cls, error_message: str) -> bool:
        """判断错误消息是否为reasoning_effort取值被网关拒绝(窄特征匹配)"""
        message = (error_message or "").lower()
        return any(marker in message for marker in _REASONING_EFFORT_REJECT_MARKERS)

    @classmethod
    def _is_tool_choice_rejection(cls, error_message: str) -> bool:
        """判断错误消息是否为tool_choice被网关拒绝(窄特征匹配)"""
        message = (error_message or "").lower()
        return any(marker in message for marker in _TOOL_CHOICE_REJECT_MARKERS)

    @classmethod
    def _classify_image_rejection(cls, error_message: str) -> Optional[str]:
        """判定 image_url 被拒的语义档位

        Returns:
            "size" — 体积/解码类（临时）：先降档重压缩重试
            "capability" — 能力类（持久）：模型不吃图片，本会话剥离降级
            None — 非图片侧错误
        """
        return classify_image_rejection(error_message)

    @staticmethod
    def _contains_image_url(messages: List[Dict[str, Any]]) -> bool:
        """请求中是否存在 image_url 块（无图可剥/可缩时不触发自愈）"""
        return contains_image_url(messages)

    @staticmethod
    def _downscale_image_url_blocks(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """请求副本内图片降档重压缩（体积类拒图的中间档，保多模态能力）"""
        return downscale_image_url_blocks(messages)

    @staticmethod
    def _strip_image_url_blocks(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """剥离消息中全部 image_url 块（替换为文本标记），供图片被拒后降级重发"""
        return strip_image_url_blocks(messages)

    @staticmethod
    def _backfill_missing_reasoning(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """请求侧兜底: 为缺失/空串reasoning_content的assistant(tool_calls)消息补非空占位

        背景(会话5d1d1967): 思考类网关(DeepSeek V4等)要求thinking模式下assistant消息回传非空
        reasoning_content,否则400("must be passed back to the API")。强制轮(thinking
        按请求关闭)等场景产生的无rc消息一旦进入记忆,后续思考请求回放即3连败,且
        domain层既有repair仅补缺失不补空串,无法自愈。

        本方法在请求出口统一兜底(覆盖invoke/astream全路径):
        - 仅处理assistant且带tool_calls的消息(纯文本assistant无此网关约束,探针实证)
        - rc缺失或空串时补非空占位,非空rc原样保留
        - 按需浅拷贝: 无需补位时原列表返回(零开销),需补位的消息单独浅拷贝,
          不原地修改入参防止污染记忆本体

        Returns:
            原列表(无需补位)或含补位消息的新列表
        """
        backfilled: Optional[List[Dict[str, Any]]] = None
        for idx, msg in enumerate(messages):
            if msg.get("role") != "assistant" or not msg.get("tool_calls"):
                continue
            rc = msg.get("reasoning_content")
            if isinstance(rc, str) and rc:
                continue
            if backfilled is None:
                backfilled = list(messages)
            patched = dict(msg)
            patched["reasoning_content"] = REASONING_BACKFILL_PLACEHOLDER
            backfilled[idx] = patched
        return backfilled if backfilled is not None else messages

    def _build_create_kwargs(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """构造 chat.completions.create 调用参数

        思考模式与tool_choice兼容性处理(按请求自适应,会话83d9f1c0重构):
        - tool_choice="required"(反幻觉强制重试)是调用方显式契约,优先级高于思考质量:
          该次请求按请求关闭思考(disabled)换取required被网关接受。
          旧版在此静默丢弃tool_choice,强制重试形同虚设,LLM连续两轮输出思考文本
          触发反幻觉门禁,单步空转约80s(83d9f1c0步骤4两轮复现实锤)。
        - tool_choice="auto"等非强制值: 语义等价None,降级丢弃保留思考模式
        - 网关连required都拒绝时(_tool_choice_rejected运行时自愈): 回退丢弃tool_choice
        """
        # 请求消息出口处理(顺序: 图片剥离→图片降档→reasoning补位):
        # - 图片剥离(能力类拒图, 持久): 后续请求不再携带image_url块
        # - 图片降档(体积类拒图, 一次性中间档): 半预算/半宽重压缩保多模态能力
        req_messages = messages
        if getattr(self, "_images_rejected", False):
            req_messages = self._strip_image_url_blocks(messages)
        elif getattr(self, "_image_downscale_done", False):
            req_messages = self._downscale_image_url_blocks(messages)

        create_kwargs: Dict[str, Any] = dict(
            model=self._model_name,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            messages=req_messages,
            timeout=self._timeout,
        )
        # OpenAI SDK 会把显式传入的 None 序列化为 JSON null 下发,
        # 严格网关(MiniMax等)见到 response_format 键即按对象绑定字段,
        # null 触发 400 "expr_path=response_format.type missing required parameter";
        # 故无格式约束时不传该键(与未声明等价),有值才下发
        if response_format:
            create_kwargs["response_format"] = response_format

        # 强制工具调用判定: required + 思考开启 + 网关接受thinking参数 + 未被运行时拒绝
        # 限定tools非空: 无工具时required无意义,保持思考配置(兼容既有调用形态)
        # 注: 自愈标志用getattr防御式访问,兼容测试中__new__绕过__init__的构造方式
        forced_tool_call = bool(
            tools
            and tool_choice == "required"
            and self._thinking_enabled
            and self._send_thinking_param
            and not getattr(self, "_tool_choice_rejected", False)
        )

        # 思考模式请求侧兜底(会话5d1d1967): 回放消息中rc缺失/空串的assistant(tool_calls)
        # 补非空占位,防网关400"reasoning_content must be passed back"。
        # 仅_send_thinking_param生效时处理(thinking_mode=OFF不注入thinking参数,无此约束);
        # 强制轮(disabled)一并兜底,历史脏消息在disabled请求中回放同样安全
        if self._send_thinking_param:
            create_kwargs["messages"] = self._backfill_missing_reasoning(req_messages)

        # 思考模式开启时传递reasoning_effort控制思考深度
        # 运行时自愈: 该参数被网关拒绝后(_reasoning_effort_rejected)不再发送
        # 强制轮次(thinking按请求关闭)不发送,防disabled+effort组合被网关拒绝
        if (self._thinking_enabled and not forced_tool_call
                and not getattr(self, "_reasoning_effort_rejected", False)):
            create_kwargs["reasoning_effort"] = self._reasoning_effort

        if tools:
            if forced_tool_call:
                if getattr(self, "_thinking_always_on", False):
                    logger.info(
                        f"Forced tool call: thinking cannot be disabled for model {self._model_name}, "
                        f"submitting tool_choice='required' with enabled (self-healing fallback if rejected)"
                    )
                else:
                    logger.info(
                        f"Forced tool call: disabling thinking mode for this request to enable tool_choice='required' "
                        f"(model: {self._model_name})"
                    )
            elif self._thinking_enabled and tool_choice is not None:
                # 非强制tool_choice(auto等,语义等价None)降级丢弃,保留思考模式
                logger.warning(
                    f"tool_choice={tool_choice!r} is not supported when thinking mode is enabled, "
                    f"automatically degraded to None to let the LLM decide (model: {self._model_name})"
                )
                tool_choice = None
            logger.info(f"Calling OpenAI client to send LLM request with tool info: {self._model_name}")
            create_kwargs.update(tools=tools, tool_choice=tool_choice, parallel_tool_calls=False)
        else:
            logger.info(f"Calling OpenAI client to send LLM request: {self._model_name}")

        # 强制轮次关闭思考以启用tool_choice='required'(DeepSeek等兼容网关语义);
        # 始终思考模型(GLM-5.3-Flash系)不支持disabled,保持enabled提交required,
        # 网关拒绝required时走既有_tool_choice_rejected自愈降级(丢弃tool_choice保留思考)
        if forced_tool_call and not getattr(self, "_thinking_always_on", False):
            extra_body = {"thinking": {"type": "disabled"}}
        else:
            extra_body = self._build_extra_body()
        # 厂商差异参数放底层,思考模式参数优先覆盖同名键
        extra_body = {**getattr(self, "_extra_body", {}), **(extra_body or {})}
        if extra_body:
            create_kwargs["extra_body"] = extra_body
        return create_kwargs

