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

"""记忆消息管理：脏标记、增删查、回滚与压缩判据。"""
from typing import Any, Dict, List, Optional
from app.domain.memory.models.memory.core import (
    _MAX_MESSAGES_HARD,
    _MAX_MESSAGES_SOFT,
    _PROTECT_HEAD_COUNT,
    _PROTECT_TAIL_COUNT,
)


class MemoryMessageMixin:
    """记忆消息管理：脏标记、增删查、回滚与压缩判据。"""

    @property
    def dirty(self) -> bool:
        """记忆是否有未持久化的变更"""
        return self._dirty

    def mark_clean(self) -> None:
        """标记记忆已持久化(刷盘成功后调用)"""
        self._dirty = False

    @classmethod
    def get_message_role(cls, message: Dict[str, Any]) -> str:
        """获取消息角色

        Args:
            message: 消息内容
        """
        return message.get("role", "")

    def add_message(self, message: Dict[str, Any]) -> None:
        """添加消息

        Args:
            message: 消息内容
        """
        self.messages.append(message)
        self.metrics.message_count = len(self.messages)
        self._dirty = True

    def add_messages(self, messages: List[Dict[str, Any]]) -> None:
        """添加消息

        Args:
            messages: 消息列表
        """
        self.messages.extend(messages)
        self.metrics.message_count = len(self.messages)
        self._dirty = True

    def get_messages(self) -> List[Dict[str, Any]]:
        """获取消息
        """
        return self.messages

    def get_last_message(self) -> Optional[Dict[str, Any]]:
        """获取最后消息
        """
        return self.messages[-1] if self.messages else None

    def roll_back(self) -> None:
        """回滚到上一状态
        """
        if self.messages:
            self.messages = self.messages[:-1]
            self.metrics.message_count = len(self.messages)
            self._dirty = True

    @property
    def empty(self) -> bool:
        """清空记忆内容
        """
        return len(self.messages) == 0

    def should_compress(self, threshold: float = 0.5) -> bool:
        """判断是否需要压缩（基于消息数量占比）

        Args:
            threshold: 阈值
        """
        if len(self.messages) <= _PROTECT_HEAD_COUNT + _PROTECT_TAIL_COUNT:
            return False
        ratio = len(self.messages) / _MAX_MESSAGES_SOFT
        return ratio >= threshold

    def is_context_overflow(self) -> bool:
        """判断是否上下文溢出"""
        return len(self.messages) >= _MAX_MESSAGES_HARD
