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

"""S1 Coordinator-Worker: 本地Worker委派工具(delegate_workers)

对模型呈现与A2A delegate_remote_agents统一的批量委派语义,本地Worker池优先:
- Worker=派生会话(parent_session_id标记),独立事件流/沙箱/预算三重隔离,
  复用既有chat管道(事件持久化/交付验证/未读数全链路,与定时任务后台消费同机制)
- 每主会话并发上限(agent_config.worker_max_concurrency,Semaphore池排队);
  超限任务排队等待,不拒绝(资源放大防线)
- Worker终态摘要(最终消息+交付物清单)聚合回流为ToolResult(对齐项目完备性
  红线: 部分完成≠全部完成,失败项显式标注)
- 等待期间经进度发布器周期心跳(set_progress_notifier,同ShellTool/TaskCallbackTool
  的方案C通道),防主会话300s无事件看门狗误杀

领域工具不运行时依赖应用层(分层红线): 实际派生经spawn闭包注入
(由agent_service构建,内部委托WorkerSessionService)。
"""
import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool
from app.domain.agents.tools.worker_budget import split_worker_budgets

logger = logging.getLogger(__name__)

# 单次委派任务数上限(对齐A2A delegate护栏量级;子任务再多应拆多轮委派)
_MAX_DELEGATE_TASKS = 5


class WorkerTask(BaseModel):
    """单个Worker委派任务(规范化后的形态)"""
    instruction: str = Field(min_length=1)  # Worker要执行的完整任务指令
    role: Optional[str] = None  # S3群任务岗位(可选,命中群成员Bot时改走远程委派)


