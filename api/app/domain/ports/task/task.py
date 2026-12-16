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

"""任务端口。

抽象任务状态、输入输出流与运行器生命周期。
"""
from abc import ABC, abstractmethod
from typing import Protocol, Optional

from app.domain.ports.task.message_queue import MessageQueue


class TaskRunner(ABC):
    """任务运行器，负责任务的执行、关心的是如何执行任务、销毁任务释放资源"""

    @abstractmethod
    async def invoke(self, task: "Task") -> None:
        """执行任务

        Args:
            task: 待执行的任务
        """
        raise NotImplementedError

    @abstractmethod
    async def destroy(self) -> None:
        """销毁任务并释放资源，包括：关闭网络链接、释放内存、清理临时内存、清理后台进程等"""
        raise NotImplementedError

    @abstractmethod
    async def on_done(self, task: "Task") -> None:
        """任务完成回调

        Args:
            task: 已完成的任务
        """
        raise NotImplementedError

    async def cleanup_browser(self) -> None:
        """清理浏览器状态(导航到空白页,释放当前页面资源)

        默认空实现，保证无浏览器的TaskRunner子类向后兼容。
        停止会话时调用，防止续接会话时残留上个会话的页面状态。
        子类按需覆盖该方法以实现具体的浏览器清理逻辑。
        """
        return None

    async def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用)

        默认空实现,保证无后台任务的TaskRunner子类向后兼容。
        停止会话时调用,取消 shell_execute(async_mode=true) 启动的后台命令,
        防止任务运行器实例销毁后仍有孤儿任务在运行。
        子类按需覆盖该方法以实现具体的取消逻辑。
        """
        return None


class Task(Protocol):
    """定义任务相关的操作接口协议"""

    async def invoke(self) -> None:
        """运行当前任务"""
        ...

    def cancel(self) -> bool:
        """取消当前任务

        返回False表示无法直接取消(跨副本只读代理场景),调用方应依赖
        is_cancel_requested标记机制由执行方感知取消请求。
        """
        ...

    async def is_cancel_requested(self) -> bool:
        """检查是否被跨副本请求取消

        跨副本场景下cancel()仅写入取消标记,执行方在事件循环中
        节流检查此标记感知取消请求并主动自我终止。
        """
        ...

    async def cleanup_browser(self) -> None:
        """清理浏览器状态(导航到空白页,释放当前页面资源)

        停止会话时调用，委托给TaskRunner.cleanup_browser()实现。
        无浏览器的任务该方法为空操作，保证向后兼容。
        """
        ...

    async def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(会话停止时调用)

        停止会话时调用,委托给TaskRunner.cancel_background_tasks()实现。
        无后台任务的TaskRunner该方法为空操作,保证向后兼容。
        """
        ...

    @property
    def input_stream(self) -> MessageQueue:
        """只读属性，返回任务的输入流"""
        ...

    @property
    def output_stream(self) -> MessageQueue:
        """只读属性，返回任务的输出流"""
        ...

    @property
    def id(self) -> str:
        """只读属性，返回任务的id"""
        ...

    @property
    def done(self) -> bool:
        """只读属性，返回任务是否结束"""
        ...

    @classmethod
    async def get(cls, task_id: str) -> Optional["Task"]:
        """按任务 ID 获取任务

        Args:
            task_id: 任务 ID

        Returns:
            Task | None: 任务实例；不存在返回 None
        """
        ...

    @classmethod
    def create(cls, task_runner: TaskRunner) -> "Task":
        """基于运行器创建任务

        Args:
            task_runner: 任务运行器

        Returns:
            Task: 新建任务
        """
        ...

    @classmethod
    async def destroy(cls) -> None:
        """销毁所有任务实例"""
        ...
