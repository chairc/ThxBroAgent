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

"""工具消息配对修复：保证 tool_calls 与 tool 结果成对。"""
from typing import Any, Dict, List
from app.domain.memory.models.memory.core import (
    logger,
)


class MemorySanitizeMixin:
    """工具消息配对修复：保证 tool_calls 与 tool 结果成对。"""

    @staticmethod
    def _should_preserve_reasoning(message: Dict[str, Any]) -> bool:
        """判断assistant消息的reasoning_content是否需要在压缩时保留

        DeepSeek V4思考模式约束：当assistant消息包含tool_calls时，
        后续API调用必须回传该消息的reasoning_content字段，否则返回400错误。
        因此压缩时仅删除不含tool_calls的assistant消息的reasoning_content。
        """
        return message.get("role") == "assistant" and bool(message.get("tool_calls"))

    def sanitize_tool_message_pairing(self) -> int:
        """修复tool消息与assistant(tool_calls)的配对完整性

        OpenAI API双向约束:
        1. role=tool的消息必须紧跟包含匹配tool_call_id的assistant(tool_calls)消息
           (中间不允许其他角色消息,如system/user)
        2. assistant(tool_calls)消息后续必须有tool消息响应每个tool_call_id

        紧急压缩/roll_back等操作可能破坏配对,本方法作为兜底防线:
        - 删除孤立的tool消息(无配对assistant或被其他角色消息隔开)
        - 补全缺失的tool消息(为未响应的tool_call_id生成错误tool消息,
          保留LLM工具调用意图,LLM可基于错误响应决定重试或切换策略)

        Returns:
            修复的消息条数(删除的孤立tool + 补全的缺失tool)
        """
        if not self.messages:
            return 0

        sanitized: List[Dict[str, Any]] = []
        # 当前待响应的assistant(tool_calls)信息
        pending_ids: set = set()
        pending_assistant_idx: int = -1  # 待响应assistant在sanitized中的索引

        def _fill_missing_tool_messages() -> None:
            """补全未响应的tool_call_id: 生成错误tool消息插入assistant之后

            相比降级(删除tool_calls字段),补全保留了LLM的工具调用意图,
            LLM可看到错误响应并决定重试或切换策略。
            同步清理reasoning_content(DeepSeek V4要求tool_calls场景才传reasoning_content)。
            """
            nonlocal pending_ids, pending_assistant_idx
            if pending_ids and pending_assistant_idx >= 0:
                # 删除reasoning_content避免补全tool消息后仍触发DeepSeek V4 400错误
                assistant = sanitized[pending_assistant_idx]
                assistant.pop("reasoning_content", None)
                for missing_id in sorted(pending_ids):
                    sanitized.append({
                        "role": "tool",
                        "tool_call_id": missing_id,
                        "function_name": "(missing)",
                        "content": "错误: 工具调用结果缺失(可能因记忆压缩丢失),请基于已有信息继续或重试该工具。",
                    })
                logger.warning(
                    f"Backfilled missing tool messages: missing_ids={pending_ids}"
                )
            pending_ids = set()
            pending_assistant_idx = -1

        removed = 0

        for msg in self.messages:
            role = self.get_message_role(msg)
            if role == "assistant" and msg.get("tool_calls"):
                # 新assistant(tool_calls): 先处理上一个未响应的
                if pending_ids:
                    _fill_missing_tool_messages()
                    removed += 1

                pending_ids = {
                    tc.get("id") for tc in msg["tool_calls"] if tc.get("id")
                }
                pending_assistant_idx = len(sanitized)
                sanitized.append(dict(msg))  # 副本便于后续修改
            elif role == "tool":
                tool_call_id = msg.get("tool_call_id")
                if pending_ids and tool_call_id in pending_ids:
                    # 配对成功: 消费该id(同一id不可重复使用)
                    pending_ids.discard(tool_call_id)
                    sanitized.append(msg)
                    if not pending_ids:
                        pending_ids = set()
                        pending_assistant_idx = -1
                else:
                    # 孤立tool消息(无配对assistant或id不匹配): 删除
                    removed += 1
                    logger.warning(
                        f"Cleaned orphan tool messages: tool_call_id={tool_call_id}, "
                        f"function={msg.get('function_name', '?')}"
                    )
            else:
                # 其他角色消息(user/system/assistant无tool_calls):
                # tool消息不能跨其他消息配对,先处理上一个未响应的assistant
                if pending_ids:
                    _fill_missing_tool_messages()
                    removed += 1
                sanitized.append(msg)

        # 循环结束: 处理最后一个未响应的assistant
        if pending_ids:
            _fill_missing_tool_messages()
            removed += 1

        if removed > 0:
            self.messages = sanitized
            self.metrics.message_count = len(self.messages)
            self._dirty = True
            logger.info(f"Message history repaired: fixed {removed} pairing breaks, remaining {len(self.messages)}")
        return removed