class WorkerDelegateTool(BaseTool):
    """本地Worker委派工具包: 无依赖子任务并行派生会话执行"""
    name: str = "worker"

    def __init__(
            self,
            spawn: Callable[
                [str, str, str, int, Optional[Callable[[str], Any]]],
                Awaitable[Dict[str, Any]],
            ],
            parent_session_id: str,
            user_id: str,
            max_concurrency: int,
            timeout_seconds: int,
            budget_provider: Optional[Callable[[], Optional[Any]]] = None,
            budget_share_ratio: Optional[float] = None,
            role_router: Optional[Callable[[str, Optional[str]], Optional[str]]] = None,
            remote_delegate: Optional[
                Callable[[str, str], Awaitable[Dict[str, Any]]]
            ] = None,
            bot_router: Optional[Callable[[str, Optional[str]], Optional[str]]] = None,
    ) -> None:
        """构造函数,完成工具包初始化

        Args:
            spawn: Worker派生闭包(签名: parent_session_id, user_id, instruction,
                timeout_seconds, progress, budgets(可选) → 报告dict;由应用层注入,
                内部走WorkerSessionService复用chat管道)
            parent_session_id: 宿主(Coordinator)会话id
            user_id: 会话归属用户id(Worker会话继承,鉴权/密钥/MCP权限一致)
            max_concurrency: Worker并发上限(Semaphore池排队)
            timeout_seconds: 单Worker执行超时(秒)
            budget_provider: 父会话工具预算追踪器提供者(S1子预算切分;
                None时Worker沿用自身默认预算)
            budget_share_ratio: Worker总份额占父会话剩余额度比例(默认0.6)
            role_router: S3群任务岗位路由器(instruction+role → agent_id或None;
                None或未命中时回落本地Worker,不改变既有行为)
            remote_delegate: 远程Bot委派闭包(agent_id, instruction → 报告dict;
                仅在角色路由命中时调用)
            bot_router: U4 本地群成员路由器(instruction+role → 本地bot_id或None;
                命中时Worker会话绑定该成员Bot,优先级高于远程角色路由)
        """
        super().__init__()
        self._spawn = spawn
        self._parent_session_id = parent_session_id
        self._user_id = user_id
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._timeout_seconds = timeout_seconds
        self._progress_notifier: Optional[Callable[[str], Any]] = None
        self._budget_provider = budget_provider
        self._budget_share_ratio = budget_share_ratio
        self._role_router = role_router
        self._remote_delegate = remote_delegate
        self._bot_router = bot_router

    def bind_bot_routing(
            self,
            role_router: Callable[[str, Optional[str]], Optional[str]],
            remote_delegate: Callable[[str, str], Awaitable[Dict[str, Any]]],
    ) -> None:
        """绑定群任务的角色路由与远程委派能力

        Args:
            role_router: 角色路由函数
            remote_delegate: 远程委派函数
        """
        self._role_router = role_router
        self._remote_delegate = remote_delegate

    def _route_role(self, task: WorkerTask) -> str:
        """解析子任务的目标Bot(未绑定路由器/异常/未命中均返回空串=本地执行)"""
        router = self._role_router
        if router is None:
            return ""
        try:
            return str(router(task.instruction, task.role) or "")
        except Exception as e:
            logger.warning(f"Group task role routing failed (fallback to local Worker): {e}")
            return ""

    def _route_local_bot(self, task: WorkerTask) -> str:
        """U4: 解析本地群成员 Bot（未绑定/异常/未命中返回空串=普通本地Worker）"""
        router = self._bot_router
        if router is None:
            return ""
        try:
            return str(router(task.instruction, task.role) or "")
        except Exception as e:
            logger.warning(f"Group member Bot routing failed (fallback to regular Worker): {e}")
            return ""

    def _reserve_child_budgets(self, worker_count: int) -> Dict[str, int]:
        """从父会话剩余额度切分Worker子预算(无追踪器/无剩余时返回空)

        父会话额度同步扣减,父子合计不超原上限;切分失败(追踪器异常)降级为
        Worker使用自身默认预算,不阻断委派。
        """
        provider = self._budget_provider
        if provider is None or worker_count <= 0:
            return {}
        try:
            tracker = provider()
            if tracker is None:
                return {}
            remaining = tracker.get_remaining_budgets()
            reservation = split_worker_budgets(
                remaining, worker_count, self._budget_share_ratio,
            )
            return tracker.reserve_budget(reservation)
        except Exception as e:
            logger.warning(f"Failed to split Worker sub-budgets (fallback to Worker default budget): {e}")
            return {}

    def set_progress_notifier(self, notifier: Callable[[str], Any]) -> None:
        """绑定长任务进度发布器

        Args:
            notifier: 接收进度文案的回调
        """
        self._progress_notifier = notifier

    def _notify_progress(self, text: str) -> None:
        """发布进度心跳(未绑定时静默跳过,异常降级不阻断委派)"""
        notifier = self._progress_notifier
        if notifier is None:
            return
        try:
            result = notifier(text)
            if asyncio.iscoroutine(result):
                # 后台消费协程结果,不阻塞委派路径(心跳尽力而为)
                asyncio.ensure_future(result)
        except Exception as e:
            logger.debug(f"Worker delegation progress heartbeat failed (fallback ignored): {e}")

    @staticmethod
    def _validate_tasks(tasks: Any) -> Tuple[List[WorkerTask], Optional[str]]:
        """校验并规范化委派任务列表

        Returns:
            (规范化任务列表, 错误消息);错误消息非None时调用方直接返回失败结果
        """
        if not isinstance(tasks, list) or not tasks:
            return [], pick_localized(
                "tasks必须为非空数组,每项含instruction字段",
                "tasks must be a non-empty array; each item needs an instruction field",
                active_language(),
            )
        if len(tasks) > _MAX_DELEGATE_TASKS:
            return [], pick_localized(
                f"单次委派任务数超上限({len(tasks)}>{_MAX_DELEGATE_TASKS}),请拆分多轮委派",
                f"Too many tasks in one delegation ({len(tasks)}>{_MAX_DELEGATE_TASKS}); "
                "split them into several rounds",
                active_language(),
            )
        validated: List[WorkerTask] = []
        for i, item in enumerate(tasks):
            if not isinstance(item, dict):
                return [], pick_localized(
                    f"第{i + 1}项任务必须为对象(含instruction字段)",
                    f"Task #{i + 1} must be an object with an instruction field",
                    active_language(),
                )
            instruction = str(item.get("instruction", "") or "").strip()
            if not instruction:
                return [], pick_localized(
                    f"第{i + 1}项任务缺少instruction(Worker要执行的完整任务指令)",
                    f"Task #{i + 1} is missing instruction "
                    "(the full self-contained task for the Worker)",
                    active_language(),
                )
            role = str(item.get("role", "") or "").strip() or None
            validated.append(WorkerTask(instruction=instruction, role=role))
        return validated, None

    async def _delegate_one(
            self, task: WorkerTask, child_budgets: Optional[Dict[str, int]] = None,
            target_bot: str = "", local_bot_id: str = "",
    ) -> Dict[str, Any]:
        """单项Worker委派(并发限流+异常隔离,永不抛出)

        target_bot非空时改走远程Bot委派(群任务角色路由命中),否则派生本地Worker;
        local_bot_id非空时本地Worker会话绑定该群成员Bot(按成员人设执行)。
        """
        async with self._semaphore:
            try:
                if target_bot:
                    return await self._delegate_remote(task, target_bot)
                self._notify_progress(pick_localized(
                    f"Worker派生执行中: {task.instruction[:30]}",
                    f"Worker spawned and running: {task.instruction[:30]}",
                    active_language(),
                ))
                spawn_kwargs: Dict[str, Any] = {}
                if child_budgets:
                    spawn_kwargs["budgets"] = child_budgets
                if local_bot_id:
                    spawn_kwargs["bot_id"] = local_bot_id
                report = await self._spawn(
                    self._parent_session_id, self._user_id,
                    task.instruction, self._timeout_seconds,
                    self._progress_notifier, **spawn_kwargs,
                )
                if local_bot_id:
                    return dict(report, instruction=task.instruction,
                                routed_to=local_bot_id)
                return dict(report, instruction=task.instruction)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"Worker delegation raised an error (aggregated as failure): {task.instruction[:50]}, error: {e}")
                return {
                    "instruction": task.instruction,
                    "success": False,
                    "summary": pick_localized(
                        f"Worker执行异常: {e}",
                        f"Worker execution error: {e}",
                        active_language(),
                    ),
                    "files": [],
                    "session_id": "",
                    "routed_to": target_bot or local_bot_id,
                }

    async def _delegate_remote(self, task: WorkerTask, target_bot: str) -> Dict[str, Any]:
        """把子任务交给群内远程Bot执行(结果归一化为Worker报告形态)

        远端失败按该项失败聚合,不抛异常、不污染兄弟项;远程Bot不产生本地会话,
        session_id保持空,交付物由远端自述(无本地文件回流)。
        """
        self._notify_progress(pick_localized(
            f"子任务已路由至Bot[{target_bot}]: {task.instruction[:30]}",
            f"Subtask routed to Bot [{target_bot}]: {task.instruction[:30]}",
            active_language(),
        ))
        delegate = self._remote_delegate
        if delegate is None:
            return {
                "instruction": task.instruction,
                "success": False,
                "summary": pick_localized(
                    f"命中Bot[{target_bot}]但远程委派通道未就绪",
                    f"Bot [{target_bot}] was matched but the remote delegation channel is not ready",
                    active_language(),
                ),
                "files": [],
                "session_id": "",
                "routed_to": target_bot,
            }
        report = await delegate(target_bot, task.instruction)
        return dict(report, instruction=task.instruction, routed_to=target_bot)

    @tool(
        name="delegate_workers",
        description=(
            "将多个相互独立的子任务一次性并行委派给本地Worker会话执行(批量调度),"
            "每个Worker在隔离会话中独立完成子任务(独立沙箱/工具预算/事件流),"
            "完成后返回逐项结果摘要与交付物清单(已自动复制到主会话沙箱)。"
            "适用边界(重要): 仅用于可并行且单个耗时约1分钟以上的重型子任务"
            "(如深度调研/大文件生成/复杂分析)——E2E实测轻任务(简单文件写入)时"
            "Worker会话启动开销反超任务本身,简单操作请直接在当前会话执行。"
            "仅用于彼此无依赖的子任务;有依赖的任务请拆步串行执行;"
            "子任务指令必须完整自包含(Worker看不到主会话上下文)。"
        ),
        parameters={
            "tasks": {
                "type": "array",
                "description": (
                    f"委派任务列表(最多{_MAX_DELEGATE_TASKS}项), 每项为"
                    "{instruction: Worker要执行的完整任务指令(自包含,含目标/格式/交付要求),"
                    "role: 可选岗位(如 research/review),命中群内Bot时改由该Bot执行}"
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "instruction": {
                            "type": "string",
                            "description": "Worker要执行的完整任务指令(自包含)",
                        },
                        "role": {
                            "type": "string",
                            "description": "可选岗位词或Bot名称;命中群成员Bot则路由远程执行,否则本地Worker",
                        },
                    },
                },
            },
        },
        required=["tasks"],
    )
    async def delegate_workers(self, tasks: List[Dict[str, Any]]) -> ToolResult:
        """并行委派多个本地 Worker 会话

        Args:
            tasks: 委派任务列表

        Returns:
            ToolResult: 各 Worker 结果汇总
        """
        # 1.参数护栏
        validated, error_message = self._validate_tasks(tasks)
        if error_message:
            return ToolResult(success=False, message=error_message)

        # 2.分派路由: 本地群成员优先(U4),未命中再走远程群角色路由(S3),其余本地
        # (先路由再切预算: 只为本地Worker预留额度,避免远程项占用父会话预算)
        local_bot_targets = [self._route_local_bot(t) for t in validated]
        targets = [
            "" if local_bot else self._route_role(t)
            for t, local_bot in zip(validated, local_bot_targets)
        ]
        local_count = sum(
            1 for target, local_bot in zip(targets, local_bot_targets)
            if not target and not local_bot
        )

        # 3.按本次本地并行数从父会话剩余预算切分子预算(同一批Worker额度一致)
        child_budgets = self._reserve_child_budgets(local_count)

        # 4.并发限流下并行执行(Semaphore池排队,逐项异常隔离)
        results = await asyncio.gather(
            *(
                self._delegate_one(t, child_budgets, target, local_bot)
                for t, target, local_bot in zip(
                    validated, targets, local_bot_targets,
                )
            )
        )

        # 5.聚合统计(完备性红线: 部分完成≠全部完成,失败清单显式标注)
        succeeded = [r for r in results if r.get("success")]
        failed = [r for r in results if not r.get("success")]
        if not succeeded:
            summary = pick_localized(
                f"Worker委派全部失败({len(failed)}/{len(results)}),详见逐项结果",
                f"All Worker delegations failed ({len(failed)}/{len(results)}); see each item.",
                active_language(),
            )
        elif failed:
            summary = pick_localized(
                f"Worker委派部分完成: 成功{len(succeeded)}/{len(results)}, "
                f"失败项指令: {[r['instruction'][:30] for r in failed]}"
                "(结果中已标注,不可声明全部完成)",
                f"Worker delegation partially completed: {len(succeeded)}/{len(results)} "
                f"succeeded; failed instructions: {[r['instruction'][:30] for r in failed]} "
                f"(marked in the result; do not claim full completion)",
                active_language(),
            )
        else:
            summary = pick_localized(
                f"Worker委派全部成功({len(succeeded)}/{len(results)})",
                f"All Worker delegations succeeded ({len(succeeded)}/{len(results)}).",
                active_language(),
            )

        return ToolResult(
            success=bool(succeeded),
            message=summary,
            data={
                "succeeded": len(succeeded),
                "failed": len(failed),
                "results": results,
                # 子预算切分结果(空=沿用Worker默认预算),便于排障时核对额度来源
                "child_tool_budgets": child_budgets,
                # 本次命中群成员的远程Bot(空=全部本地执行),排障时区分执行位置
                "routed_bots": [target for target in targets if target],
                # U4 本次绑定执行的本地群成员Bot(空=无群成员分派)
                "routed_local_bots": [b for b in local_bot_targets if b],
            },
        )
