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

"""工具基类与声明装饰器

定义工具 schema、参数校验、调用协议与 @tool 注册方式。
"""
import copy
import inspect
from typing import Dict, Any, List, Callable, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.schema_i18n import TOOL_SCHEMA_EN


def _schema_with_english(schema: Dict[str, Any]) -> Dict[str, Any]:
    """按英文目录覆盖工具 schema 描述（未登记项回退中文）

    Args:
        schema: 中文工具 schema

    Returns:
        覆盖英文描述后的 schema 副本
    """
    function = schema.get("function", {})
    override = TOOL_SCHEMA_EN.get(function.get("name", ""))
    if not override:
        return schema
    localized = copy.deepcopy(schema)
    target = localized["function"]
    if override.get("description"):
        target["description"] = override["description"]
    properties = target.get("parameters", {}).get("properties", {})
    for key, desc in (override.get("parameters") or {}).items():
        prop = properties.get(key)
        if isinstance(prop, dict) and desc:
            prop["description"] = desc
    return localized

"""
工具设计思路:
1.所有工具都必须继承一个BaseTool基类，拥有统一的invoke方法用于调用该类下的对应工具;
2.定义一个装饰器，被该装饰器装饰的方法会填充_tool_name、_tool_description、_tool_schema属性;
3.工具类可以通过get_tools快速获取基于缓存的schema参数信息，这样LLM就可以便捷调用;
4.LLM生成的内容有可能会有幻觉，在调用工具前需要筛选出LLM生成参数中符合工具的相关数据;
"""


def tool(
        name: str,
        description: str,
        parameters: Dict[str, Dict[str, Any]],
        required: List[str],
) -> Callable:
    """声明一个 OpenAI Function Calling 工具

    Args:
        name: 工具名
        description: 工具用途描述
        parameters: 参数 schema 映射
        required: 必填参数名列表

    Returns:
        Callable: 工具声明装饰器
    """

    def decorator(func):
        """把工具元数据挂到目标方法上

        Args:
            func: 被装饰的方法

        Returns:
            Callable: 原方法
        """
        # 1.创建工具声明数据结构
        tool_schema = {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": parameters,
                    "required": required,
                }
            }
        }

        # 2.将对应属性绑定到func上
        func._tool_name = name
        func._tool_description = description
        func._tool_schema = tool_schema

        return func

    return decorator


