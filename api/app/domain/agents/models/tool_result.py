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

"""工具执行结果模型

定义工具返回内容、成功标志与结构化元数据的统一载体。
"""
from typing import Optional, TypeVar, Generic

from pydantic import BaseModel

T = TypeVar("T")


class ToolResult(BaseModel, Generic[T]):
    """工具结果Domain模型"""
    success: bool = True  # 是否成功调用
    message: Optional[str] = ""  # 额外的信息提示
    data: Optional[T] = None  # 工具的执行结果/数据
    code: Optional[int] = None  # 沙箱原始状态码(方案B边界修复: 调用方据此区分400超时与404会话回收)

    @property
    def auth_expired(self) -> bool:
        """登录态是否失效(MCP业务系统返回未登录/登录已过期时置True)

        由MCP层识别业务错误文本后打标(data._auth_expired),ReAct层据此
        暂停任务等待用户重新登录;结构化标记是唯一判定源,避免上层文本误判。
        """
        return isinstance(self.data, dict) and self.data.get("_auth_expired") is True

    @classmethod
    def from_sandbox(cls, code: int, msg: str, data: Optional[T], **kwargs) -> "ToolResult":
        """将从沙箱中返回的API数据转换成工具结果

        Args:
            code: 代码
            msg: 消息文本
            data: 数据
        """
        return cls(
            success=True if code < 300 else False,
            message=msg,
            data=data,
            code=code,
        )