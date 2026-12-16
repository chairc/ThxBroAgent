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
@Time    : 2025/05/11 23:21

@File    : shell.py
"""
from typing import Optional

from pydantic import BaseModel, Field


class ShellExecuteRequest(BaseModel):
    """执行命令请求结构体"""
    session_id: Optional[str] = Field(default=None, description="目标 Shell 会话的唯一标识符")
    exec_dir: Optional[str] = Field(default=None, description="执行命令的工作目录(必须使用绝对路径)")
    command: str = Field(..., description="要执行的 Shell 命令")
    timeout: Optional[int] = Field(default=None, description="命令超时时间(秒)，超时后自动终止进程，默认300秒")


class ShellReadRequest(BaseModel):
    """查看Shell执行内容请求结构体"""
    session_id: str = Field(..., description="目标 Shell 会话的唯一标识符")
    console: Optional[bool] = Field(default=None, description="是否返回控制台记录列表")
    offset: Optional[int] = Field(
        default=None,
        description="增量游标(上次响应的output_length),仅返回该位置之后的新增输出;不传返回全量",
    )


class ShellWaitRequest(BaseModel):
    """等待Shell命令执行请求结构体"""
    session_id: str = Field(..., description="目标 Shell 会话的唯一标识符")
    seconds: Optional[int] = Field(default=None, description="等待时间, 单位为秒")


class ShellWriteRequest(BaseModel):
    """写入数据到子进程请求结构体"""
    session_id: str = Field(..., description="目标 Shell 会话的唯一标识符")
    input_text: str = Field(..., description="需要写入的内容文本")
    press_enter: bool = Field(default=True, description="是否按下回车键")


class ShellKillRequest(BaseModel):
    """关闭进程请求结构体"""
    session_id: str = Field(..., description="目标 Shell 会话的唯一标识符")
