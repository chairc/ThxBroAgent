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

"""Task Registry Redis 化(多Worker共享)
- _task_registry: 进程内注册表(快路径,本进程task实例引用)
- Redis task:status:{id}: 跨进程状态键(running/done),TTL自动过期
- _create_readonly_proxy: 跨Worker恢复输出流的只读代理
"""
import asyncio
import logging
import uuid
from typing import Optional, Dict

from app.domain.ports.task.message_queue import MessageQueue
from app.domain.ports.task.task import Task, TaskRunner
from app.domain.sessions.models.event import ErrorEvent
from app.infrastructure.external.message_queue.redis_stream_message_queue import RedisStreamMessageQueue
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)


class RedisStreamTask(Task):
    """基于Redis流的任务类(多Worker共享版)"""

    # 类级别任务注册表，用于通过task_id查找任务实例(进程内,快路径)
    _task_registry: Dict[str, "RedisStreamTask"] = {}

    # Redis状态管理常量(跨进程共享)
    _TASK_STATUS_KEY_PREFIX = "task:status:"   # 状态键前缀
    _TASK_STATUS_TTL_RUNNING = 7200            # running状态TTL 2小时(超过则认为task已死)
    _TASK_STATUS_TTL_DONE = 300                # done状态保留5分钟供查询
    _TASK_STATUS_RUNNING = "running"
    _TASK_STATUS_DONE = "done"

    # 跨副本取消标记(只读代理cancel时写入,执行副本runner节流检查后自我终止)
    # TTL与session_stop_requested一致(300s): 覆盖任务响应窗口,过期防僵尸标记
    _CANCEL_FLAG_KEY_PREFIX = "task:cancel:"
    _CANCEL_FLAG_TTL = 300

    def __init__(self, task_runner: TaskRunner) -> None:
        """构造函数，传递任务运行器完成Task初始化"""
        self._task_runner = task_runner
        self._id = str(uuid.uuid4())
        self._execution_task: Optional[asyncio.Task] = None
        self._is_readonly: bool = False  # 只读代理标志(跨Worker恢复用)

        input_stream_name = f"task:input:{self._id}"
        output_stream_name = f"task:output:{self._id}"

        self._input_stream = RedisStreamMessageQueue(input_stream_name)
        self._output_stream = RedisStreamMessageQueue(output_stream_name)

        # 将当前实例注册到类级别注册表(只读代理不注册)
        RedisStreamTask._task_registry[self._id] = self

    @classmethod
    def _create_readonly_proxy(cls, task_id: str) -> "RedisStreamTask":
        """创建只读task代理(跨Worker恢复输出流读取)

        场景: task在其他Worker中创建并运行,当前Worker的_task_registry中找不到。
        只读代理连接到同一Redis Stream,可读取输出流事件,但不可invoke/cancel。
        done属性返回False(假设任务还在运行),由DoneEvent或无事件超时判断结束。

        设计要点:
        - 不调用__init__(避免注册到_task_registry)
        - _task_runner=None(invoke时报错)
        - _execution_task=None(done返回False)
        - _is_readonly=True(标记只读,invoke/cancel时拒绝)
        """
        instance = cls.__new__(cls)
        instance._task_runner = None
        instance._id = task_id
        instance._execution_task = None
        instance._is_readonly = True
        instance._input_stream = RedisStreamMessageQueue(f"task:input:{task_id}")
        instance._output_stream = RedisStreamMessageQueue(f"task:output:{task_id}")
        return instance

    def _cleanup_registry(self) -> None:
        """清除类全局变量中当前注册的任务"""
        if self._id in RedisStreamTask._task_registry:
            del RedisStreamTask._task_registry[self._id]
            logger.info(f"Task [{self._id}] removed from registry")

    async def _set_redis_status(self, status: str, ttl: int) -> None:
        """更新Redis中的任务状态(跨Worker可见)

        Args:
            status: running/done
            ttl: 状态键TTL(秒),超过自动过期
        """
        try:
            redis = get_redis()
            await redis.client.set(
                f"{self._TASK_STATUS_KEY_PREFIX}{self._id}",
                status,
                ex=ttl,
            )
        except Exception as e:
            # Redis状态更新失败不阻断主流程(内存注册表仍可用)
            logger.warning(f"Task [{self._id}] failed to update Redis status [{status}]: {e}")

    async def _cleanup_streams(self) -> None:
        """清理任务关联的Redis Stream，防止内存泄漏"""
        for stream in (self._input_stream, self._output_stream):
            try:
                await stream.clear()
            except Exception as e:
                logger.warning(f"Task [{self._id}] failed to clean up Redis Stream: {str(e)}")
        logger.info(f"Redis Stream associated with task [{self._id}] cleaned up")

    async def _cleanup_input_stream(self) -> None:
        """仅清理输入流（任务结束后不再需要输入），保留输出流供chat()读取剩余事件"""
        try:
            await self._input_stream.clear()
        except Exception as e:
            logger.warning(f"Task [{self._id}] failed to clean up input stream: {str(e)}")

    def _on_task_done(self) -> None:
        """任务结束时的回调函数"""
        # 1.检测task_runner是否存在，如果存在则调用task_runner的回调函数
        if self._task_runner:
            try:
                asyncio.create_task(self._task_runner.on_done(self))
            except RuntimeError:
                logger.warning(f"Task [{self._id}] could not create background task to run on_done callback")

        # 2.清除当前任务对应的资源(进程内注册表)
        self._cleanup_registry()

        # 3.异步更新Redis状态为done(跨Worker可见)
        #    done状态TTL=5分钟,足够SSE重连恢复时查询
        try:
            asyncio.create_task(self._set_redis_status(
                self._TASK_STATUS_DONE, self._TASK_STATUS_TTL_DONE
            ))
        except RuntimeError:
            logger.warning(f"Task [{self._id}] could not create background task to update Redis status to done")

    async def _execute_task(self) -> None:
        """使用TaskRunner执行任务

        异常处理: TaskRunner执行失败时(如沙箱supervisor不可达、LLM连续超时等),
        将ErrorEvent写入输出流,确保chat()能读取到错误事件并通知前端,
        避免会话因任务静默失败而卡死在pending/running状态。
        """
        try:
            await self._task_runner.invoke(self)
        except asyncio.CancelledError:
            logger.info(f"Task [{self._id}] execution cancelled")
            raise
        except Exception as e:
            logger.error(f"Task [{self._id}] execution raised an exception: {str(e)}")
            # 将错误事件写入输出流,让chat()能读取并通知前端
            # 必须在_on_task_done()之前写入,确保task.done=True时事件已在流中
            try:
                error_event = ErrorEvent(error=f"任务执行异常: {str(e)}")
                await self._output_stream.put(error_event.model_dump_json())
                logger.info(f"Task [{self._id}] wrote error event to output stream")
            except Exception as put_err:
                logger.error(f"Task [{self._id}] failed to write error event: {put_err}")
        finally:
            self._on_task_done()
            # 仅清理输入流，保留输出流供chat()方法读取剩余事件（如summarize的is_final消息和DoneEvent）
            # 输出流在cancel()或新任务创建时清理，且Redis Stream有maxlen=1000上限防止内存泄漏
            await self._cleanup_input_stream()

    async def invoke(self) -> None:
        """使用提供的task_runner来运行任务"""
        if self._is_readonly:
            raise RuntimeError(f"只读代理[{self._id}]不支持invoke,原任务在其他Worker中运行")
        if self.done:
            self._execution_task = asyncio.create_task(self._execute_task())
            # 写Redis状态为running(跨Worker可见)
            await self._set_redis_status(
                self._TASK_STATUS_RUNNING, self._TASK_STATUS_TTL_RUNNING
            )
            logger.info(f"Task [{self._id}] started execution")

    async def _set_cancel_flag(self) -> None:
        """写入跨副本取消标记(仅只读代理cancel时调用)

        cancel()是同步方法无法直接await,由调用方所在事件循环通过
        asyncio.create_task调度执行(与_cleanup_streams同模式)。
        失败仅记录日志: 执行副本还有session级停止标记(stop_checker)兜底感知。
        """
        try:
            redis = get_redis()
            await redis.client.set(
                f"{self._CANCEL_FLAG_KEY_PREFIX}{self._id}",
                "1",
                ex=self._CANCEL_FLAG_TTL,
            )
        except Exception as e:
            logger.warning(f"Task [{self._id}] failed to write cross-replica cancel flag: {e}")

    async def is_cancel_requested(self) -> bool:
        """检查是否被跨副本请求取消(真身与只读代理通用)

        供执行副本的runner在事件循环中节流检查: 其它副本对只读代理调用
        cancel()时写入标记,本副本真身查此标记感知并主动自我终止。
        容错: Redis异常返回False(未取消),与_stop_requested降级语义一致。
        """
        try:
            redis = get_redis()
            exists = await redis.client.exists(
                f"{self._CANCEL_FLAG_KEY_PREFIX}{self._id}"
            )
            return bool(exists)
        except Exception as e:
            logger.debug(f"Task [{self._id}] failed to query cross-replica cancel flag (treated as not cancelled): {e}")
            return False

    def cancel(self) -> bool:
        """取消当前执行的任务"""
        if self._is_readonly:
            # 跨副本场景: 原任务在其它副本运行,本实例无法直接cancel。
            # 写入Redis取消标记,由执行副本的runner节流检查后自我终止
            # (补齐清理: cancel_background_tasks/cleanup_browser在代理上是空操作,
            #  由执行副本终止路径统一执行)。
            logger.info(f"Read-only proxy [{self._id}] does not support direct cancel, scheduled cross-replica cancel flag")
            try:
                asyncio.create_task(self._set_cancel_flag())
            except RuntimeError:
                logger.warning(f"Task [{self._id}] could not schedule cross-replica cancel flag write")
            return False
        if not self.done:
            # 1.取消任务
            self._execution_task.cancel()
            logger.info(f"Task [{self._id}] cancelled")

        # 2.清除注册的当前任务
        self._cleanup_registry()

        # 3.异步清理Redis Stream（无论任务是否结束，都需清理输入+输出流）
        try:
            asyncio.create_task(self._cleanup_streams())
        except RuntimeError:
            logger.warning(f"Task [{self._id}] could not create background task to clean up Stream")
        return True

    async def cleanup_browser(self) -> None:
        """清理浏览器状态(委托给TaskRunner实现)

        停止会话时调用，防止续接会话时残留上个会话的页面状态。
        无TaskRunner或无浏览器时为空操作，保证向后兼容。
        """
        if not self._task_runner:
            return
        try:
            await self._task_runner.cleanup_browser()
        except Exception as e:
            logger.warning(f"Task [{self._id}] failed to clean up browser state (non-blocking): {e}")

    async def cancel_background_tasks(self) -> None:
        """取消所有后台异步任务(委托给TaskRunner实现)

        停止会话时调用,取消 shell_execute(async_mode=true) 启动的后台命令。
        无TaskRunner时为空操作,保证向后兼容。
        """
        if not self._task_runner:
            return
        try:
            await self._task_runner.cancel_background_tasks()
        except Exception as e:
            logger.warning(f"Task [{self._id}] failed to cancel background async tasks (non-blocking): {e}")

    @property
    def input_stream(self) -> MessageQueue:
        """返回输入流
        """
        return self._input_stream

    @property
    def output_stream(self) -> MessageQueue:
        """返回输出流
        """
        return self._output_stream

    @property
    def id(self) -> str:
        """返回任务 ID
        """
        return self._id

    @property
    def done(self) -> bool:
        """任务是否结束

        只读代理: 返回False(假设任务还在运行),由DoneEvent或无事件超时判断结束。
        普通实例: 基于execution_task的done状态判断。
        """
        if self._is_readonly:
            return False
        if self._execution_task is None:
            return True
        return self._execution_task.done()

    @classmethod
    async def get(cls, task_id: str) -> Optional["Task"]:
        """查询task实例(多Worker共享)

        查询顺序:
        1. 本进程_task_registry(快路径,命中返回活跃实例)
        2. Redis task:status:{id}(慢路径,其他Worker的task)
           - status=running → 返回只读代理(跨Worker恢复输出流读取)
           - status=done或不存在 → 返回None(任务已结束)

        降级策略: Redis查询失败时返回None(触发chat()的task=None兜底逻辑)

        Args:
            task_id: 任务 ID
        """
        # 1.快路径: 本进程注册表
        task = RedisStreamTask._task_registry.get(task_id)
        if task is not None:
            return task

        # 2.慢路径: 查Redis状态(跨Worker共享)
        try:
            redis = get_redis()
            status_key = f"{cls._TASK_STATUS_KEY_PREFIX}{task_id}"
            status = await redis.client.get(status_key)
            if status == cls._TASK_STATUS_RUNNING:
                # task在其他Worker中运行,创建只读代理恢复输出流
                logger.info(f"Task [{task_id}] is running in another Worker, creating read-only proxy to resume output stream")
                return cls._create_readonly_proxy(task_id)
            # status=done或None: 任务已结束,返回None
            return None
        except Exception as e:
            logger.warning(f"Failed to query Redis status for task [{task_id}]: {e}, falling back to None")
            return None

    @classmethod
    def create(cls, task_runner: TaskRunner) -> "Task":
        """创建任务

        Args:
            task_runner: 任务运行器
        """
        return cls(task_runner)

    @classmethod
    async def destroy(cls) -> None:
        """销毁任务
        """
        for task_id in list(RedisStreamTask._task_registry.keys()):
            # 1.获取对应的任务
            task = RedisStreamTask._task_registry[task_id]
            task.cancel()

            # 2.检测任务是否有任务运行器
            if task._task_runner:
                await task._task_runner.destroy()

            # 3.清理Redis Stream
            await task._cleanup_streams()

            # 4.清理Redis状态键
            try:
                redis = get_redis()
                await redis.client.delete(f"{cls._TASK_STATUS_KEY_PREFIX}{task_id}")
            except Exception as e:
                logger.warning(f"Failed to clean up Redis status key for task [{task_id}]: {e}")

        # 5.清除全局变量
        cls._task_registry.clear()