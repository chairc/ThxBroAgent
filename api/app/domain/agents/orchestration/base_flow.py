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

"""Flow 基类与状态定义。

定义流程状态机接口与 FlowStatus 枚举，供 PlannerReAct 等具体流程实现。
"""
from abc import ABC, abstractmethod
from enum import Enum
from typing import AsyncGenerator

from app.domain.sessions.models.event import BaseEvent
from app.domain.sessions.models.message import Message


class FlowStatus(str, Enum):
    """流状态类型枚举"""
    IDLE = "idle"  # 空闲中
    PLANNING = "planning"  # 规划中
    EXECUTING = "executing"  # 执行中
    UPDATING = "updating"  # 更新中
    SUMMARIZING = "summarizing"  # 汇总中
    COMPLETED = "completed"  # 已完成


class BaseFlow(ABC):
    """基础流抽象类"""

    @abstractmethod
    async def invoke(self, message: Message) -> AsyncGenerator[BaseEvent, None]:
        """流调用函数，返回可迭代的基础事件

        Args:
            message: 消息内容
        """
        ...

    @property
    @abstractmethod
    def done(self) -> bool:
        """只读属性，用于返回流是否结束"""
        ...