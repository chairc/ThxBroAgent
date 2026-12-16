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

"""
@Time    : 2025/05/11 23:30

@File    : shell.py
"""
import asyncio.subprocess
import time
from typing import Optional, List

from pydantic import BaseModel, Field, ConfigDict


class ConsoleRecord(BaseModel):
    """Shell命令行控制台记录"""
    ps1: str = Field(..., description="ps1")
    command: str = Field(..., description="执行命令")
    output: str = Field(default="", description="输出内容")


class Shell(BaseModel):
    """Shell会话模型"""
    process: asyncio.subprocess.Process = Field(..., description="会话中的子进程")
    exec_dir: str = Field(..., description="会话执行目录")
    output: str = Field(..., description="会话输出")
    console_records: List[ConsoleRecord] = Field(default_factory=list, description="Shell会话中的控制记录列表")
    started_at: float = Field(default_factory=time.time, description="进程启动时间戳")
    timeout: Optional[int] = Field(default=None, description="命令超时时间(秒)，超时后自动终止")
    finished_at: Optional[float] = Field(
        default=None,
        description="进程结束时间戳(用于空闲会话回收计时,新命令时重置)",
    )
    reader_task: Optional[asyncio.Task] = Field(
        default=None,
        description="输出读取器后台任务(fire-and-forget)，会话复用/结束时需取消",
        exclude=True,
    )

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
    )


class ShellWaitResult(BaseModel):
    """会话等待结果模型"""
    returncode: int = Field(..., description="子进程返回代码")


class ShellReadResult(BaseModel):
    """Shell命令结果模型"""
    session_id: str = Field(..., description="Shell会话id")
    output: str = Field(..., description="Shell会话输出内容")
    console_records: List[ConsoleRecord] = Field(default_factory=list, description="控制台记录")
    output_length: int = Field(default=0, description="当前会话输出总字符数(增量游标,作为下次请求的offset)")


class ShellExecuteResult(BaseModel):
    """Shell命令执行结果"""
    session_id: str = Field(..., description="Shell会话id")
    command: str = Field(..., description="执行命令")
    status: str = Field(..., description="命令执行状态")
    returncode: Optional[int] = Field(default=None, description="进程返回代码，只有进程结束时才有值")
    output: Optional[str] = Field(default=None, description="进程执行结果，只有进程结束时才有值")


class ShellWriteResult(BaseModel):
    """Shell命令写入结果模型"""
    status: str = Field(..., description="写入状态")


class ShellKillResult(BaseModel):
    """Shell命令关闭结果"""
    status: str = Field(..., description="进程状态")
    returncode: int = Field(..., description="进程返回状态")
