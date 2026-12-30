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

"""任务工厂 mixin：按会话创建 Task（意图分流、沙箱获取、Runner 装配）。"""
import logging
from app.application.agents.direct_reply.runner import DirectReplyRunner
from app.application.errors.exceptions import ModelNotConfiguredError
from app.application.memory.user.service import UserMemoryService, resolve_session_scope
from app.application.sessions.recall.service import SessionRecallService
from app.application.skills.service import SkillCatalogService
from app.core.config import get_settings
from app.core.features import (
    is_bot_runtime_enabled,
    is_credits_enabled,
    is_project_memory_enabled,
    is_turn_usage_enabled,
)
from app.core.i18n import localized
from app.domain.agents.classification.query_intent_classifier import DIRECT_REPLY_QUERY_TYPES, classify_query_with_llm
from app.domain.agents.core.llm_tier_router import resolve_fast_llm
from app.domain.agents.language import resolve_session_working_language
from app.domain.agents.personality import build_style_block
from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner
from app.domain.agents.tools.session_recall import SessionRecallTool
from app.domain.agents.tools.skill_authoring import SkillAuthoringTool
from app.domain.agents.tools.user_memory import UserMemoryTool
from app.domain.identity.models.assistant_style import normalize_assistant_style
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.task.task import Task
from app.domain.sessions.models.event import MessageEvent
from app.domain.sessions.models.session import Session, SessionStatus
from app.domain.ports.runtime.providers import (
    create_async_handle_registry,
    create_image_compressor,
    create_task_callback_manager,
    get_redis,
)
from typing import Any, Dict, Optional
from app.application.agents.runtime.shared import _merge_persona_blocks

logger = logging.getLogger(__name__)


