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

"""会话事件领域模型。

定义计划、步骤、工具、消息、等待、完成与错误等 SSE 事件的数据结构。
"""
import uuid
from datetime import datetime
from enum import Enum
from typing import Literal, List, Union, Optional, Any, Dict, Annotated

from pydantic import BaseModel, Field

from app.core.timeutil import utc_now
from app.domain.files.models.file import File
from app.domain.sessions.models.plan import Plan, Step
from app.domain.agents.models.research import ResearchSummary
from app.domain.agents.models.search import SearchResultItem
from app.domain.agents.models.tool_result import ToolResult


class PlanEventStatus(str, Enum):
    """规划事件状态"""
    CREATED = "created"  # 已创建
    UPDATED = "updated"  # 已更新
    COMPLETED = "completed"  # 已完成


class StepEventStatus(str, Enum):
    """步骤事件状态"""
    STARTED = "started"  # 已开始
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"  # 失败
    # E3异步工具事件化: 步骤挂起等待后台任务完成(仅async_tool_enabled开启时产出,
    # 会话进入WAITING,任务完成事件回流后自动唤醒续接;前端未识别时按"执行中"降级展示)
    ASYNC_WAITING = "async_waiting"  # 等待后台异步任务完成


class ToolEventStatus(str, Enum):
    """工具事件状态类型枚举"""
    CALLING = "calling"  # 调用中
    CALLED = "called"  # 调用完毕


