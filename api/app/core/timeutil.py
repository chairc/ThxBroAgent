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

"""时间基准工具

全仓库时间基准约定: **naive UTC**(对应 PG 列 `TIMESTAMP WITHOUT TIME ZONE`)。

历史缺陷根因(本次修复): 仓储层用本地时钟 `datetime.now()` 与 DB 写入的 UTC
`created_at` 比较, 东八区下阈值整体偏移 8 小时, 时间保护窗口实际失效
(120 秒保护变成"删除 8 小时内的所有空会话"), 导致同一用户短时间连续创建
的多个空会话被误删。

DB 列默认值 `CURRENT_TIMESTAMP` 在 PG 会话时区为 UTC(生产实测)时写入的正是
naive UTC, 与 `utc_now()` 同基准; 应用侧任何"写时间/比时间"都应使用本函数,
不得直接调用 `datetime.now()`(本地时区)。
"""
from datetime import datetime, timezone


def utc_now() -> datetime:
    """当前 UTC 时间(naive, 无 tzinfo)

    故意去除 tzinfo: 目标列是 `TIMESTAMP WITHOUT TIME ZONE`, asyncpg 对
    aware datetime 会按列类型做隐式转换, 显式去掉可保证与列内既有数据同基准。
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
