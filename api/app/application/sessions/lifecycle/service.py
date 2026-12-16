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

"""会话应用服务

提供会话增删改查、列表与详情、会话文件与 Shell 输出读取、状态收敛等用例。
"""
import logging
from typing import List, Callable, Type, Optional

from app.application.errors.exceptions import BadRequestError, NotFoundError, ServerRequestsError, TooManyRequestsError
from app.core.features import is_queued_execution_enabled
from app.domain.files.services.presentation import FilePresentationService
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.app_config.models.app_config import FilePresentationConfig
from app.domain.files.models.file import File
from app.domain.sessions.models.session import FileReadResponse, Session, ShellReadResponse
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.ports.runtime.providers import get_session_list_cache
from app.core.config import get_settings
from app.core.i18n import localized

logger = logging.getLogger(__name__)


class SessionService:
    """会话服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            sandbox_cls: Type[Sandbox],
            file_presentation_config: FilePresentationConfig = None,
    ) -> None:
        """构造函数，完成会话服务初始化

        Args:
            uow_factory: 工作单元工厂
            sandbox_cls: 沙箱类型(用于级联销毁)
            file_presentation_config: 文件展示策略配置(外置),None时使用默认配置
        """
        self._uow_factory = uow_factory
        # 不再持有共享UoW实例: 并发请求会相互覆盖db_session导致事务丢失
        # (与agent_service.py保持一致,每次操作通过uow_factory创建独立实例)
        self._sandbox_cls = sandbox_cls
        # 文件展示策略服务(抽离): 通过组合持有,委托文件展示相关逻辑
        # 注入config保证策略可运维调整,默认配置保证老调用方无需传参
        self._file_presentation = FilePresentationService(config=file_presentation_config)

    async def create_session(
            self, user_id: str = None, automation_task_id: str = None,
            automation_task_type: str = None, parent_session_id: str = None,
            bot_id: str = None, bot_version_id: str = None,
            bot_mode: str = None, origin: str = "user",
            title: str = "新对话",
    ) -> Session:
        """创建一个空白的新任务会话

        Args:
            user_id: 用户id(预留用户关联)
            automation_task_id: 自动化任务id(非空时标识该会话由定时/模板任务触发,
                                前端据此在会话列表中合并展示并添加任务标记)
                                注意: 与运行时Agent task_id分离, 避免被_create_task覆盖
            automation_task_type: 自动化任务类型(scheduled/template,
                                  前端据此区分展示图标与标签)
            parent_session_id: 父会话id(S1 Coordinator-Worker;非空=Worker派生会话,
                               跳过per-user配额与空会话清理,不进用户会话列表)
            bot_id: U2 Bot 会话绑定(非空时同时写入会话成员)
            bot_version_id: 会话创建时固定的 Bot 版本(后续轮次不漂移)
            bot_mode: single/group; 为空=非 Bot 会话
            origin: 会话来源(user/worker/automation/inbound)
            title: 会话标题(Bot 1v1 会话可按 Bot 名称生成)
        """
        logger.info(
            f"creating a blank new task session, user_id={user_id}, "
            f"automation_task_id={automation_task_id}, "
            f"automation_task_type={automation_task_type}, "
            f"parent_session_id={parent_session_id}"
        )
        # per-user并发会话限制(防恶意用户耗尽资源)
        # 仅对登录用户限制,自动化任务触发(无user_id或显式指定automation_task_id)不受限。
        # Worker派生会话(parent_session_id非空)不占配额。
        # COMPLETED会话不计入,用户可主动停止/删除会话释放配额。
        if user_id and not parent_session_id:
            max_active = get_settings().max_active_sessions_per_user
            async with self._uow_factory() as uow:
                active_count = await uow.session.count_active_by_user(user_id)
            if active_count >= max_active:
                logger.warning(
                    f"user[{user_id}] active session count[{active_count}] reached limit[{max_active}], creation rejected"
                )
                raise TooManyRequestsError(
                    localized("The active session limit ({max_active}) has been reached, stop or delete some sessions and try again", max_active=max_active)
                )

        session = Session(
            title=title, user_id=user_id,
            automation_task_id=automation_task_id,
            automation_task_type=automation_task_type,
            parent_session_id=parent_session_id,
            bot_id=bot_id,
            bot_version_id=bot_version_id,
            bot_mode=bot_mode,
            origin=origin,
        )
        async with self._uow_factory() as uow:
            # 清理该用户的空会话(未发消息的残留会话),防止堆积
            # 空会话产生原因: 用户创建会话后快速导航离开,初始消息未发送
            # 时间阈值保护: 仅清理2分钟前的空会话,避免误删正在投递首条消息的新建会话
            # (用户快速连续创建会话时,前一会话的首条消息可能还在异步投递中)
            # Worker派生会话不参与清理(创建即投递,且不属于用户主动导航残留)
            if user_id and not parent_session_id:
                deleted_count = await uow.session.delete_empty_sessions(user_id)
                if deleted_count > 0:
                    logger.info(f"cleaning user[{user_id}]'s {deleted_count} expired empty sessions (>120s)")
            await uow.session.save(session)
            # U2: Bot 会话同时写入成员行(1v1 单成员；U4 群聊复用同表)
            if bot_id:
                # 成员行外键依赖会话行,先 flush 再插入
                await uow.session.flush()
                await uow.bot.add_session_member(
                    session_id=session.id,
                    bot_id=bot_id,
                    bot_version_id=bot_version_id,
                    role="coordinator" if bot_mode in ("single", "group") else "member",
                    added_by=user_id,
                )
        logger.info(f"created a new task session: {session.id}")
        await self._notify_session_update(user_id)
        return session

    async def update_title(self, session_id: str, title: str) -> None:
        """更新指定会话标题(自动化任务执行时设置会话标题为任务名)

        Args:
            session_id: 会话 ID
            title: 标题
        """
        logger.info(f"updated session[{session_id}] title: {title}")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
            await uow.session.update_title(session_id, title)
        await self._notify_session_update(session.user_id if session else None)

    async def update_kb_ids(self, session_id: str, kb_ids: List[str]) -> None:
        """更新会话挂载的知识库白名单(空列表=全部启用库)

        会话级挂载: 用户可在对话中自由选择挂载哪些知识库,
        检索工具按该白名单收敛召回范围。

        Args:
            session_id: 会话 ID
            kb_ids: 知识库 ID 列表
        """
        logger.info(f"updated session[{session_id}] attached knowledge bases: {kb_ids}")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
            await uow.session.update_kb_ids(session_id, kb_ids)
        await self._notify_session_update(session.user_id if session else None)

    async def increment_unread(self, session_id: str) -> None:
        """递增指定会话未读消息数(自动化任务执行完成后提醒用户)

        Args:
            session_id: 会话 ID
        """
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
            await uow.session.increment_unread_message_count(session_id)
        await self._notify_session_update(session.user_id if session else None)

    async def get_worker_sessions(self, parent_session_id: str) -> List[Session]:
        """获取父会话的全部Worker派生会话(S1,创建时间正序)

        供会话详情Worker进度面板聚合;调用方(路由层)负责父会话归属校验。

        Args:
            parent_session_id: 父会话 ID
        """
        async with self._uow_factory() as uow:
            return await uow.session.get_workers_by_parent(parent_session_id)

    async def get_all_sessions(self, user_id: str = None) -> List[Session]:
        """获取任务会话列表(支持按用户过滤)

        性能优化:
        - user_id非空时走DB级过滤(get_all_by_user,命中user_id索引),
          避免get_all加载全量会话再Python过滤的多用户性能问题
        - T1.2缓存优先: 命中Redis缓存(30s TTL, 变更点DEL失效)直接返回,
          未命中经singleflight锁防击穿后查库重建;
          Redis异常自动降级直查DB, 不影响可用性

        Args:
            user_id: 用户 ID
        """
        # 无user_id(管理/调试场景)不缓存: 全量查询本身非高频路径
        if not user_id:
            async with self._uow_factory() as uow:
                return await uow.session.get_all()

        cache = get_session_list_cache()
        cached = await cache.get(user_id)
        if cached is not None:
            return cached

        # singleflight: 同用户并发未命中仅一个查库重建, 其余等待后重读缓存
        try:
            async with cache.rebuild_lock(user_id):
                # 双检: 等锁期间可能已被首个请求重建
                cached = await cache.get(user_id)
                if cached is not None:
                    return cached
                async with self._uow_factory() as uow:
                    sessions = await uow.session.get_all_by_user(user_id)
                await cache.set(user_id, sessions)
                return sessions
        finally:
            # 释放后清理无争用锁, 避免按用户维度无限增长
            cache.drop_lock(user_id)

    async def clear_unread_message_count(self, session_id: str) -> None:
        """清空指定会话未读消息数

        Args:
            session_id: 会话 ID
        """
        logger.info(f"clearing session[{session_id}] unread message count")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
            await uow.session.update_unread_message_count(session_id, 0)
        await self._notify_session_update(session.user_id if session else None)

    async def delete_session(self, session_id: str) -> None:
        """根据传递的会话id删除任务会话

        资源清理策略(级联销毁兜底):
        1. 先查询会话获取sandbox_id(用于级联销毁)
        2. 删除DB记录
        3. 删除DB成功后,主动销毁沙箱(作为TTL取消后的兜底,
           避免会话已删除但沙箱仍残留导致资源泄漏)
        4. 沙箱销毁失败不阻断主流程(仅记录警告,沙箱有独立TTL自动清理)

        Args:
            session_id: 会话 ID
        """
        # 1.先检查会话是否存在并取出sandbox_id(用于级联销毁)
        logger.info(f"deleting session, session id: {session_id}")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if not session:
            logger.error(f"session[{session_id}] not found, deletion failed")
            raise NotFoundError(localized("Session [{session_id}] not found, deletion failed", session_id=session_id))

        # 2pre. 队列表无外键约束, 删除会话时先取消其未开始的排队行,
        # 避免残留行继续占用 queue_max_per_user/max_total 配额直到重试耗尽
        if is_queued_execution_enabled():
            try:
                async with self._uow_factory() as uow:
                    canceled = await uow.session_queue.cancel_session(session_id)
                if canceled:
                    logger.info(f"deleting session[{session_id}] cancelled {canceled} queued messages")
            except Exception as exc:
                logger.warning(f"deleting session[{session_id}] when cancelling queued messages failed (non-blocking deletion): {exc}")

        # 2.根据传递的会话id删除会话(DB操作)
        async with self._uow_factory() as uow:
            await uow.session.delete_by_id(session_id)
        logger.info(f"deleting session[{session_id}] succeeded")

        # 删除后通知前端刷新会话列表(在级联销毁之前,确保通知不被沙箱销毁异常阻断)
        await self._notify_session_update(session.user_id)

        # 3.级联销毁沙箱(兜底): 会话已从DB删除,沙箱不应再残留
        #    此处与agent_service.cancel_sandbox_ttl配合:
        #    - cancel_sandbox_ttl取消延迟销毁任务
        #    - 这里立即主动销毁沙箱,确保资源释放
        sandbox_id = session.sandbox_id
        if sandbox_id:
            try:
                sandbox = await self._sandbox_cls.get(sandbox_id)
                if sandbox:
                    await sandbox.destroy()
                    logger.info(f"session[{session_id}] sandbox[{sandbox_id}] cascaded destroyed")
            except Exception as e:
                # 沙箱销毁失败不阻断删除流程(沙箱有独立TTL兜底自动清理)
                logger.warning(f"session[{session_id}] sandbox[{sandbox_id}] cascaded destroy failed (non-blocking): {e}")

    async def delete_sessions_by_automation_task_id(
            self, automation_task_id: str, user_id: str,
    ) -> tuple:
        """根据自动化任务id批量删除关联会话

        用于会话列表中定时任务合并条目的删除: 一次删除该任务下的所有会话。
        资源清理策略与delete_session一致(级联销毁沙箱兜底)。

        Args:
            automation_task_id: 自动化任务id
            user_id: 当前用户id(归属校验)

        Returns:
            (session_ids, sandbox_ids): 已删除的会话id列表与沙箱id列表,
            供路由层调用agent_service.cancel_sandbox_ttl/remove_session_lock

        Raises:
            NotFoundError: 该任务下无关联会话
            BadRequestError: 会话不属于当前用户(无权删除)
        """
        logger.info(f"batch deleting automation task[{automation_task_id}]'s associated sessions")

        # 1.查询关联会话(轻量查询,不含events/files大字段)
        async with self._uow_factory() as uow:
            sessions = await uow.session.get_by_automation_task_id(automation_task_id)

        if not sessions:
            logger.warning(f"automation task[{automation_task_id}] no associated sessions")
            raise NotFoundError(localized("Automation task [{automation_task_id}] has no associated session", automation_task_id=automation_task_id))

        # 2.归属校验: 任一会话不属于当前用户则拒绝(安全防线)
        for s in sessions:
            if s.user_id and s.user_id != user_id:
                raise BadRequestError("You cannot delete sessions of this task")

        # 3.收集会话id与沙箱id(用于路由层资源清理)
        session_ids = [s.id for s in sessions]
        sandbox_ids = [s.sandbox_id for s in sessions if s.sandbox_id]

        # 3pre. 队列表无外键, 批量删除前先取消这些会话的未开始排队行, 避免残留占配额
        if is_queued_execution_enabled():
            try:
                canceled = 0
                async with self._uow_factory() as uow:
                    for sid in session_ids:
                        canceled += await uow.session_queue.cancel_session(sid)
                if canceled:
                    logger.info(f"batch deleting automation task[{automation_task_id}] cancelled {canceled} queued messages")
            except Exception as exc:
                logger.warning(f"failed to cancel queued messages during batch deletion (non-blocking deletion): {exc}")

        # 4.批量删除DB记录
        async with self._uow_factory() as uow:
            deleted_count = await uow.session.delete_by_automation_task_id(automation_task_id)
        logger.info(f"batch deleting automation task[{automation_task_id}] sessions: {deleted_count}")

        # 批量删除后通知所有受影响用户刷新会话列表
        affected_user_ids = set(s.user_id for s in sessions if s.user_id)
        for uid in affected_user_ids:
            await self._notify_session_update(uid)

        # 5.级联销毁沙箱(兜底, 失败不阻断)
        for sandbox_id in sandbox_ids:
            try:
                sandbox = await self._sandbox_cls.get(sandbox_id)
                if sandbox:
                    await sandbox.destroy()
                    logger.info(f"sandbox[{sandbox_id}] cascaded destroyed")
            except Exception as e:
                logger.warning(f"sandbox[{sandbox_id}] cascaded destroy failed (non-blocking): {e}")

        return session_ids, sandbox_ids

    async def get_session(self, session_id: str) -> Session:
        """获取指定会话详情信息

        Args:
            session_id: 会话 ID
        """
        async with self._uow_factory() as uow:
            return await uow.session.get_by_id(session_id)

    async def get_session_files(self, session_id: str) -> List[File]:
        """根据传递的会话id获取指定会话的文件列表信息

        文件展示策略委托给FilePresentationService执行(抽离):
        - 交付文件优先: 最终答案消息attachments中的文件排在前面
        - 全量文件展示: 非交付文件也展示(排在后面),确保用户看到所有文件
        - 空文件过滤: SYNCED状态且size为0的文件不返回(写入失败或空文件)
        - PENDING文件保留: 尚未同步完成的文件保留(可能size暂为0)
        - 版本共存展示: 同filepath跨轮同名交付物多版本并存,旧版本带(vN)后缀
          (生产85d3d265: 第二轮修正后的同名报告不再覆盖第一轮附件)
        - 优先级排序: 每组内按文件类型重要性排序(xlsx>png>txt>py>log)

        Args:
            session_id: 会话 ID
        """
        logger.info(f"get specified session[{session_id}] file list info")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if not session:
            raise RuntimeError(f"当前会话不存在[{session_id}], 请核实后重试")

        # 委托FilePresentationService执行版本标记+过滤+分组+排序
        all_files = self._file_presentation.mark_file_versions(
            self._file_presentation.filter_empty_files(list(session.files))
        )
        return self._file_presentation.present_files(session, all_files)

    async def read_file(self, session_id: str, filepath: str) -> FileReadResponse:
        """根据传递的信息查看会话中指定文件的内容

        Args:
            session_id: 会话 ID
            filepath: 文件路径
        """
        # 1.检查会话是否存在
        logger.info(f"get session[{session_id}] file content, file path: {filepath}")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if not session:
            raise RuntimeError(f"当前会话不存在[{session_id}], 请核实后重试")

        # 2.根据沙箱id获取沙箱并判断是否存在
        if not session.sandbox_id:
            raise NotFoundError("The current session has no sandbox environment")
        sandbox = await self._sandbox_cls.get(session.sandbox_id)
        if not sandbox:
            raise NotFoundError("The current session sandbox does not exist or has been destroyed")

        # 3.调用沙箱读取文件内容
        result = await sandbox.read_file(filepath)
        if result.success:
            return FileReadResponse(**result.data)

        raise ServerRequestsError(result.message)

    async def read_shell_output(self, session_id: str, shell_session_id: str) -> ShellReadResponse:
        """根据传递的任务会话id+Shell会话id获取Shell执行结果

        Args:
            session_id: 会话 ID
            shell_session_id: Shell 会话 ID
        """
        # 1.检查会话是否存在
        logger.info(f"get session[{session_id}] shell output, shell id: {shell_session_id}")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if not session:
            raise RuntimeError(f"当前会话不存在[{session_id}], 请核实后重试")

        # 2.根据沙箱id获取沙箱并判断是否存在
        if not session.sandbox_id:
            raise NotFoundError("The current session has no sandbox environment")
        sandbox = await self._sandbox_cls.get(session.sandbox_id)
        if not sandbox:
            raise NotFoundError("The current session sandbox does not exist or has been destroyed")

        # 3.调用沙箱查看shell内容
        result = await sandbox.read_shell_output(session_id=shell_session_id, console=True)
        if result.success:
            return ShellReadResponse(**result.data)

        raise ServerRequestsError(result.message)

    async def get_vnc_url(self, session_id: str) -> str:
        """获取指定会话的vnc链接

        Args:
            session_id: 会话 ID
        """
        # 1.检查会话是否存在
        logger.info(f"get session[{session_id}]'s VNC link")
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if not session:
            raise RuntimeError(f"当前会话不存在[{session_id}], 请核实后重试")

        # 2.根据沙箱id获取沙箱并判断是否存在
        if not session.sandbox_id:
            raise NotFoundError("The current session has no sandbox environment")
        sandbox = await self._sandbox_cls.get(session.sandbox_id)
        if not sandbox:
            raise NotFoundError("The current session sandbox does not exist or has been destroyed")

        return sandbox.vnc_url

    async def _notify_session_update(self, user_id: Optional[str]) -> None:
        """会话变更后通知前端SSE列表刷新(委托统一入口,见notify_session_list_updated)"""
        from app.domain.ports.runtime.providers import notify_session_list_updated
        await notify_session_list_updated(user_id)