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

"""事件到 SSE 映射。

把领域事件转换为前端消费的 SSE 事件载荷，并维护字段白名单。
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Self, Type, Literal, List, Union, get_args

from pydantic import BaseModel, Field, ConfigDict, model_serializer

from app.core.timeutil import utc_now
from app.domain.sessions.models.event import (
    Event, PlanEvent, ToolEventStatus, ToolEvent, StepEvent, StepEventStatus, ErrorEvent,
)
from app.domain.files.models.file import File
from app.domain.sessions.models.plan import ExecutionStatus
from app.domain.agents.delivery.failure_guidance import apply_guidance


# StepEventStatus → ExecutionStatus 映射(步骤事件状态序列化专用)
# 根因修复: StepEvent.step 是共享可变引用,step.status 可能在事件持久化前被
# react.py 中的 step.status = COMPLETED 赋值污染,导致进度事件快照错误捕获 completed。
# event.status(StepEventStatus)在事件创建时设定且不可变,始终正确反映事件语义:
#   STARTED → RUNNING(执行中,含进度推进)
#   COMPLETED → COMPLETED(步骤完成)
#   FAILED → FAILED(步骤失败)
_STEP_EVENT_STATUS_MAP: dict[StepEventStatus, ExecutionStatus] = {
    StepEventStatus.STARTED: ExecutionStatus.RUNNING,
    StepEventStatus.COMPLETED: ExecutionStatus.COMPLETED,
    StepEventStatus.FAILED: ExecutionStatus.FAILED,
}


def _to_epoch_seconds(value: datetime) -> int:
    """把事件时间序列化为秒级 Unix 时间戳

    仓库时间基准为 naive UTC(见 core.timeutil): naive 值必须按 UTC 解释再转换,
    否则进程时区非UTC时(如东八区)时间戳会整体偏移, 前端换算后显示错位。

    Args:
        value: 事件时间(naive UTC 或带时区)
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp())


class BaseEventData(BaseModel):
    """基础事件数据"""
    event_id: Optional[str] = None  # 事件id
    created_at: datetime = Field(default_factory=utc_now)  # 事件时间

    # pydantic v2写法，序列化时将datetime转换为时间戳
    model_config = ConfigDict(json_encoders={
        datetime: _to_epoch_seconds
    })

    @classmethod
    def base_event_data(cls, event: Event) -> Dict[str, Any]:
        """类方法，用于将事件Domain模型转换成基础事件数据字典

        Args:
            event: 事件对象
        """
        return {
            "event_id": event.id,
            "created_at": _to_epoch_seconds(event.created_at),
        }

    @classmethod
    def from_event(cls, event: Event) -> Self:
        """从事件Domain模型中构建基础事件数据

        Args:
            event: 事件对象
        """
        return cls(
            **cls.base_event_data(event),
            **event.model_dump(mode="json", exclude={"id", "type", "created_at"}),
        )


class BaseSSEEvent(BaseModel):
    """基础流式事件数据类型"""
    event: str  # 事件类型
    data: BaseEventData  # 数据

    @classmethod
    def from_event(cls, event: Event) -> Self:
        """将事件Domain模型转换成基础流式事件

        Args:
            event: 事件对象
        """
        # 1.获取事件数据的类型，如果没有则使用基础事件数据BaseEventData
        data_class: Type[BaseEventData] = cls.__annotations__.get("data", BaseEventData)

        # 2.调用构造函数完成初始化
        return cls(
            event=event.type,
            data=data_class.from_event(event),
        )


class CommonEventData(BaseEventData):
    """通用事件数据，让结构允许填充额外的数据"""
    model_config = ConfigDict(
        json_encoders={
            datetime: _to_epoch_seconds,
        },
        extra="allow",
    )


class CommonSSEEvent(BaseSSEEvent):
    """通用事件"""
    event: str
    data: CommonEventData


