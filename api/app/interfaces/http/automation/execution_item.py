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

"""自动化任务执行记录领域模型到接口 Schema 的统一转换。"""
from typing import Any

from app.core.i18n import localize_message
from app.interfaces.schemas import as_utc
from app.interfaces.schemas.automation.automation import TaskExecutionItem


def to_execution_item(
        execution: Any, locale: str | None = None,
) -> TaskExecutionItem:
    """将执行记录领域模型转换为接口 Schema

    时间字段统一经 as_utc 补 UTC 标识: 模型存 naive UTC 时间, 不补时区直接序列化会被
    前端按浏览器本地时区解析, 导致执行时长恒差 8 小时(详见 as_utc 文档)。

    Args:
        execution: 任务执行记录领域模型
        locale: 请求语言（失败原因按此渲染）

    Returns:
        接口层任务执行项 Schema
    """
    return TaskExecutionItem(
        execution_id=execution.id,
        task_id=execution.task_id,
        task_type=execution.task_type,
        task_name=execution.task_name,
        session_id=execution.session_id,
        trigger_type=execution.trigger_type,
        status=execution.status,
        message_snapshot=execution.message_snapshot,
        attachments_snapshot=execution.attachments_snapshot,
        error=localize_message(execution.error, locale) if execution.error else execution.error,
        started_at=as_utc(execution.started_at),
        finished_at=as_utc(execution.finished_at),
        created_at=as_utc(execution.created_at),
    )
