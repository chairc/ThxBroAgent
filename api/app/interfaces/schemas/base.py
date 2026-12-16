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

"""统一响应与时间序列化。

定义 {code,msg,data} 响应包装及 UTC/任务时区时间转换工具。
"""
from datetime import datetime, timezone
from typing import TypeVar, Generic, Optional

import pytz
from pydantic import BaseModel, Field

T = TypeVar("T")

# 默认任务时区(与 AutomationConfig.timezone 默认值保持一致)
DEFAULT_TASK_TIMEZONE = "Asia/Shanghai"

# ==================== 响应时间字段处理 ====================

def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """为naive时间补UTC时区标识(响应序列化用)

    容器时钟为UTC, 领域模型统一存naive时间(落库红线)。naive时间直接序列化不带时区后缀,
    前端 Date.parse 会按浏览器本地时区(东X区)解析, 导致显示时间恒差X小时
    (会话ca3d079d根因)。所有对外暴露的时间字段必须经此函数补齐UTC标识,
    前端才能解析为绝对时刻。

    naive时间一律按UTC解释; 已带时区的原样返回。

    Args:
        dt: 时间
    """
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def as_task_local(dt: Optional[datetime], timezone_name: Optional[str] = None) -> Optional[datetime]:
    """为naive的『任务时区本地墙上时间』补上对应时区标识(响应序列化用)

    与 as_utc 相反: 定时任务的 run_at / next_run_at 落库为任务时区(默认Asia/Shanghai)的
    本地墙上时间(§2.6-1落库红线), 而非UTC。若按UTC序列化(加 +00:00), 前端 new Date()
    会再按浏览器本地时区换算, 导致显示时间恒差一个时区偏移(设置14:40显示成22:40)。

    已带时区的原样返回。

    Args:
        dt: 时间
        timezone_name: 时区名称
    """
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt
    try:
        tz = pytz.timezone(timezone_name or DEFAULT_TASK_TIMEZONE)
    except pytz.UnknownTimeZoneError:
        tz = pytz.timezone(DEFAULT_TASK_TIMEZONE)
    return tz.localize(dt)


class Response(BaseModel, Generic[T]):
    """基础API响应结构，继承BaseModel，并定义泛型"""
    code: int = 200  # 业务状态码，和HTTP状态码保持一致
    msg: str = "success"  # 响应消息提示
    data: Optional[T] = Field(default_factory=dict)  # 响应数据默认为空字典

    @staticmethod
    def success(data: Optional[T] = None, msg: str = "success") -> "Response[T]":
        """成功消息，传递data+msg，code固定为200

        Args:
            data: 数据
            msg: 消息文本
        """
        return Response(code=200, msg=msg, data=data if data is not None else {})

    @staticmethod
    def fail(code: int, msg: str, data: Optional[T] = None) -> "Response[T]":
        """失败消息提示，携带code+msg+data

        Args:
            code: 代码
            msg: 消息文本
            data: 数据
        """
        return Response(code=code, msg=msg, data=data if data is not None else {})