class BaseTool:
    """基础工具类，用于定义一个工具类，管理统一的工具集"""
    name: str = ""  # 工具集的名字

    # LLM 误传信封键(生产6ef35075实锤: write_file 两次以 {"arguments":{...}} 包裹调用,
    # 信封键不在方法签名内被 _filter_parameters 丢弃 → 报缺参 → LLM 重新生成长内容重发,
    # 每次浪费一轮生成;协议层 tool_calls 已有 arguments 字段,个别模型会再嵌一层同名信封)
    _ENVELOPE_KEYS = ("arguments",)

    def __init__(self) -> None:
        """构造函数，完成缓存初始化"""
        self._tools_cache = None
        self._tools_cache_en = None

    @classmethod
    def _unwrap_envelope(cls, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """解包 LLM 误传的信封包裹参数(如 {"arguments": {"filepath": ..., "content": ...}})

        仅当信封值为 dict 时将其内容并入 kwargs(setdefault 语义: 已显式传入的
        扁平参数优先,不被信封覆盖);非 dict 信封值原样保留由后续过滤处理。
        """
        merged = dict(kwargs)
        for key in cls._ENVELOPE_KEYS:
            envelope = merged.get(key)
            if isinstance(envelope, dict):
                del merged[key]
                for k, v in envelope.items():
                    merged.setdefault(k, v)
        return merged

    @classmethod
    def _filter_parameters(cls, method: Callable, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """传递method+kwargs并过滤参数，使其符合method参数的要求，因为LLM输出的内容有可能有幻觉"""
        # 1.定义一个变量用于存储过滤后的字典信息
        filtered_kwargs = {}
        sign = inspect.signature(method)

        # 2.循环遍历kwargs的所有数据
        for key, value in kwargs.items():
            if key in sign.parameters:
                filtered_kwargs[key] = value

        return filtered_kwargs

    @staticmethod
    def _find_missing_required_params(method: Callable, filtered_kwargs: Dict[str, Any]) -> list:
        """检查过滤后的参数是否覆盖了方法的所有必填参数(无默认值的参数)

        批次41防御性修复: LLM 偶发遗漏必填参数(如 shell_execute 的 session_id),
        导致 method(**filtered_kwargs) 抛出 TypeError,原始错误信息(如 "missing 1
        required positional argument: 'session_id'")对 LLM 不可读,引发循环重试超时。
        此方法在调用前检测缺失参数,供 invoke() 返回清晰错误提示。

        Args:
            method: 被装饰的工具方法
            filtered_kwargs: 经 _filter_parameters 过滤后的参数字典

        Returns:
            缺失的必填参数名列表(空列表表示参数齐全)
        """
        sign = inspect.signature(method)
        missing = []
        for name, param in sign.parameters.items():
            # 跳过 *args/**kwargs 和有默认值的参数
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            if param.default is not inspect.Parameter.empty:
                continue
            # 无默认值且未传入 → 缺失
            if name not in filtered_kwargs:
                missing.append(name)
        return missing

    def get_tools(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取所有已注册的工具列表schema信息，用于LLM绑定工具

        Args:
            language: 工作语言；``None``/``zh`` 返回中文母版，其余返回英文覆盖版本
                （未登记英文描述的工具/参数回退中文）

        Returns:
            工具 schema 列表
        """
        if language in (None, "zh"):
            if self._tools_cache is not None:
                return self._tools_cache
            tools = []
            for _, method in inspect.getmembers(self, inspect.ismethod):
                if hasattr(method, "_tool_schema"):
                    tools.append(getattr(method, "_tool_schema"))
            self._tools_cache = tools
            return tools

        if self._tools_cache_en is None:
            self._tools_cache_en = [
                _schema_with_english(schema) for schema in self.get_tools()
            ]
        return self._tools_cache_en

    def has_tool(self, tool_name: str) -> bool:
        """判断工具集中是否存在指定工具

        Args:
            tool_name: 工具名

        Returns:
            bool: 存在返回 True
        """
        for _, method in inspect.getmembers(self, inspect.ismethod):
            if hasattr(method, "_tool_name") and getattr(method, "_tool_name") == tool_name:
                return True
        return False

    async def invoke(self, tool_name: str, **kwargs) -> ToolResult:
        """按工具名调用并返回执行结果

        Args:
            tool_name: 工具名
            **kwargs: 工具参数

        Returns:
            ToolResult: 工具执行结果
        """
        # 0.信封解包(BY轮): LLM 误传 {"arguments":{...}} 包裹时先解包再过滤,
        #    避免信封键被签名过滤丢弃后误报缺参
        kwargs = self._unwrap_envelope(kwargs)
        # 1.循环遍历工具集的所有方法
        for _, method in inspect.getmembers(self, inspect.ismethod):
            # 2.判断对应的方法是否存在_tool_name
            if hasattr(method, "_tool_name") and getattr(method, "_tool_name") == tool_name:
                # 3.筛选传递的kwargs参数保留method对应的参数，多余的剔除
                filtered_kwargs = self._filter_parameters(method, kwargs)

                # 4.校验必填参数(批次41): 缺失时返回清晰错误,避免 TypeError 循环重试
                missing = self._find_missing_required_params(method, filtered_kwargs)
                if missing:
                    missing_str = "、".join(missing)
                    return ToolResult(
                        success=False,
                        message=pick_localized(
                            f"工具[{tool_name}]缺少必需参数: {missing_str}。"
                            f"请补充这些参数后重新调用。",
                            f"Tool [{tool_name}] is missing required parameters: "
                            f"{', '.join(missing)}. Provide them and call again.",
                            active_language(),
                        ),
                    )

                # 5.调用方法获取工具结果
                return await method(**filtered_kwargs)

        # 6.如果循环结束还没有找到工具并调用则返回失败结果
        return ToolResult(success=False, message=pick_localized(
            f"工具[{tool_name}]未找到",
            f"Tool [{tool_name}] not found",
            active_language(),
        ))