class MessageEventData(BaseEventData):
    """消息事件数据"""
    role: Literal["user", "assistant"] = "assistant"
    message: str = ""
    attachments: List[File] = Field(default_factory=list)
    is_streaming: bool = False  # 流式delta标记，True表示增量chunk
    is_final: bool = False  # 最终答案标记，True 表示会话最终答案（summarize 输出）
    is_thinking: bool = False  # 思考过程标记，True 表示思考内容增量(前端路由到「思考中」区域)
    # 心跳/软警告标记(只增不改): True表示SSE-only进度心跳(必伴随is_streaming=True),
    # 前端据此过滤不进入对话时间线; 默认False与既有载荷语义一致
    is_heartbeat: bool = False
    is_ask: bool = False  # ask_user提问标记，True 表示提问文本(前端豁免中间正文收纳)
    # 反问候选答案(只增不改): 空列表表示未提供，前端按原正文渲染
    ask_options: List[str] = Field(default_factory=list)
    # U4 群聊身份标识(只增不改): 普通会话恒为 None,前端按现状渲染;
    # from_event 显式白名单构造,缺字段会导致前端拿到空身份(失败态退化为普通气泡)
    bot_id: Optional[str] = None
    bot_name: Optional[str] = None
    bot_avatar_url: Optional[str] = None
    bot_status: Optional[str] = None  # completed/failed
    bot_error: Optional[str] = None  # 失败原因(bot_status=failed 时非空)
    # 模型标识(只增不改): 仅消息级模型选择生效时非空, 前端据此显示本轮模型
    model_id: Optional[str] = None
    model_name: Optional[str] = None
    model_scope: Optional[str] = None


class MessageSSEEvent(BaseSSEEvent):
    """流式消息事件数据响应结构"""
    event: Literal["message"] = "message"
    data: MessageEventData

    @classmethod
    def from_event(cls, event: Event) -> Self:
        """从事件构建

        Args:
            event: 事件对象
        """
        return cls(
            data=MessageEventData(
                **BaseEventData.base_event_data(event),
                role=event.role,
                message=event.message,
                attachments=event.attachments,
                is_streaming=getattr(event, "is_streaming", False),
                is_final=getattr(event, "is_final", False),
                is_thinking=getattr(event, "is_thinking", False),
                is_heartbeat=getattr(event, "is_heartbeat", False),
                is_ask=getattr(event, "is_ask", False),
                ask_options=getattr(event, "ask_options", []) or [],
                bot_id=getattr(event, "bot_id", None),
                bot_name=getattr(event, "bot_name", None),
                bot_avatar_url=getattr(event, "bot_avatar_url", None),
                bot_status=getattr(event, "bot_status", None),
                bot_error=getattr(event, "bot_error", None),
                model_id=getattr(event, "model_id", None),
                model_name=getattr(event, "model_name", None),
                model_scope=getattr(event, "model_scope", None),
            )
        )


class TitleEventData(BaseEventData):
    """标题事件数据"""
    title: str


class TitleSSEEvent(BaseSSEEvent):
    """标题流式事件"""
    event: Literal["title"] = "title"
    data: TitleEventData


class StepEventData(BaseEventData):
    """步骤事件数据"""
    id: str  # 步骤id
    status: ExecutionStatus  # 步骤执行状态
    description: str  # 步骤描述
    progress: int = 0  # 步骤执行进度(0-100),新增,0 表示未上报


class StepSSEEvent(BaseSSEEvent):
    """步骤流式事件"""
    event: Literal["step"] = "step"
    data: StepEventData

    @classmethod
    def from_event(cls, event: StepEvent) -> Self:
        """从事件构建

        Args:
            event: 事件对象
        """
        return cls(
            data=StepEventData(
                **BaseEventData.base_event_data(event),
                status=_STEP_EVENT_STATUS_MAP.get(event.status, ExecutionStatus.RUNNING),
                id=event.step.id,
                description=event.step.description,
                progress=getattr(event, "progress", 0),
            )
        )


class PlanEventData(BaseEventData):
    """计划事件数据"""
    steps: List[StepEventData]


class PlanSSEEvent(BaseSSEEvent):
    """计划流式事件"""
    event: Literal["plan"] = "plan"
    data: PlanEventData

    @classmethod
    def from_event(cls, event: PlanEvent) -> Self:
        """从事件构建

        Args:
            event: 事件对象
        """
        return cls(
            data=PlanEventData(
                **BaseEventData.base_event_data(event),
                steps=[
                    StepEventData(
                        **BaseEventData.base_event_data(event),
                        id=step.id,
                        status=step.status,
                        description=step.description,
                    )
                    for step in event.plan.steps
                ]
            )
        )