class BaseEvent(BaseModel):
    """基础事件类型"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 事件id
    type: Literal[""] = ""  # 事件的类型
    # 事件时间统一 naive UTC(见 core.timeutil): 该值会写入 sessions.latest_message_at
    # 参与会话列表排序, 用本地时钟会在进程时区非UTC时导致排序错位
    created_at: datetime = Field(default_factory=utc_now)  # 事件创建时间


class PlanEvent(BaseEvent):
    """规划事件类型"""
    type: Literal["plan"] = "plan"
    plan: Plan  # 规划
    status: PlanEventStatus = PlanEventStatus.CREATED  # 规划事件状态


class TitleEvent(BaseEvent):
    """标题事件类型"""
    type: Literal["title"] = "title"
    title: str = ""  # 标题


class StepEvent(BaseEvent):
    """子任务/步骤事件

    进度状态扩展:
    - progress: 步骤执行进度(0-100),0 表示未上报/未启用,100 表示完成
      - STARTED 事件: progress=0(开始)或基于已执行工具数估算
      - STARTED 中间进度事件: progress=N(工具调用推进)
      - COMPLETED 事件: progress=100
      - FAILED 事件: progress 保持上次值,前端据此显示中断位置
    前端契约: progress=0 时等价于未上报,前端可不展示进度条
    """
    type: Literal["step"] = "step"
    step: Step  # 步骤信息
    status: StepEventStatus = StepEventStatus.STARTED
    message: str = ""  # 步骤事件附加说明(如重试原因),默认为空
    progress: int = 0  # 步骤执行进度(0-100),0 表示未上报


class MessageEvent(BaseEvent):
    """消息事件，包含人类消息和AI消息

    is_streaming: 流式delta标记，True表示该消息为流式输出的增量chunk，
                  仅推送到SSE不持久化DB，前端累积显示。
                  仅 summarize() 的最终答案流式输出会产生此标记。
    is_final: 最终答案标记，True 表示该消息为会话最终答案（summarize 输出），
              AgentTaskRunner 据此写库（update_latest_message + increment_unread_message_count）。
              step.result / ask_user 等中间消息不携带 is_final=True。
    is_thinking: 思考过程标记，True 表示该消息为 LLM 思考内容(reasoning_content)的流式增量。
                 配合 is_streaming=True 仅推 SSE 不写 DB(思考属过程性信息,历史回放不需要)。
                 前端据此路由到「思考中」区域展示;PlannerAgent/ReActAgent 据此守卫跳过 Plan/Step JSON 解析。
    """
    type: Literal["message"] = "message"
    role: Literal["user", "assistant"] = "assistant"  # 消息角色
    message: str = ""  # 消息本身
    attachments: List[File] = Field(default_factory=list)  # 附件列表信息
    is_streaming: bool = False  # 流式delta标记，True表示增量chunk仅推SSE不写DB
    is_final: bool = False  # 最终答案标记，True 表示会话最终答案（summarize 输出）
    is_thinking: bool = False  # 思考过程标记，True 表示思考内容增量(配合 is_streaming 仅推 SSE)
    # 心跳/软警告标记(True必伴随is_streaming=True): 长任务进度心跳经SSE推送
    # 重置无事件超时计时器,前端按此标志过滤不渲染为对话气泡。
    # 结构化标志替代文案前缀匹配(前缀硬编码会随文案演进漂移,导致心跳刷屏)
    is_heartbeat: bool = False
    # ask_user提问标记: message_ask_user的提问文本经MessageEvent下发(CALLING时),
    # 前端据此豁免"执行期中间正文收纳"逻辑,保证提问始终显示在主时间线
    # (提问需用户回答,被收纳进步骤卡小字将导致WAITING会话看不到问题)
    is_ask: bool = False
    # 反问候选答案(只增不改): 模型随 message_ask_user 提供的短选项,
    # 前端渲染为一键发送的选择列表; 空列表表示未提供, 按原正文渲染。
    # 开关 ASK_USER_OPTIONS_ENABLED 关闭时恒为空。
    ask_options: List[str] = Field(default_factory=list)
    # U4 群聊身份标识(只增不改): 普通会话为空,前端按现状渲染;
    # 群聊轮次按实际产出该消息的 Bot 打标,失败成员消息额外携带失败原因,
    # 前端据此显示名称/头像/失败态(明确视觉区分,不并入普通气泡)。
    bot_id: Optional[str] = None
    bot_name: Optional[str] = None
    bot_avatar_url: Optional[str] = None
    bot_status: Optional[str] = None  # completed/failed;None=非群聊消息
    bot_error: Optional[str] = None  # 失败原因(bot_status=failed 时非空)
    # 本轮回答所用模型(只增不改): 仅消息级模型选择生效时填充,
    # 部署主模型/群聊 Bot 路径保持 None, 前端按现状渲染。
    model_id: Optional[str] = None
    model_name: Optional[str] = None
    model_scope: Optional[str] = None  # official/personal


class BrowserToolContent(BaseModel):
    """浏览器工具扩展内容"""
    screenshot: Optional[str] = None  # 浏览器快照截图(节流时可能为空)
    message: Optional[str] = None  # 操作结果摘要(无截图时供前端展示,避免"等待页面截图"误导)


class SearchToolContent(BaseModel):
    """搜索工具内容"""
    results: List[SearchResultItem]  # 搜索结果列表


class ShellToolContent(BaseModel):
    """Shell工具内容"""
    console: Any  # 控制台内容


class FileToolContent(BaseModel):
    """文件工具内容"""
    content: str  # 文件内容


class MCPToolContent(BaseModel):
    """MCP工具内容"""
    result: Any  # MCP工具结果(图片base64已剥离,仅保留文本结构)
    images: Optional[List[str]] = None  # MCP工具返回的图片URL列表(已上传OSS,供前端展示)


class A2AToolContent(BaseModel):
    """A2A智能体工具内容"""
    a2a_result: Any  # A2A智能体调用结果


class SkillToolContent(BaseModel):
    """技能工具内容"""
    result: Any  # 技能工具结果


class DeepResearchToolContent(BaseModel):
    """深度研究工具内容，供前端展示研究摘要"""
    summary: ResearchSummary  # 研究总结（分档洞察+来源数+后续查询）


ToolContent = Union[
    BrowserToolContent,
    SearchToolContent,
    ShellToolContent,
    FileToolContent,
    MCPToolContent,
    A2AToolContent,
    SkillToolContent,
    DeepResearchToolContent,
]


class ToolEvent(BaseEvent):
    """工具事件

    is_streaming: Shell 输出流式增量标记，True 表示该事件为命令执行期间的中间轮询输出，
                  仅推 SSE 不持久化 DB(中间输出频繁,历史回放只见 CALLED 完整 console)。
                  仅 stream_shell_output 启用时由 _poll_shell_console 产出。
    """
    type: Literal["tool"] = "tool"
    tool_call_id: str  # 工具调用id
    tool_name: str  # 工具箱/工具集的名字
    tool_content: Optional[ToolContent] = None  # 工具扩展内容
    function_name: str  # LLM调用函数/工具名字
    function_args: Dict[str, Any]  # LLM生成的工具调用参数
    function_result: Optional[ToolResult] = None  # 工具调用结果
    status: ToolEventStatus = ToolEventStatus.CALLING  # 工具事件状态
    is_streaming: bool = False  # Shell 输出流式增量标记，True 表示中间轮询事件仅推 SSE 不写 DB
    # E2并行可观测: 本轮该调用所属并行分组大小(2+),None=串行执行/未知。
    # 契约只增不改: 前端/DB旧消费者忽略该字段不受影响,CALLED阶段携带。
    parallel_batch: Optional[int] = None
    # Q3工具审批附注: 审批门禁(tool_approval_mode=observe/enforce)对该调用的
    # 最新决策(observed/executed/intercepted/approved_by_user),None=门禁关闭或
    # read直通。契约只增不改,CALLED阶段携带,前端可忽略。
    approval_decision: Optional[str] = None


class WaitEvent(BaseEvent):
    """等待事件，等待用户输入确认

    E3异步工具事件化扩展: async_handles非空表示等待对象是后台异步任务而非
    用户回复——任务完成事件回流后由SessionWakeService自动唤醒续接,用户无需
    回复。字段只增不改,旧消费者忽略不受影响。
    """
    type: Literal["wait"] = "wait"
    # 挂起等待的后台任务句柄列表:[{"task_id": ..., "tool_name": ...}](空=等待用户回复)
    async_handles: List[Dict[str, str]] = Field(default_factory=list)
    # 等待原因(生产者显式填写的一句话, 如提问原文/后台任务通知/登录过期说明)。
    # 字段只增不改, 旧消费者忽略不影响; 为空表示原因不可得, 由消费方保持空态而非推断。
    reason: str = ""


class ErrorAction(BaseModel):
    """失败卡片的可执行动作（U1）

    契约只增不改：旧前端忽略该结构不受影响。
    动作枚举冻结，前端按枚举渲染按钮；label 可覆盖默认文案（如非管理员的
    "复制并通知管理员"），target 仅用于路由类动作（/admin、/bots、/）。
    """
    action: Literal[
        "retry_turn",        # 重试本轮（重发末轮用户消息）
        "resume_from_here",  # 从这里继续（分叉会话 + 继续指令）
        "adjust_budget",     # 调整预算（管理员跳配置；非管理员改为复制诊断）
        "change_approach",   # 换个方式（预填缩短后的输入重新发起）
        "copy_diagnostics",  # 复制诊断信息（错误码 + 事件 id + 时间 + URL）
        "open_bot_list",     # 返回可用 Bot 列表
        "new_session",       # 新建会话
        "open_plan_credits", # 打开设置-套餐积分
    ]
    label: str = ""
    target: str = ""


class ErrorEvent(BaseEvent):
    """错误事件

    结构化字段(C1错误恢复, 85aba594实证: 技术原文错误无恢复入口):
    - error_code: 错误码(前端按码渲染图标/文案; 缺省为通用INTERNAL)
    - retryable: 可重试本轮(前端渲染"重试"按钮; 业务性错误应为False)
    - user_message: 面向用户的中文文案(缺省回落error原文)
    U1失败卡片(只增不改):
    - hint: 一句话"为什么"(≤60字), 空=前端不展示该行
    - actions: 1-3个可执行动作(枚举见ErrorAction), 空=前端走旧渲染
    三字段均可选, 旧事件缺省时前端按原逻辑渲染(向后兼容)。
    """
    type: Literal["error"] = "error"
    error: str = ""  # 错误信息(技术原文, 供排查)
    error_code: str = ""  # 错误码: TASK_TIMEOUT/LLM_ERROR/SANDBOX_ERROR/LOCAL_NODE_OFFLINE/INTERNAL
    retryable: bool = False  # 是否建议重试本轮(默认False, 显式置True才渲染重试入口)
    user_message: str = ""  # 用户可读文案(空=前端回落error原文)
    hint: str = ""  # U1: 一句话"为什么"(空=不展示)
    actions: List[ErrorAction] = Field(default_factory=list)  # U1: 可执行动作(≤3)


class DoneEvent(BaseEvent):
    """结束事件类型"""
    type: Literal["done"] = "done"


class QueuedEvent(BaseEvent):
    """排队事件(P1-3, 仅推 SSE 不落库)

    会话已有活跃轮次时, 新用户消息进入持久化队列; 前端据此展示排队条。
    该事件不代表本轮结束(入队请求的 SSE 在事件后自然关闭)。
    """
    type: Literal["queued"] = "queued"
    queue_id: str
    status: Literal["queued", "dispatching", "canceled", "expired", "failed"] = "queued"
    position: int = 1     # 位次(1=下一个执行)
    pending: int = 0      # 该会话排队总数(含本项)
    preview: str = ""     # 消息摘要(≤80 字, 不含完整正文)


class SandboxScanEvent(BaseEvent):
    """沙箱交付物主动扫描结果事件(批次45 )

    SUMMARIZING 阶段 session.files 为空时,Flow 主动扫描沙箱,
    通过此事件将扫描到的文件路径回传给 Runner 进行同步。

    内部事件: Runner 处理后不 yield 给外层(不持久化/不推送前端)。
    """
    type: Literal["sandbox_scan"] = "sandbox_scan"
    file_paths: List[str] = Field(default_factory=list)  # 扫描到的交付物沙箱路径


class FileSyncStatus(str, Enum):
    """文件同步事件状态"""
    DISCOVERED = "discovered"  # 发现文件(元数据先行,前端立即展示同步中徽标)
    SYNCED = "synced"  # 同步完成(携带OSS地址)
    LOST = "lost"  # 内容丢失(沙箱销毁前仍未同步成功)


class FileEvent(BaseEvent):
    """文件同步状态事件(P2元数据先行)

    文件从"被发现"到"可下载"的全生命周期推流:
    - discovered: File落库SYNCING时即时推送(不落库,实时流展示)
    - synced: 后台上传完成时推送(任务结束后到达时前端以files接口状态兜底)
    - lost: 沙箱销毁守卫终局时推送(显式告知不可恢复,杜绝静默404)
    """
    type: Literal["file"] = "file"
    file: File  # 文件快照(含sync_status最新值)
    status: FileSyncStatus = FileSyncStatus.DISCOVERED  # 同步状态


class SkillEvent(BaseEvent):
    """技能使用事件

    告知前端本轮提问实际使用了哪些技能(显式 / 选择 + 附件自动匹配),
    前端据此在用户提问气泡内打"使用技能"标记; 无技能时零事件零噪声。
    """
    type: Literal["skill"] = "skill"
    skills: List[str] = Field(default_factory=list)  # 本轮使用的技能名(去重)


class SkillSuggestionEvent(BaseEvent):
    """技能提炼建议事件

    复杂任务轮次结束后, 由轻量LLM判定本轮回答值得沉淀为技能时发出;
    前端据此在最终回答下方展示"是否提炼为技能"问询。
    问候/常识问答走直答链路不经过Planner, 不会产生该事件。
    """
    type: Literal["skill_suggestion"] = "skill_suggestion"


class CompletionCheckEvent(BaseEvent):
    """完成核对事件（U3，仅 warn 模式下有未完成项时发出）

    只提示不阻断：任务仍按原逻辑判定完成，前端在最终回答下方展示折叠核对条。
    判据解析与完成度文本启发不在本事件内计算，只汇总既有结果。
    """
    type: Literal["completion_check"] = "completion_check"
    blockers: List[Dict[str, str]] = Field(default_factory=list)
    mode: str = "warn"


# 定义应用事件类型声明
Event = Annotated[
    Union[
        PlanEvent,
        TitleEvent,
        StepEvent,
        MessageEvent,
        ToolEvent,
        WaitEvent,
        ErrorEvent,
        DoneEvent,
        QueuedEvent,
        SandboxScanEvent,
        FileEvent,
        SkillEvent,
        SkillSuggestionEvent,
        CompletionCheckEvent,
    ],
    Field(discriminator="type"),
]
