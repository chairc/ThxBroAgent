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

"""会话来源派生(只读投影, 无迁移)

账本条目要回答"这条线索从哪来": 手动创建 / 子任务 / Bot 委派 / 自动化 / 分叉。
来源全部由既有列推导, 不新增字段、不写库; 无任何来源信息时回落"手动创建"。

优先级: 子任务(parent_session_id) > Bot(bot_id) > 自动化(automation_task_id)
> 分叉(forked_from_session_id) > 手动创建。父级同时成立时取"最近一层来源",
避免把自动化触发的子任务误标成自动化。
"""
from typing import Any, Dict, Mapping, Optional

ORIGIN_MANUAL = "manual"
ORIGIN_WORKER = "worker"
ORIGIN_BOT = "bot"
ORIGIN_AUTOMATION = "automation"
ORIGIN_FORK = "fork"

ORIGIN_LABELS: Dict[str, str] = {
    ORIGIN_MANUAL: "手动创建",
    ORIGIN_WORKER: "子任务",
    ORIGIN_BOT: "Bot 委派",
    ORIGIN_AUTOMATION: "自动化",
    ORIGIN_FORK: "分叉",
}


def _text(row: Mapping[str, Any], key: str) -> str:
    value = row.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else ""


def derive_origin(row: Mapping[str, Any]) -> str:
    """由既有来源列推导来源标识

    Args:
        row: 数据行
    """
    if _text(row, "parent_session_id"):
        return ORIGIN_WORKER
    if _text(row, "bot_id"):
        return ORIGIN_BOT
    if _text(row, "automation_task_id"):
        return ORIGIN_AUTOMATION
    if _text(row, "forked_from_session_id"):
        return ORIGIN_FORK
    return ORIGIN_MANUAL


def derive_origin_from(row: Mapping[str, Any]) -> Optional[str]:
    """可回跳的来源会话id: 子任务→父任务, 分叉→源会话; 其余来源无单一来源会话

    Args:
        row: 数据行
    """
    origin = derive_origin(row)
    if origin == ORIGIN_WORKER:
        return _text(row, "parent_session_id") or None
    if origin == ORIGIN_FORK:
        return _text(row, "forked_from_session_id") or None
    return None


def build_origin_fields(row: Mapping[str, Any]) -> Dict[str, Optional[str]]:
    """账本条目来源字段(开关开启时才并入响应)

    Args:
        row: 数据行
    """
    origin = derive_origin(row)
    return {
        "origin": origin,
        "origin_label": ORIGIN_LABELS.get(origin, ORIGIN_LABELS[ORIGIN_MANUAL]),
        "origin_from_session_id": derive_origin_from(row),
    }