class ToolEventData(BaseEventData):
    """工具事件数据"""
    tool_call_id: str  # 工具调用id
    name: str  # 工具箱名字
    status: ToolEventStatus  # 工具状态
    function: str  # 工具名字
    args: Dict[str, Any]  # 工具参数
    content: Optional[Any] = None  # 工具调用结果
    # 工具执行成败(AQ: 来自function_result, 供前端细粒度展示如桌面会话
    # 本地文件卡片仅在打开成功时渲染); 无结果工具/旧事件为None(向后兼容)
    success: Optional[bool] = None
    is_streaming: bool = False  # Shell 输出流式增量标记，True 表示中间轮询事件仅推 SSE 不写 DB


class ToolSSEEvent(BaseSSEEvent):
    """工具流式事件"""
    event: Literal["tool"] = "tool"
    data: ToolEventData

    @classmethod
    def from_event(cls, event: ToolEvent) -> Self:
        """从事件构建

        Args:
            event: 事件对象
        """
        return cls(
            data=ToolEventData(
                **BaseEventData.base_event_data(event),
                tool_call_id=event.tool_call_id,
                name=event.tool_name,
                status=event.status,
                function=event.function_name,
                args=event.function_args,
                content=event.tool_content,
                success=event.function_result.success if event.function_result else None,
                is_streaming=getattr(event, "is_streaming", False),
            )
        )


class DoneSSEEvent(BaseSSEEvent):
    """停止流式事件"""
    event: Literal["done"] = "done"


class WaitEventData(BaseEventData):
    """等待事件数据（U2 等待原因可见化）

    契约只增不改：仅补充"在等什么"所需的最小字段。
    - async_handles 非空 = 等待后台异步任务回流（用户无需回复）
    - async_handles 为空 = 等待用户输入（提问/确认），与旧载荷语义一致
    """
    async_handles: List[Dict[str, str]] = Field(default_factory=list)


class WaitSSEEvent(BaseSSEEvent):
    """等待人类输入流式事件"""
    event: Literal["wait"] = "wait"
    data: WaitEventData


class ErrorEventData(BaseEventData):
    """错误事件数据

    U1失败卡片字段(只增不改): 均为可选, 空值在序列化时剔除,
    保证开关关闭时错误事件载荷与既有版本完全一致(空值不新增键)。
    """
    error: str
    error_code: Optional[str] = None
    retryable: Optional[bool] = None
    user_message: Optional[str] = None
    hint: Optional[str] = None
    actions: List[Dict[str, Any]] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _drop_empty(self, handler):
        """剔除空值键: 开关关闭时SSE载荷与旧版本逐键一致

        False同样剔除(旧载荷无retryable键, 缺失与False等价)。
        """
        data = handler(self)
        return {
            key: value
            for key, value in data.items()
            if value is not False and value not in (None, "", [], {})
        }


class ErrorSSEEvent(BaseSSEEvent):
    """错误流式事件"""
    event: Literal["error"] = "error"
    data: ErrorEventData


class FileEventData(BaseEventData):
    """文件同步状态事件数据(P2元数据先行)

    status: discovered(发现,SYNCING) | synced(同步完成) | lost(内容丢失)
    """
    file: File
    status: str


class FileSSEEvent(BaseSSEEvent):
    """文件同步状态流式事件"""
    event: Literal["file"] = "file"
    data: FileEventData


class CompletionCheckEventData(BaseEventData):
    """完成核对事件数据（U3，仅 warn 模式下有未完成项时出现）"""
    blockers: List[Dict[str, str]] = Field(default_factory=list)
    mode: str = "warn"


class CompletionCheckSSEEvent(BaseSSEEvent):
    """完成核对流式事件"""
    event: Literal["completion_check"] = "completion_check"
    data: CompletionCheckEventData


class QueuedEventData(BaseEventData):
    """排队事件数据(P1-3, 仅推 SSE 不落库)"""
    queue_id: str
    status: str = "queued"
    position: int = 1
    pending: int = 0
    preview: str = ""