class TaskFactoryMixin:
    """任务工厂 mixin：按会话创建 Task（意图分流、沙箱获取、Runner 装配）。"""

    async def _get_task(self, session: Session) -> Optional[Task]:
        """根据传递的任务会话获取任务实例(支持跨Worker Redis查询)"""
        # 1.从会话中取出任务id
        task_id = session.task_id
        if not task_id:
            return None

        # 2.调用任务类的get方法获取对应的任务实例(async,支持跨Worker)
        return await self._task_cls.get(task_id)

    async def _create_direct_reply_task(
            self, session: Session, message_event: Optional[MessageEvent], bot_profile,
            turn_model: Optional[Any] = None,
            turn_usage: Optional[Any] = None,
            credit_usage: Optional[Any] = None,
            style_block: Optional[str] = None,
    ) -> Optional[Task]:
        """按意图分流创建直答任务(无沙箱/工具)

        仅对无在途任务的会话生效(WAITING/RUNNING 需续接原任务);
        本轮显式选择技能时强制走完整 Agent 流程(直答无法消费技能指南)。

        Args:
            session: 会话对象
            message_event: 本轮用户消息事件
            bot_profile: 本轮 Bot 画像(None=普通会话)
            turn_model: 本轮模型解析结果(None=部署主模型)
            turn_usage: 本轮用量累加器(None=不计量)
            style_block: 用户回复风格块(空串=无风格, 直答行为与改动前一致)

        Returns:
            直答任务实例; 未命中直答分流时返回 None
        """
        if not (
                message_event is not None
                and bot_profile is None
                and session.status in (SessionStatus.PENDING, SessionStatus.COMPLETED)
                and not getattr(self, "_session_selected_skill_ids", {}).get(session.id)
        ):
            return None
        query_type = await classify_query_with_llm(
            message_event.message or "",
            # E1: fast→planner→main; 平台档位缺失时回落本轮模型(仅个人模型场景)
            llm=resolve_fast_llm(self._fast_llm, self._planner_llm, self._llm)
            or (turn_model.llm if turn_model is not None else None),
            has_attachments=bool(message_event.attachments),
        )
        if query_type not in DIRECT_REPLY_QUERY_TYPES:
            return None
        logger.info(
            f"session[{session.id}] intent[{query_type}],"
            f" skipping sandbox initialization, using simple-question direct reply runner"
        )
        task_runner = DirectReplyRunner(
            uow_factory=self._uow_factory,
            llm=turn_model.llm if turn_model is not None else (self._planner_llm or self._llm),
            session_id=session.id,
            turn_usage_accumulator=turn_usage,
            credit_accumulator=credit_usage,
            turn_model_meta=turn_model,
            style_block=style_block,
        )
        task = self._task_cls.create(task_runner=task_runner)
        session.task_id = task.id
        async with self._uow_factory() as uow:
            await uow.session.save(session)
        return task

    async def _consume_turn_model(self, session: Session, bot_profile) -> Optional[Any]:
        """弹出并解析本轮消息级模型选择

        Bot 会话按 G8 忽略 `model_id`（始终弹出清理登记，避免串轮）；
        模型目录开关关闭时 `_turn_model_resolver` 为 None，零行为变化。

        Args:
            session: 会话对象
            bot_profile: 本轮 Bot 画像（非空表示 Bot/群聊会话）

        Returns:
            解析结果；未选择/不可用/Bot 会话时为 None
        """
        pending = getattr(self, "_session_turn_model", None)
        if pending is None:
            return None
        model_id = pending.pop(session.id, None)
        resolver = getattr(self, "_turn_model_resolver", None)
        if bot_profile is not None or resolver is None:
            return None
        # 未显式选择时按默认顺序选取（个人默认→官方默认→首个可用官方）
        resolved = await resolver.resolve(session.user_id, model_id)
        usage_service = getattr(self, "_model_usage_service", None)
        if usage_service is not None:
            await usage_service.precheck(
                session.user_id,
                resolved.model_id,
                resolved.model_name,
                resolved.scope,
                resolved.daily_request_limit,
                resolved.daily_token_limit,
            )
        return resolved

    def _build_turn_usage_accumulator(
            self, session: Session, turn_model: Optional[Any],
    ) -> Optional[Any]:
        """为本轮构建用量累加器

        Args:
            session: 会话对象
            turn_model: 本轮模型解析结果

        Returns:
            用量累加器；未选模型或开关关闭时为 None
        """
        usage_service = getattr(self, "_model_usage_service", None)
        if turn_model is None or usage_service is None:
            return None
        from app.application.app_config.usage.turn_usage_accumulator import (
            TurnUsageAccumulator,
        )

        return TurnUsageAccumulator(
            usage_service, session.user_id, turn_model, session.id,
        )

    def _build_credit_accumulator(
            self, session: Session, turn_model: Optional[Any], feature: str = "chat",
    ) -> Optional[Any]:
        """为本轮构建积分用量累加器

        Args:
            session: 会话对象
            turn_model: 本轮模型解析结果（可空）
            feature: 功能场景标识（chat/agent，用于功能倍率）

        Returns:
            积分/用量累加器；积分与每轮统计开关均关闭或未注入服务时为 None
        """
        if not is_credits_enabled() and not is_turn_usage_enabled():
            return None
        credit_service = getattr(self, "_credit_service", None)
        if credit_service is None or not session.user_id:
            return None
        from app.application.agents.task.credit_accumulator import (
            CreditUsageAccumulator,
        )

        model_id = str(getattr(turn_model, "model_id", "") or "") if turn_model else ""
        multiplier = getattr(turn_model, "credit_multiplier", None) if turn_model else None
        cached_weight = (
            getattr(turn_model, "cached_token_weight", None) if turn_model else None
        )
        return CreditUsageAccumulator(
            credit_service, session.user_id, session.id,
            model_id=model_id, feature=feature, model_multiplier=multiplier,
            cached_token_weight=cached_weight,
        )

    async def _acquire_session_sandbox(self, session: Session) -> Sandbox:
        """获取会话可用沙箱并完成健康校验

        有 sandbox_id 时优先唤醒复用(失败则销毁重建); 需要新建时优先预热池,
        降级为即时创建; 非预热池沙箱最多重建两次以确保 Supervisor 就绪。

        Args:
            session: 会话对象

        Returns:
            已就绪的沙箱实例

        Raises:
            Exception: 三次健康校验均失败时向上抛出, 由后台任务入口收敛会话状态
        """
        # 1.尝试获取并唤醒已有沙箱
        sandbox = None
        sandbox_id = session.sandbox_id
        if sandbox_id:
            sandbox = await self._sandbox_cls.get(sandbox_id)
            if sandbox:
                # 尝试唤醒(若沙箱处于paused休眠状态,unpause恢复)
                if await sandbox.wake():
                    # 复用即刷新TTL(而非直接取消): 既避免复用沙箱在使用中被
                    # 后台TTL休眠/销毁,也保证即使本轮异常退出没有重新登记,
                    # 队列中仍有一条兜底记录,容器不会永久泄漏
                    await self.refresh_sandbox_ttl(session.id)
                    logger.info(f"session[{session.id}] sandbox[{sandbox_id}] reused successfully (waking/running)")
                else:
                    # 唤醒失败(容器不存在或Supervisor无响应)→ 销毁残留容器,清除sandbox_id,走创建路径
                    logger.warning(f"session[{session.id}] sandbox[{sandbox_id}] wake failed, will rebuild environment")
                    await sandbox.destroy()  # 清理可能残留的不可用容器(容器存在但Supervisor已死)
                    sandbox = None
                    session.sandbox_id = None

        # 2.沙箱不存在则创建: 优先预热池,降级为即时创建
        if not sandbox:
            if self._sandbox_pool:
                sandbox, health_checked = await self._sandbox_pool.acquire()
            else:
                sandbox = await self._sandbox_cls.create()
                health_checked = False
            session.sandbox_id = sandbox.id
            async with self._uow_factory() as uow:
                await uow.session.save(session)
        else:
            # 唤醒的沙箱未经过入池校验
            health_checked = False

        # 3.健康校验: 确保沙箱Supervisor就绪后再交付给AgentTaskRunner
        # 预热池入池前已完成ensure_sandbox校验(health_checked=True),
        # 直接跳过重试循环,节省2~10s指数退避重试时间。
        # 仅对即时创建/唤醒复用的沙箱(health_checked=False)执行完整重试校验。
        # 预热池沙箱入池后到acquire间隔极短,崩溃概率极低;
        # 即便崩溃,_create_task后续get_browser会抛异常,_create_and_invoke_task_background
        # 的except会触发_safe_complete_session,用户可重试。
        if not health_checked:
            for health_attempt in range(3):  # 0=首次, 1=第一次重建, 2=第二次重建
                try:
                    await sandbox.ensure_sandbox()
                    break
                except Exception as e:
                    if health_attempt < 2:
                        logger.warning(
                            f"session[{session.id}] sandbox[{sandbox.id}] health check failed (attempt {health_attempt + 1}), will destroy and rebuild: {e}"
                        )
                        await sandbox.destroy()
                        # 重建时直接创建,绕过预热池(池中可能仍有同类故障沙箱)
                        sandbox = await self._sandbox_cls.create()
                        session.sandbox_id = sandbox.id
                        async with self._uow_factory() as uow:
                            await uow.session.save(session)
                    else:
                        logger.error(
                            f"session[{session.id}] sandbox[{sandbox.id}] attempt {health_attempt + 1} rebuild, health check still failed: {e}"
                        )
                        raise
        else:
            logger.debug(f"session[{session.id}] sandbox[{sandbox.id}] passed pre-pool health check, skipping ensure_sandbox")
        return sandbox

    async def _load_user_style_block(
            self, session: Session, message_event: Optional[MessageEvent],
    ) -> str:
        """读取本用户的回复风格块（设置-个性化）

        默认设置（默认语气 + 无人设）返回空串，使提示词与改动前逐字一致；
        读取失败仅告警并跳过注入，不阻断任务创建。

        Args:
            session: 会话对象
            message_event: 本轮用户消息事件

        Returns:
            ``<thxbro_style>`` 块；无风格或读取失败时为空串
        """
        if not session.user_id:
            return ""
        try:
            async with self._uow_factory() as uow:
                user = await uow.user.get_by_id(session.user_id)
            if user is None:
                return ""
            style = normalize_assistant_style(user.assistant_style)
            language = await resolve_session_working_language(
                self._uow_factory, session.id,
                message_event.message if message_event is not None else None,
            )
            return build_style_block(style, language)
        except Exception as e:
            logger.warning(
                f"session[{session.id}] assistant style loading failed (skipped): {e}"
            )
            return ""

    async def _create_task(self, session: Session, message_event: Optional[MessageEvent] = None) -> Task:
        """根据传递的会话创建一个新任务

        意图分流(在获取沙箱之前):
        - 闲聊/简单问答 → DirectReplyRunner(无沙箱/工具,单次LLM直答)
        - 其余 → AgentTaskRunner(创建沙箱并进入规划-执行-汇总流程)

        沙箱获取策略(按优先级):
        1. 唤醒已有沙箱(休眠状态→unpause,0.5s恢复)
        2. 从预热池获取(0ms领取,池自动补充)
        3. 即时创建(降级路径,2~5s冷启动)
        """
        # U2 Bot 运行时画像: 只按会话固定版本解析(None=普通会话,以下逻辑零变化)
        bot_profile = await self._resolve_bot_profile(session)
        # 设置-个性化: 本用户回复风格块(默认设置返回空串, 注入顺序在 Bot 人设之后)
        style_block = await self._load_user_style_block(session, message_event)
        # 消息级模型选择: 普通会话按 model_id 解析; Bot 会话按 G8 忽略(始终弹出防串轮)
        turn_model = await self._consume_turn_model(session, bot_profile)
        # 无部署模型且本轮未解析出模型(如未配置任何官方/个人模型)时显式拒绝,
        # 不再在装配入口抛错, 由聊天管线以 46001 错误事件返回
        if turn_model is None and self._llm is None:
            raise ModelNotConfiguredError(localized(
                "No model is configured. Please add one in Settings - Custom Models."
            ))
        turn_llm = turn_model.llm if turn_model is not None else None
        # 平台轻量/部署档位缺失时(如仅配置个人模型), 浏览器摘要与检索重排回落本轮模型
        fallback_llm = turn_llm or self._llm
        # 积分额度预检（位于模型解析之后以识别免费模型；开关默认关闭）
        if message_event is not None and session.user_id:
            credit_service = getattr(self, "_credit_service", None)
            if credit_service is not None:
                await credit_service.precheck(
                    session.user_id,
                    model_id=str(getattr(turn_model, "model_id", "") or "") if turn_model else "",
                    model_multiplier=(
                        getattr(turn_model, "credit_multiplier", None)
                        if turn_model is not None else None
                    ),
                )
        turn_usage = self._build_turn_usage_accumulator(session, turn_model)
        credit_usage = self._build_credit_accumulator(session, turn_model, "chat")
        # 0.意图分流: 闲聊/简单问答走无沙箱直答, 其余进入完整 Agent 流程
        direct_task = await self._create_direct_reply_task(
            session, message_event, bot_profile, turn_model, turn_usage, credit_usage,
            style_block=style_block,
        )
        if direct_task is not None:
            return direct_task
        agent_credit_usage = self._build_credit_accumulator(session, turn_model, "agent")

        # 1~3.获取并校验沙箱(唤醒复用 → 预热池 → 即时创建)
        sandbox = await self._acquire_session_sandbox(session)

        # 4.从沙箱中获取浏览器实例(注入LLM: 文本LLM用于摘要,多模态LLM用于visual_click视觉兜底)
        multimodal_llm = self._multimodal_llm
        if (
                multimodal_llm is None
                and turn_llm is not None
                and getattr(turn_model, "supports_vision", False)
        ):
            # 无官方视觉档位时, 本轮个人模型具备视觉能力则用于visual_click兜底
            multimodal_llm = turn_llm
        browser = await sandbox.get_browser(llm=fallback_llm, multimodal_llm=multimodal_llm)
        if not browser:
            logger.error(f"get sandbox[{sandbox.id}] browser instance failed")
            raise RuntimeError(f"获取沙箱[{sandbox.id}]中的浏览器实例失败")

        # 5.创建AgentTaskRunner
        # 创建会话级 TaskCallbackManager(基于 Redis Stream),
        # 用于 shell_execute(async_mode=true) 异步任务回调通知
        callback_manager = create_task_callback_manager()
        # MCP/A2A按用户权限过滤: 从DB加载配置,系统MCP全量+已授权平台MCP
        # 管理员/超管: 全量; 普通用户: 系统MCP + 已授权平台MCP
        # DB不可用时降级使用self._mcp_config(配置文件兜底)
        user_mcp_config, user_a2a_config = await self._build_user_tool_config(session.user_id)
        # 知识库工具按需注入: 用户无启用库/服务异常时为None(工具与提示词零注入)
        knowledge_tool = await self._build_user_knowledge_tool(session.user_id, session.kb_ids)
        # 文件库工具按需注入: 开关关闭/存储不可用时为None(工具列表零变化)
        drive_tool = await self._build_user_drive_tool(session.user_id, session.id)
        # C3检索语义化组件: 三线检索工具共用(LLM轻量重排+扩展词组)
        retrieval_reranker, expansion_groups = self._build_retrieval_semantics(
            fallback_llm=fallback_llm,
        )
        # 跨会话召回工具(L3): 检索范围恒为该用户属主历史会话(隔离红线)
        session_recall_tool = SessionRecallTool(
            recall_service=SessionRecallService(uow_factory=self._uow_factory),
            user_id=session.user_id,
            current_session_id=session.id,
            reranker=retrieval_reranker,
            expansion_groups=expansion_groups,
        )
        # 本地节点Shell工具(轨道二最小切片): 用户桌面连接器在线时注入,
        # 使会话具备"在用户本机执行"能力; 离线时None(工具列表零变化)
        local_shell_tool = await self._build_local_shell_tool(
            session.user_id, session.id,
            await self.load_local_prefs(session.id),
            client_origin=self._session_client_origin.get(session.id) or "web",
        )
        # S4本机任务路由: 定时任务声明local_node时提示词按目标环境强化(离线时降级说明)
        prefer_local = await self._resolve_prefer_local(session)
        # 用户长期记忆工具(L2/M1): 会话级实例绑定用户属主,
        # 提供memory_save/memory_search与冻结快照注入;
        # 分域优先级: Bot角色域(isolated) > 项目域(project) > 用户域(shared);
        # P1-1项目级记忆开关关闭时彻底忽略project_id(等价现状)
        # U2 Bot 版本覆盖: 记忆域/迭代上限由版本配置决定(未配置项保持部署值)
        session_agent_config = self._agent_config_for_session(session.id)
        if bot_profile is not None:
            session_agent_config = bot_profile.apply_agent_config(session_agent_config)
        memory_scope, memory_bot_id, memory_project_id = resolve_session_scope(
            session_agent_config.memory_scope,
            session_agent_config.bot_id,
            session.project_id,
            is_project_memory_enabled(),
        )
        user_memory_tool = UserMemoryTool(
            memory_service=UserMemoryService(uow_factory=self._uow_factory),
            user_id=session.user_id,
            current_session_id=session.id,
            reranker=retrieval_reranker,
            expansion_groups=expansion_groups,
            memory_scope=memory_scope,
            bot_id=memory_bot_id,
            project_id=memory_project_id,
        )
        # 技能沉淀工具: 会话级实例, 提供 skill_save 与索引注入;
        # 指南加载经 SkillTool 同名优先(get_skill_guide 统一入口)
        skill_authoring_service = SkillCatalogService(
            uow_factory=self._uow_factory,
            skill_service=self._skill_service,
        )
        skill_authoring_tool = SkillAuthoringTool(
            skill_service=skill_authoring_service,
            user_id=session.user_id,
            current_session_id=session.id,
        )
        _session_user_id = session.user_id

        async def _skill_guide_provider(skill_name: str):
            """个人技能指南加载(SkillTool同名优先; 内部异常降级None)"""
            return await skill_authoring_service.get_skill_guide(_session_user_id, skill_name)
        # 本轮 / 选择的技能(服务端二次校验权限/状态/版本后仅注入本轮上下文)
        # U2 Bot 版本绑定技能: 每轮作为默认选择注入(用户显式选择优先)
        if (
                bot_profile is not None
                and bot_profile.skill_ids
                and not getattr(self, "_session_selected_skill_ids", {}).get(session.id)
        ):
            self._session_selected_skill_ids[session.id] = list(bot_profile.skill_ids)
        selected_skills = await self._load_selected_skills(session)
        # B模式集成: 传递 session.user_id 和 user_api_key_provider,
        # 使MCPTool按(用户,服务)注入个人MCP密钥鉴权头

        # U4 群聊: 协调者分派路由与群成员提示块(仅群会话;开关关闭时零影响)
        group_mode = (
            getattr(session, "bot_mode", None) == "group"
            and is_bot_runtime_enabled()
        )
        group_members = []
        group_router = None
        group_persona_block = None
        member_versions: Dict[str, str] = {}
        if group_mode:
            from app.application.bots.group.service import (
                build_group_bot_router,
                build_group_persona_block,
                load_group_member_views,
            )

            try:
                group_members = await load_group_member_views(self._uow_factory, session.id)
            except Exception as exc:
                logger.warning(f"group chat[{session.id}] member loading failed (running as normal session): {exc}")
                group_members = []
            if group_members:
                member_versions = {
                    member.bot_id: member.bot_version_id
                    for member in group_members
                    if member.bot_version_id
                }
                coordinator_view = next(
                    (m for m in group_members if m.role == "coordinator"),
                    group_members[0],
                )
                group_persona_block = build_group_persona_block(
                    group_members, coordinator_view,
                )
                group_router = build_group_bot_router(
                    group_members, session.bot_id or "",
                )

        # S1 Coordinator-Worker: Worker委派工具(并发上限>0时启用;spawn闭包
        # 惰性解析WorkerSessionService单例,防构建期循环依赖,对齐E3回流惯例)
        # S1子预算: 父会话预算追踪器在Flow构造后才存在,用holder延迟绑定
        budget_holder: Dict[str, Any] = {"tracker": None}
        # U4: 群聊轮次需要按成员分派,并发上限缺省为 0 时给群聊一个安全默认值
        worker_concurrency = self._agent_config.worker_max_concurrency
        if group_mode and worker_concurrency <= 0:
            worker_concurrency = 4
        # U4: 成员消息事件需要父任务输出流(任务创建后回填,闭包延迟读取)
        task_holder: Dict[str, Any] = {"task": None}
        worker_delegate_tool = None
        if worker_concurrency > 0:
            from app.domain.agents.tools.worker_delegate import WorkerDelegateTool

            async def _spawn_worker(
                    parent_session_id, user_id, instruction, timeout_s, progress,
                    budgets=None, bot_id=None,
            ):
                """Worker派生闭包(服务不可用时按失败聚合,不阻断主会话)

                budgets: S1子预算(来自父会话剩余额度切分,None=Worker用默认预算)
                bot_id: U4 群成员 Bot(绑定到 Worker 会话,执行期按成员人设运行)
                """
                report = None
                try:
                    service = await self._worker_session_service_provider()
                    report = await service.spawn_worker(
                        parent_session_id, user_id, instruction, timeout_s, progress,
                        parent_sandbox=sandbox, child_budgets=budgets,
                        bot_id=bot_id,
                        bot_version_id=member_versions.get(bot_id) if bot_id else None,
                    )
                    return report
                except Exception as e:
                    logger.warning(f"Worker derived service unavailable (aggregated as failure): {e}")
                    report = {
                        "success": False, "summary": f"Worker派生服务不可用: {e}",
                        "files": [], "session_id": "",
                    }
                    return report
                finally:
                    # U4: 群成员结果回流到群消息流(成功/失败都可见,失败带原因)
                    if group_mode and bot_id and report is not None:
                        await self._emit_group_member_event(
                            parent_session_id, bot_id, report, task_holder,
                        )

            worker_delegate_tool = WorkerDelegateTool(
                spawn=_spawn_worker,
                parent_session_id=session.id,
                user_id=session.user_id or "",
                max_concurrency=worker_concurrency,
                timeout_seconds=self._agent_config.worker_timeout_seconds,
                # S1子预算: 从父会话剩余额度切分,防N个Worker各拿满额度
                budget_provider=lambda: budget_holder.get("tracker"),
                budget_share_ratio=self._agent_config.worker_budget_share_ratio,
                bot_router=group_router,
            )

        async def _dispatch_async_completion(task_id: str, payload: dict) -> None:
            """E3进程内完成回流派发(闭包注入Runner,工具后台任务完成时调用)

            动态解析SessionWakeService单例(惰性,避免构建期循环依赖),唤醒
            处理以后台任务执行——本闭包立即返回,不阻塞工具finally清理;
            单例解析失败仅告警(等待方仍有task_wait阻塞兜底语义)。
            """
            try:
                from app.application.sessions.wake.service import spawn_wake_task

                wake_service = await self._session_wake_service_provider()
                spawn_wake_task(wake_service.on_async_task_completed(task_id, payload))
            except Exception as e:
                logger.warning(
                    f"async task[{task_id}] in-process return dispatch failed (waiter has task_wait fallback): {e}"
                )

        # U2 Bot 模型覆盖: 仅当版本显式配置模型时派生(构造失败降级部署LLM)
        bot_llm = self._build_bot_llm(bot_profile) if bot_profile is not None else None
        # U6 上下文连续性:
        # - 私有记忆按 bot:{bot_id}:{agent} 分域；群成员 Worker 以父群会话为记忆锚点，
        #   同一成员跨多次委派复用同一份私有工作记忆（Worker 会话不复制记忆）；
        # - 共享事实只来自会话事件流投影，写入系统提示词，不落任何记忆。
        runtime_uow_factory = self._uow_factory
        if bot_profile is not None:
            from app.application.bots.runtime.service import (
                bot_scoped_uow_factory,
            )

            memory_anchor = await self._resolve_memory_anchor(session)
            # U4 群聊归属: 落库事件同样打上应答 Bot 身份，避免刷新后归属丢失
            runtime_uow_factory = bot_scoped_uow_factory(
                self._uow_factory, bot_profile.bot_id, memory_anchor,
                identity=self._session_bot_identity.get(session.id),
            )
        shared_context_block = self._session_shared_context.get(session.id) or ""
        if group_mode and not shared_context_block:
            from app.application.bots.group.service import (
                load_group_shared_context,
            )

            shared_context_block = await load_group_shared_context(
                self._uow_factory, session.id,
            )
        # U7 Bot 预算：开关默认 off；Bot 版本 budget 覆盖全局默认。
        # 追踪器绑定当前会话（成员子任务在自身 Worker 会话上独立计量，
        # 沿用 U4/U6 归属边界）；Redis 仅用于会话累计软阈值，取不到时降级。
        bot_budget = None
        if bot_profile is not None:
            from app.domain.bots.policy.budget import build_bot_budget_tracker

            try:
                budget_redis = get_redis().client
            except Exception:
                budget_redis = None
            bot_budget = build_bot_budget_tracker(
                bot_profile, session.id, get_settings(), budget_redis,
            )
        # 图片压缩能力由组合根提供; 未注册时降级为None(不阻断任务创建)
        try:
            image_compressor = create_image_compressor()
        except Exception as exc:
            logger.warning(f"image compressor assembly failed (degraded, disabled): {exc}")
            image_compressor = None
        task_runner = AgentTaskRunner(
            uow_factory=runtime_uow_factory,
            llm=bot_llm or fallback_llm,
            planner_llm=bot_llm or self._planner_llm,  # PlanAgent轻量化: 规划Agent专用LLM(可选,G6 恒为部署级)
            fast_llm=self._fast_llm,  # E1快慢分级: 轻量任务快档LLM(可选,任务分类优先)
            agent_config=session_agent_config,  # S1子预算: 派生会话按登记覆盖工具预算
            mcp_config=user_mcp_config,
            a2a_config=user_a2a_config,
            session_id=session.id,
            file_storage=self._file_storage,
            json_parser=self._json_parser,
            browser=browser,
            search_engine=self._search_engine,
            content_fetcher=self._content_fetcher,
            search_cache=self._search_cache,
            deep_research_config=self._deep_research_config,
            sandbox=sandbox,
            skill_service=self._skill_service,
            token_counter=turn_model.token_counter if turn_model is not None else self._token_counter,
            context_window=turn_model.context_window if turn_model is not None else self._context_window,
            turn_usage_accumulator=turn_usage,
            credit_accumulator=agent_credit_usage,
            turn_model_meta=turn_model,
            tool_cache=self._tool_cache,  # 工具结果缓存(可选)
            tool_execution_config=self._tool_execution_config,  # 工具并行执行配置(可选)
            idempotent_registry=self._idempotent_registry,  # 幂等工具调用去重注册表(可选)
            callback_manager=callback_manager,  # 异步任务回调管理器
            async_handle_registry_factory=create_async_handle_registry,  # E3句柄注册表(组合根构建)
            image_compressor=image_compressor,  # 图片压缩能力(组合根构建)
            async_completion_notifier=_dispatch_async_completion,  # E3进程内完成回流派发(asyncio降级/MCP后台路径)
            file_presentation=self._file_presentation,  # 文件展示策略服务(集中化交付物过滤+校验)
            prompt_cache=self._prompt_cache,  # 会话级提示词缓存(MCP/A2A/Skills持久化)
            user_id=session.user_id,  # B模式: 用户ID(按(用户,服务)注入个人MCP Key)
            user_api_key_provider=self._user_api_key_provider,  # B模式: 用户个人MCP Key获取函数
            service_token_provider=self._service_token_provider,  # 服务级令牌: service_account策略MCP凭证获取函数
            file_sync_worker=self._file_sync_worker,  # P1文件异步同步: 后台Worker(可选)
            stop_checker=self._is_stop_requested,  # 跨副本停止感知: runner节流检查停止标记
            knowledge_tool=knowledge_tool,  # 知识库工具(可选,用户无启用库时为None)
            drive_tool=drive_tool,  # 文件库工具(可选,开关关闭时为None)
            session_recall_tool=session_recall_tool,  # 跨会话召回工具(L3,会话级实例)
            local_shell_tool=local_shell_tool,  # 本地节点Shell工具(可选,节点离线时为None)
            prefer_local=prefer_local,  # S4: 本机任务会话提示词按目标环境强化
            # BJ: 会话来源透传——桌面来源+连接器离线时注入降级提示(防云端替代)
            client_origin=self._session_client_origin.get(session.id) or "web",
            user_memory_tool=user_memory_tool,  # 用户长期记忆工具(L2记忆闭环)
            skill_authoring_tool=skill_authoring_tool,  # 技能沉淀工具
            skill_guide_provider=_skill_guide_provider,  # 个人技能指南加载(同名优先)
            selected_skills=selected_skills,  # 本轮显式选择技能(/ 调用)
            worker_delegate_tool=worker_delegate_tool,  # S1 Worker委派工具(None时关闭零行为变化)
            # U2 Bot 运行时: 固定人设块 + 工具策略(None时提示词/工具列表零变化)
            # U4 群聊: 追加协调者成员清单与分派约束(仅群会话)
            # 设置-个性化: 用户风格块最后合并(优先级低于 Bot 人设, 空串时零变化)
            bot_persona=_merge_persona_blocks(
                _merge_persona_blocks(
                    _merge_persona_blocks(
                        bot_profile.persona_block() if bot_profile is not None else None,
                        group_persona_block,
                    ),
                    shared_context_block,
                ),
                style_block,
            ),
            bot_tool_policy=bot_profile.tool_policy if bot_profile is not None else None,
            bot_budget=bot_budget,  # U7 Bot token/成本预算(None时零行为变化)
            bot_approval=(
                bot_profile.config.approval if bot_profile is not None else None
            ),  # U7 Bot 审批策略(未命中灰度时不生效)
        )
        # 父会话预算追踪器已随Flow构造完成,绑定供Worker委派时切分子预算
        budget_holder["tracker"] = task_runner.budget_tracker

        # 6.创建任务Task并更新会话中的信息
        task = self._task_cls.create(task_runner=task_runner)
        # U4: 回填任务,供成员结果回流写入同一输出流(群聊轮次)
        task_holder["task"] = task
        session.task_id = task.id
        async with self._uow_factory() as uow:
            await uow.session.save(session)

        return task
