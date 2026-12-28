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

"""Agent 记忆持久化、压缩与消息修复。

覆盖记忆加载、批量刷盘、条件压缩、紧急压缩、reasoning_content 回填与
工具消息配对修复及步骤回滚；全部写操作经 UoW 会话仓储完成。
"""
import logging
from typing import Any, Dict, List

from app.domain.memory.models.memory import (
    CompressionLevel,
    _COMPRESSION_STRATEGY,
)
from app.domain.ports.llm.llm import REASONING_BACKFILL_PLACEHOLDER
from app.domain.sessions.models.message import Message

logger = logging.getLogger(__name__)


class AgentMemoryOpsMixin:
    """Agent 记忆生命周期与消息修复职责"""

    async def _ensure_memory(self) -> None:
        """确保智能体记忆是存在的"""
        if self._memory is None:
            async with self._uow_factory() as uow:
                self._memory = await uow.session.get_memory(self._session_id, self.name)

    async def _add_to_memory(self, messages: List[Dict[str, Any]]) -> None:
        """将对应的信息添加到记忆中"""
        # 1.先检查确保记忆是存在的
        await self._ensure_memory()

        # 2.检查记忆的消息列表是否为空，如果是空则需要添加预设prompt作为初始记忆
        if self._memory.empty:
            self._memory.add_message({
                "role": "system", "content": self._system_prompt,
            })

        # 3.将正常消息添加到记忆中
        self._memory.add_messages(messages)

    async def _flush_memory(self) -> None:
        """Batch 33: 记忆批量化持久化 - 在LLM调用边界统一刷盘

        仅当记忆存在未持久化变更(dirty)时执行save_memory,成功后mark_clean。
        失败仅记录日志不阻断主流程(与compact_memory异常处理语义一致)。
        """
        if not self._memory or not self._memory.dirty:
            return
        try:
            async with self._uow_factory() as uow:
                await uow.session.save_memory(self._session_id, self.name, self._memory)
            self._memory.mark_clean()
        except Exception as e:
            logger.error(f"Agent[{self.name}] batch memory persistence failed: {str(e)}")

    def _should_proactive_compress(self) -> bool:
        """根据压缩策略判断是否执行主动压缩(自适应压缩策略)

        借鉴TRAE Work CN被动压缩理念: 简单场景下被动压缩更省计算。
        compact_memory内部有extract_key_facts等较重操作,简单对话频繁触发浪费资源。

        策略:
        - proactive: 始终主动压缩(当前行为,适用于已知复杂任务)
        - reactive: 始终被动压缩(仅critical触发,适用于已知简单场景)
        - auto(默认): 多步骤任务(_step_description非空)主动压缩,
          简单对话(_step_description为空)被动压缩(省计算)

        Returns:
            True表示执行主动压缩,False表示跳过(等critical阈值触发紧急压缩)
        """
        if _COMPRESSION_STRATEGY == "proactive":
            return True
        if _COMPRESSION_STRATEGY == "reactive":
            return False
        # auto: 多步骤任务主动压缩,简单对话被动压缩
        return bool(getattr(self, "_step_description", ""))

    async def compact_memory(self) -> None:
        """压缩Agent的记忆（使用自动压缩级别），压缩失败不中断流程"""
        await self._ensure_memory()
        try:
            level = self._memory.auto_compact()
            if level != CompressionLevel.NONE:
                logger.info(f"Agent[{self.name}] performing compression: Level {level.name}, message count: {len(self._memory.messages)}")
            else:
                # 优化: 压缩级别为NONE时,记忆内容未实际变更,跳过save_memory数据库写入
                # 原逻辑: 无条件save_memory,每步骤~50-100ms数据库IO浪费
                # 仅当记忆有未持久化修改(_dirty)时才执行save_memory
                if not getattr(self._memory, "_dirty", False):
                    logger.debug(f"Agent[{self.name}] compression level NONE and memory unchanged, skipping persistence")
                    return
        except Exception as e:
            logger.error(f"Agent[{self.name}] memory compression failed: {str(e)}")
            return
        try:
            async with self._uow_factory() as uow:
                await uow.session.save_memory(self._session_id, self.name, self._memory)
            self._memory.mark_clean()
        except Exception as e:
            logger.error(f"Agent[{self.name}] persistence failed after compression: {str(e)}")

    async def compact_memory_if_needed(self) -> bool:
        """条件化压缩 — 基于token压力决定是否执行compact_memory(优化)

        步骤后调用的轻量级压缩入口: 先检查token压力,低压力时跳过压缩和持久化,
        避免每步骤无条件compact_memory的数据库IO开销。

        压缩决策与_invoke_llm中的predict_token_pressure保持一致:
        - critical/high/moderate: 执行压缩(should_proactive_compress=True)
        - safe: 跳过压缩(下一步_invoke_llm会再次检查)

        Returns:
            True表示执行了压缩, False表示跳过
        """
        await self._ensure_memory()
        pressure = self._memory.predict_token_pressure(
            self._token_counter, self._context_window,
        )
        if pressure["should_proactive_compress"]:
            logger.info(
                f"Agent[{self.name}] post-step token pressure {pressure['pressure_level']} "
                f"({pressure['projected_ratio']:.1%}), performing compression"
            )
            await self.compact_memory()
            return True
        logger.debug(
            f"Agent[{self.name}] post-step token pressure {pressure['pressure_level']} "
            f"({pressure['projected_ratio']:.1%}), skipping compression"
        )
        return False

    async def _overflow_recovery(self) -> None:
        """上下文溢出恢复 - 两层渐进式降级压缩

        Phase E简化: 四层→两层。常规压缩无法解决时直接使用紧急压缩。
        """
        await self._ensure_memory()
        recovery_layers = [
            ("normal compression", lambda: self._memory.compact()),
            ("emergency compression", lambda: self._memory.emergency_compact()),
        ]
        for layer_name, compress_fn in recovery_layers:
            try:
                compress_fn()
                logger.info(f"Agent[{self.name}] overflow recovery: {layer_name}, message count: {len(self._memory.messages)}")
                async with self._uow_factory() as uow:
                    await uow.session.save_memory(self._session_id, self.name, self._memory)
                self._memory.mark_clean()
                if not self._memory.is_context_overflow():
                    return
            except Exception as e:
                logger.error(f"Agent[{self.name}] {layer_name} failed: {str(e)}")
                continue

    async def _repair_missing_reasoning(self) -> None:
        """修复因reasoning_content缺失导致的API 400错误

        DeepSeek V4思考模式约束：工具调用场景下assistant消息必须携带非空reasoning_content，
        当记忆压缩误删或强制轮(thinking关闭)产生空串/缺失时，此方法遍历记忆为
        assistant+tool_calls消息补充非空占位reasoning_content，修复后持久化到数据仓库。
        空串同样修复(会话5d1d1967: 网关对空串rc的回放拒绝,仅补""无法自愈)。
        """
        await self._ensure_memory()
        repaired = False
        for msg in self._memory.messages:
            if msg.get("role") == "assistant" and msg.get("tool_calls"):
                reasoning_content = msg.get("reasoning_content")
                if not isinstance(reasoning_content, str) or not reasoning_content:
                    msg["reasoning_content"] = REASONING_BACKFILL_PLACEHOLDER
                    repaired = True
        if repaired:
            logger.info(f"Agent[{self.name}] fixed missing/empty reasoning_content fields")
            try:
                async with self._uow_factory() as uow:
                    await uow.session.save_memory(self._session_id, self.name, self._memory)
                self._memory.mark_clean()
            except Exception as e:
                logger.error(f"Agent[{self.name}] failed to persist after reasoning repair: {str(e)}")

    async def _repair_tool_message_pairing(self) -> None:
        """修复tool消息与assistant(tool_calls)的配对完整性

        OpenAI API约束: role=tool的消息必须紧跟包含匹配tool_call_id的
        assistant(tool_calls)消息。emergency_compact等操作可能破坏配对,
        导致API返回400错误 "Messages with role 'tool' must be a response..."。

        本方法委托Memory.sanitize_tool_message_pairing执行实际修复:
        - 删除孤立的tool消息(无配对assistant或被其他角色消息隔开)
        - 降级未响应的assistant(tool_calls)为纯文本(删除tool_calls字段)
        修复后持久化到数据仓库,作为_invoke_llm重试前的兜底防线。
        """
        await self._ensure_memory()
        removed = self._memory.sanitize_tool_message_pairing()
        if removed > 0:
            logger.info(f"Agent[{self.name}] fixed {removed} broken tool message pairings")
            try:
                async with self._uow_factory() as uow:
                    await uow.session.save_memory(self._session_id, self.name, self._memory)
                self._memory.mark_clean()
            except Exception as e:
                logger.error(f"Agent[{self.name}] failed to persist after tool pairing repair: {str(e)}")

    async def roll_back(self, message: Message) -> None:
        """Agent的状态回滚，该函数用于确保Agent的消息列表状态是正确，用于发送新消息、暂停/停止任务、通知用户

        Args:
            message: 消息内容
        """
        # 1.取出记忆中的最后一条消息，检查是否是工具调用
        await self._ensure_memory()
        last_message = self._memory.get_last_message()
        if (
                not last_message or
                not last_message.get("tool_calls") or
                len(last_message.get("tool_calls")) == 0
        ):
            return

        # 2.取出消息中的工具调用参数
        tool_call = last_message.get("tool_calls")[0]

        # 3.提取工具名字、id
        function_name = tool_call.get("function", {}).get("name")
        tool_call_id = tool_call.get("id")

        # 4.判断下当前的工具是不是通知用户(message_ask_user)
        if function_name == "message_ask_user":
            self._memory.add_message({
                "role": "tool",
                "tool_call_id": tool_call_id,
                "function_name": function_name,
                "content": message.model_dump_json(),
            })
        else:
            # 5.否则直接删除最后一条消息
            self._memory.roll_back()

        # 6.将记忆持久化
        async with self._uow_factory() as uow:
            await uow.session.save_memory(self._session_id, self.name, self._memory)
        self._memory.mark_clean()
