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

"""计划与步骤模型。

定义执行状态、步骤类型、步骤与计划结构。
"""
import uuid
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class ExecutionStatus(str, Enum):
    """规划/任务执行的状态"""
    PENDING = "pending"  # 空闲or等待中
    RUNNING = "running"  # 执行中
    COMPLETED = "completed"  # 执行完成
    FAILED = "failed"  # 失败


class StepType(str, Enum):
    """步骤类型(由Planner结构化输出,供执行阶段判定是否强制工具调用)

    判定优先级高于文本关键词启发式,根治"名词性动作词"误判
    (如"创建方/报告生成"等被引用的名词触发强制工具导致步骤反复打回重试)。
    非法/缺失时由执行阶段降级回关键词启发式,保证向后兼容。
    """
    ACTION = "action"  # 动作类: 需通过工具调用执行(生成文件/查询/分析/浏览器交互等)
    PRESENTATION = "presentation"  # 呈现类: 仅整理已有数据回复用户,无需工具调用


class Step(BaseModel):
    """计划中的每一个步骤/子任务"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 子任务id
    description: str = ""  # 步骤的描述信息
    # 步骤类型(可选,Planner按提示词输出;宽松str而非枚举校验,
    # 非法值不阻断计划解析,由verifier侧normalize降级启发式)
    step_type: Optional[str] = None
    status: ExecutionStatus = ExecutionStatus.PENDING  # 子任务的执行状态
    result: Optional[str] = None  # 结果
    error: Optional[str] = None  # 错误信息
    success: bool = False  # 是否执行成功
    attachments: List[str] = Field(default_factory=list)  # 附件列表信息
    retry_count: int = 0  # 自动重试次数(上限2次,用于失败恢复策略)
    # Q2交付验证环: 步骤验收判据(Planner结构化输出,DeliverableVerifier在SUMMARIZING前核验)。
    # 约定格式: "文件存在: <相对路径>" / "内容包含: <相对路径> 关键词\"<关键词>\"";
    # 空列表=无判据(旧计划/无文件交付步骤零影响,契约只增不改)
    acceptance_criteria: List[str] = Field(default_factory=list)

    @property
    def done(self) -> bool:
        """只读属性，返回步骤是否结束"""
        return self.status in [ExecutionStatus.COMPLETED, ExecutionStatus.FAILED]


class Plan(BaseModel):
    """规划Domain模型，用于存储用户传递消息拆分出来的子任务/子步骤"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 计划id
    title: str = ""  # 任务标题
    goal: str = ""  # 任务目标
    language: str = ""  # 工作语言
    steps: List[Step] = Field(default_factory=list)  # 步骤列表/子任务列表
    message: str = ""  # AI传递的消息
    status: ExecutionStatus = ExecutionStatus.PENDING  # 规划的状态
    error: Optional[str] = None  # 错误信息

    @property
    def done(self) -> bool:
        """只读属性，用于判断计划是否结束"""
        return self.status in [ExecutionStatus.COMPLETED, ExecutionStatus.FAILED]

    def get_next_step(self) -> Optional[Step]:
        """获取需要执行的下一个步骤"""
        return next((step for step in self.steps if not step.done), None)