class QueuedSSEEvent(BaseSSEEvent):
    """排队流式事件"""
    event: Literal["queued"] = "queued"
    data: QueuedEventData

    @classmethod
    def from_event(cls, event: Event) -> Self:
        """从事件构建

        Args:
            event: 事件对象
        """
        return cls(
            data=QueuedEventData(
                **BaseEventData.base_event_data(event),
                queue_id=event.queue_id,
                status=event.status,
                position=event.position,
                pending=event.pending,
                preview=event.preview,
            )
        )


# 定义Agent流式事件类型集合
AgentSSEEvent = Union[
    CommonSSEEvent,
    MessageSSEEvent,
    TitleSSEEvent,
    StepSSEEvent,
    PlanSSEEvent,
    ToolSSEEvent,
    DoneSSEEvent,
    ErrorSSEEvent,
    WaitSSEEvent,
    FileSSEEvent,
    CompletionCheckSSEEvent,
    QueuedSSEEvent,
]


@dataclass
class EventMapping:
    """事件映射数据类，用于存储事件映射信息，涵盖流式事件类型、数据类、事件类型字符串"""
    sse_event_class: Type[BaseSSEEvent]
    data_class: Type[BaseEventData]
    event_type: str


class EventMapper:
    """事件映射类，利用Python自身提供的自省机制，将业务逻辑中的Event转换成适合流式传输的AgentSSEEvent"""
    # 缓存映射(type: EventMapping)
    _cache_mapping: Optional[Dict[str, EventMapping]] = None

    @staticmethod
    def _get_event_type_mapping() -> Dict[str, EventMapping]:
        """通过反射动态构建从事件类型字符串到AgentSSEEvent的映射"""
        # 1.判断缓存映射是否存在，如果存在则直接返回
        if EventMapper._cache_mapping is not None:
            return EventMapper._cache_mapping

        # 2.获取AgentSSEEvent的所有可能存在类
        sse_event_classes = get_args(AgentSSEEvent)
        mapping = {}

        # 3.循环遍历AgentSSEEvent可能的所有类逐个处理
        for sse_event_class in sse_event_classes:
            # 4.跳过基类
            if sse_event_class == BaseSSEEvent:
                continue

            # 5.检查类是否包含event属性
            if hasattr(sse_event_class, "__annotations__") and "event" in sse_event_class.__annotations__:
                # 6.提取事件字段
                event_field = sse_event_class.__annotations__["event"]

                # 7.提取事件的具体值(Literal的值)
                if hasattr(event_field, "__args__") and len(event_field.__args__) > 0:
                    event_type = event_field.__args__[0]

                    # 8.提取sse的载荷数据
                    data_class = None
                    if hasattr(sse_event_class, "__annotations__") and "data" in sse_event_class.__annotations__:
                        data_class = sse_event_class.__annotations__["data"]

                    # 9.构建并注册映射关系
                    mapping[event_type] = EventMapping(
                        sse_event_class=sse_event_class,
                        data_class=data_class,
                        event_type=event_type
                    )

        # 10.更新类级缓存
        EventMapper._cache_mapping = mapping
        return mapping

    @staticmethod
    def event_to_sse_event(event: Event) -> AgentSSEEvent:
        """将领域事件转换为Agent流式事件模型

        Args:
            event: 事件对象
        """
        # 统一失败语义: 所有 ErrorEvent 在出口补齐 hint/actions(开关关闭时为
        # 空操作)。避免仅在部分失败路径显式调用 apply_guidance 时,模型异常、
        # 迭代溢出等遗漏路径退化成无动作的旧错误展示。
        if isinstance(event, ErrorEvent):
            event = apply_guidance(event.model_copy())

        # 1.获取事件映射表
        event_type_mapping = EventMapper._get_event_type_mapping()

        # 2.根据传递进来的事件获取映射类
        event_mapping = event_type_mapping.get(event.type)

        # 3.如果找到了类型映射则进行转换
        if event_mapping:
            sse_event = event_mapping.sse_event_class.from_event(event)
            return sse_event

        # 4.如果没找到类型则使用通用类型
        return CommonSSEEvent.from_event(event)

    @staticmethod
    def events_to_sse_events(events: List[Event]) -> List[AgentSSEEvent]:
        """将领域事件模型列表转换为SSE流式事件列表

        Args:
            events: 事件列表
        """
        return list(filter(lambda x: x is not None, [
            EventMapper.event_to_sse_event(event) for event in events
        ]))