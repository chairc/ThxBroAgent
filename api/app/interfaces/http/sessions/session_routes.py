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

"""会话路由 - CRUD(创建/列表/详情/删除/停止/未读清除/列表SSE)

路由拆分: 原397行session_routes.py按职责拆分为5个子路由文件:
- session_routes.py(本文件): 会话CRUD与列表SSE
- chat_routes.py: 聊天SSE流
- session_file_routes.py: 会话文件读取
- session_shell_routes.py: Shell输出读取
- session_vnc_routes.py: VNC WebSocket代理

所有子路由共享prefix="/sessions"与tags=["会话模块"],
通过routes.py统一注册到主APIRouter。
"""
import asyncio
import logging
import re
from typing import Optional, Dict, List, AsyncGenerator

from pydantic import BaseModel, Field

from fastapi import APIRouter, Depends
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.application.errors.exceptions import ModelNotConfiguredError, NotFoundError
from app.application.agents.service import AgentService
from app.application.sessions.lifecycle.service import SessionService
from app.domain.sessions.projections.replay_view_builder import ReplayView, build_replay_view
from app.core.security import get_current_user_id
from app.domain.sessions.models.session import Session
from app.bootstrap.wiring.resources import (
    get_redis,
    get_session_pubsub_pool,
    is_multiplex_enabled,
)
from app.core.i18n import localize_message, localized
from app.core.metrics import sse_connected, sse_disconnected
from app.interfaces.http.dependencies import get_request_locale
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.sessions.event import EventMapper
from app.interfaces.schemas.sessions.session import (
    CreateSessionResponse,
    BatchDeleteSessionsRequest,
    BatchDeleteSessionsResponse,
    UpdateSessionTitleRequest,
    UpdateSessionKnowledgeRequest,
    ForkSessionRequest,
    ForkSessionResponse,
    ListSessionResponse,
    ListSessionItem,
    ListWorkerSessionsResponse,
    WorkerSessionItem,
    GetSessionResponse,
)
from app.bootstrap.wiring.agents import get_agent_service
from app.bootstrap.wiring.sessions import get_session_service, get_session_fork_service

from app.interfaces.http.sessions._session_common import (
    SSE_HEARTBEAT_INTERVAL,
    _validate_session_ownership,
    session_stream_fallback_interval,
    session_stream_polling_interval,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["会话模块"])


async def _get_optional_agent_service() -> Optional[AgentService]:
    """获取AgentService, 未配置可用模型时返回None

    查看/删除会话等非对话操作不依赖模型配置, 仅对话本身需要AgentService。

    Returns:
        AgentService实例, 未配置可用模型时为None
    """
    try:
        return await get_agent_service()
    except ModelNotConfiguredError:
        return None


def _build_session_signature(sessions: List[Session]) -> str:
    """构建会话列表内容签名,任一会话任一字段变化签名即变化

    签名字段: session_id + title + automation_task_id + automation_task_type
              + project_id + latest_message_at + status + unread_count
    """
    return "|".join(
        f"{s.id}:{s.title}:{s.automation_task_id or ''}:{s.automation_task_type or ''}:"
        f"{s.project_id or ''}:"
        f"{s.latest_message_at.isoformat() if s.latest_message_at else ''}:"
        f"{s.status}:{s.unread_message_count}"
        for s in sessions
    )


def _build_session_items(sessions: List[Session]) -> List[ListSessionItem]:
    """将会话领域对象列表转换为SSE响应数据项列表

    latest_message_at 经 as_utc 补UTC标识: 前端按此字段做绝对时刻比较排序,
    缺时区标识会被按浏览器本地时区解析而错位(详见 as_utc 文档)。
    """
    return [
        ListSessionItem(
            session_id=session.id,
            title=session.title,
            automation_task_id=session.automation_task_id,
            automation_task_type=session.automation_task_type,
            project_id=session.project_id,
            kb_ids=session.kb_ids,
            bot_id=session.bot_id,
            bot_mode=session.bot_mode,
            origin=session.origin,
            latest_message=session.latest_message,
            latest_message_at=as_utc(session.latest_message_at),
            status=session.status,
            unread_message_count=session.unread_message_count,
        )
        for session in sessions
    ]


@router.post(
    path="",
    response_model=Response[CreateSessionResponse],
    summary="创建新任务会话",
    description="创建一个空白的新任务会话",
)
async def create_session(
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[CreateSessionResponse]:
    """创建会话

    Args:
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    session = await session_service.create_session(user_id=current_user_id)
    return Response.success(
        msg="创建任务会话成功",
        data=CreateSessionResponse(session_id=session.id)
    )


@router.post(
    path="/stream",
    summary="流式获取所有会话基础信息列表",
    description="基于Redis Pub/Sub事件驱动推送,兜底轮询补偿消息丢失",
)
async def stream_sessions(
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> EventSourceResponse:
    """流式返回会话列表

    Args:
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    async def event_generator() -> AsyncGenerator[ServerSentEvent, None]:
        """事件生成器
        """
        last_signature = None  # 基于会话列表内容的签名,用于变更检测

        async def fetch_and_emit() -> Optional[ServerSentEvent]:
            """查询会话列表,签名变化时返回SSE事件,无变化返回None"""
            nonlocal last_signature
            try:
                sessions = await session_service.get_all_sessions(user_id=current_user_id)
            except Exception as e:
                logger.warning(f"Session list query failed, retrying in {session_stream_fallback_interval()}s: {str(e)}")
                return None

            current_signature = _build_session_signature(sessions)
            if current_signature == last_signature:
                return None  # 签名未变化,不推送

            last_signature = current_signature
            return ServerSentEvent(
                event="sessions",
                data=ListSessionResponse(
                    sessions=_build_session_items(sessions)
                ).model_dump_json(),
            )

        # 1.首次全量推送(客户端连上立即拿到当前列表)
        initial_event = await fetch_and_emit()
        if initial_event:
            yield initial_event

        # 2.优先多路复用订阅(T1.1): 进程级单连接psubscribe分发,连接数与用户数解耦;
        #    开关关闭/池重连窗口/注册异常时回退旧直连pubsub路径
        multiplex_queue = None
        if is_multiplex_enabled():
            pool = get_session_pubsub_pool()
            if pool.accepting:
                try:
                    multiplex_queue = await pool.subscribe(current_user_id)
                except Exception as e:
                    logger.warning(f"Multiplex subscription registration failed, falling back to direct connection: {e}")

        if multiplex_queue is not None:
            fallback_interval = session_stream_fallback_interval()
            try:
                # 3.事件驱动循环: 分发队列触发查询 + 周期兜底(超时触发)
                while True:
                    try:
                        await asyncio.wait_for(
                            multiplex_queue.get(), timeout=fallback_interval,
                        )
                    except asyncio.TimeoutError:
                        pass  # 无消息超时: 触发一次兜底查询(签名去重,无变化不推送)
                    event = await fetch_and_emit()
                    if event:
                        yield event
            finally:
                await pool.unsubscribe(current_user_id, multiplex_queue)
            return

        # 4.直连降级路径(旧实现保留): 每用户独立pubsub订阅
        channel = f"session_updates:{current_user_id}"
        pubsub = None
        try:
            redis_client = get_redis()
            pubsub = redis_client.client.pubsub()
            await pubsub.subscribe(channel)
            logger.info(f"SSE session list subscribed to channel [{channel}], entering event-driven mode")

            # 5.事件驱动循环: Pub/Sub消息触发查询 + 兜底轮询(超时触发)
            while True:
                try:
                    # get_message带timeout: 有消息时立即返回(毫秒级), 无消息时等待timeout秒
                    # 两者均触发一次DB查询(签名去重,无变化不推送)
                    # redis-py async: 用户指定timeout时,超时返回None而非抛异常
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True,
                        timeout=session_stream_fallback_interval(),
                    )
                    if msg:
                        logger.debug(f"SSE session list received Pub/Sub message: {msg.get('type')}")
                except asyncio.CancelledError:
                    # SSE客户端断开等场景,向上传播取消信号
                    raise
                except Exception as e:
                    # 真实异常(连接断开等): 短暂等待后重试,避免紧密循环
                    logger.warning(f"Pub/Sub receive error, retrying in {session_stream_fallback_interval()}s: {e}")
                    await asyncio.sleep(session_stream_fallback_interval())

                event = await fetch_and_emit()
                if event:
                    yield event

        except Exception as e:
            # Pub/Sub订阅失败: 降级为纯轮询模式(保证SSE可用性)
            logger.error(f"SSE Pub/Sub subscription failed, falling back to polling-only mode: {e}")
            while True:
                event = await fetch_and_emit()
                if event:
                    yield event
                await asyncio.sleep(session_stream_polling_interval())
        finally:
            # 清理Pub/Sub连接(客户端断开时触发)
            if pubsub:
                try:
                    await pubsub.unsubscribe(channel)
                    await pubsub.aclose()
                except Exception:
                    pass

    async def _tracked_stream():
        # T4.1: SSE活跃连接数采集(generator生命周期即连接生命周期)
        sse_connected("list")
        try:
            async for event in event_generator():
                yield event
        finally:
            sse_disconnected("list")

    return EventSourceResponse(_tracked_stream(), ping=SSE_HEARTBEAT_INTERVAL)


@router.get(
    path="",
    response_model=Response[ListSessionResponse],
    summary="获取会话列表基础信息",
    description="获取当前用户所有任务会话基础信息列表",
)
async def get_all_sessions(
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[ListSessionResponse]:
    """获取all 会话

    Args:
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    sessions = await session_service.get_all_sessions(user_id=current_user_id)
    return Response.success(
        msg="获取任务会话列表成功",
        data=ListSessionResponse(sessions=_build_session_items(sessions))
    )


@router.get(
    path="/{session_id}/workers",
    response_model=Response[ListWorkerSessionsResponse],
    summary="获取会话的Worker派生会话列表",
    description="S1 Coordinator-Worker: 按父会话聚合其全部Worker派生会话"
                "(独立事件流/沙箱/预算的并行子任务执行单元),供会话详情"
                "Worker进度面板展示",
)
async def get_session_workers(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[ListWorkerSessionsResponse]:
    # 属主校验(父会话);Worker子会话天然同属主(派生时继承user_id)
    """获取会话 Worker

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(
        session_service, session_id, current_user_id,
        allow_cross_user_read=True,
    )
    workers = await session_service.get_worker_sessions(session_id)
    return Response.success(
        msg="获取Worker派生会话列表成功",
        data=ListWorkerSessionsResponse(workers=[
            WorkerSessionItem(
                session_id=w.id,
                title=w.title,
                status=w.status,
                latest_message=w.latest_message or "",
                latest_message_at=w.latest_message_at,
                created_at=w.created_at,
            )
            for w in workers
        ])
    )


@router.post(
    path="/{session_id}/update-title",
    response_model=Response[Optional[Dict]],
    summary="修改指定任务会话标题",
    description="根据传递的会话id修改其标题(用户在会话详情或任务列表中重命名)",
)
async def update_session_title(
        session_id: str,
        body: UpdateSessionTitleRequest,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[Optional[Dict]]:
    """更新会话标题

    Args:
        session_id: 会话 ID
        body: 请求体
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(session_service, session_id, current_user_id)
    await session_service.update_title(session_id, body.title)
    return Response.success(msg="修改会话标题成功")


@router.post(
    path="/{session_id}/knowledge",
    response_model=Response[Optional[Dict]],
    summary="设置会话挂载的知识库",
    description="设置该会话可检索的知识库白名单(传空列表=全部启用库), 检索工具按此收敛召回范围。",
)
async def update_session_knowledge(
        session_id: str,
        body: UpdateSessionKnowledgeRequest,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[Optional[Dict]]:
    """更新会话知识

    Args:
        session_id: 会话 ID
        body: 请求体
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(session_service, session_id, current_user_id)
    await session_service.update_kb_ids(session_id, body.kb_ids)
    return Response.success(msg="设置会话知识库成功")


@router.post(
    path="/{session_id}/fork",
    response_model=Response[ForkSessionResponse],
    summary="从指定事件锚点分叉会话",
    description="S2轨迹回放与分叉: 复制锚点事件之前的事件前缀生成新会话"
                "(锚点及其后丢弃),支持失败会话从跑偏步骤重跑与A/B同起点"
                "对比;分叉会话为普通用户会话(进列表/占配额),可选携带"
                "resume_message立即后台续跑",
)
async def fork_session(
        session_id: str,
        body: ForkSessionRequest,
        current_user_id: str = Depends(get_current_user_id),
        fork_service=Depends(get_session_fork_service),
) -> Response[ForkSessionResponse]:
    # 属主校验在服务层统一处理(源会话不存在/非属主均404防枚举)
    """派生会话

    Args:
        session_id: 会话 ID
        body: 请求体
        current_user_id: 当前用户 ID
        fork_service: 派生服务
    """
    forked = await fork_service.fork_session(
        user_id=current_user_id,
        source_session_id=session_id,
        before_event_id=body.before_event_id,
        title=body.title,
        resume_message=body.resume_message,
    )
    return Response.success(
        msg="会话分叉成功",
        data=ForkSessionResponse(session_id=forked.id),
    )


@router.post(
    path="/{session_id}/clear-unread-message-count",
    response_model=Response[Optional[Dict]],
    summary="清除指定任务会话未读消息数",
    description="清除指定任务会话未读消息数",
)
async def clear_unread_message_count(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[Optional[Dict]]:
    """清理未读消息统计

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(session_service, session_id, current_user_id)
    await session_service.clear_unread_message_count(session_id)
    return Response.success(msg="清除未读消息数成功")


@router.post(
    path="/{session_id}/delete",
    response_model=Response[Optional[Dict]],
    summary="删除指定任务会话",
    description="根据传递的会话id删除指定任务会话",
)
async def delete_session(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[Optional[Dict]]:
    # 1.校验会话归属(失败则直接抛出403/404，无需清理)
    """删除会话

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(session_service, session_id, current_user_id)

    # 2.删除会话(DB操作)，资源清理放入finally确保异常时仍能释放
    try:
        await session_service.delete_session(session_id)
    finally:
        # 无论DB删除是否成功，都需取消沙箱TTL(避免对已删除会话执行延迟销毁)
        # 并移除会话锁(避免锁字典无限增长导致同会话无法再次发起)
        # 沙箱本身的销毁由SessionService.delete_session内级联触发(兜底)
        agent_service = await _get_optional_agent_service()
        if agent_service is not None:
            await agent_service.cancel_sandbox_ttl(session_id)
            await agent_service.remove_session_lock(session_id)

    return Response.success(msg="删除任务会话成功")


@router.post(
    path="/batch-delete",
    response_model=Response[BatchDeleteSessionsResponse],
    summary="批量删除自动化任务关联会话",
    description="根据自动化任务id批量删除该任务下的所有关联会话(定时任务合并条目删除)",
)
async def batch_delete_sessions(
        request: BatchDeleteSessionsRequest,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[BatchDeleteSessionsResponse]:
    # 1.批量删除DB记录(服务层内含归属校验+级联销毁沙箱兜底)
    """批量删除会话

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    session_ids, _ = await session_service.delete_sessions_by_automation_task_id(
        automation_task_id=request.automation_task_id,
        user_id=current_user_id,
    )

    # 2.资源清理: 取消沙箱TTL + 移除会话锁(与单条删除一致; 未配置模型时跳过)
    agent_service = await _get_optional_agent_service()
    if agent_service is not None:
        for sid in session_ids:
            await agent_service.cancel_sandbox_ttl(sid)
            await agent_service.remove_session_lock(sid)

    return Response.success(
        msg="批量删除任务会话成功",
        data=BatchDeleteSessionsResponse(deleted_count=len(session_ids)),
    )


@router.get(
    path="/local-node",
    summary="查询当前用户本地节点状态(会话工作空间/权限选择数据源)",
)
async def get_local_node(
        current_user_id: str = Depends(get_current_user_id),
) -> Response[dict]:
    """返回在线节点元数据(在线状态/授权目录), 供会话输入框的
    工作空间与默认权限下拉(W2)渲染; 无在线节点时online=false。

    注意: 必须注册在GET /{session_id}之前, 否则被路径参数吞掉。

    Args:
        current_user_id: 当前用户 ID
    """
    from app.bootstrap.wiring.resources import get_local_node_bridge

    try:
        node = await get_local_node_bridge().get_online_node(current_user_id)
    except Exception:
        node = None
    if not node:
        return Response.success(data={"online": False, "authorized_dirs": []})
    # 兼容";"(节点注册join)与","双分隔符(AA修正: 多目录曾被解析为单项)
    dirs = [d.strip() for d in re.split(r"[,;]", str(node.get("authorized_dirs", ""))) if d.strip()]
    return Response.success(data={
        "online": True,
        "node_id": node.get("node_id", ""),
        "hostname": node.get("hostname", ""),
        "authorized_dirs": dirs,
        # 面板审批模式(AA): 会话UI按其禁用宽于面板的权限选项(节点侧兜底裁决)
        "node_approval_mode": node.get("approval_mode", ""),
    })


class LocalNodeDirRequest(BaseModel):
    """会话目录授权请求体(AE): 工作空间选定未授权目录时请求节点面板确认"""
    dir: str = Field(..., min_length=2, max_length=260, description="请求授权的目录绝对路径")
    session_id: str = Field(default="", max_length=64, description="发起会话(观测用)")


@router.post(
    path="/local-node/request-dir",
    summary="请求本地节点授权新目录(AE: 面板确认后加入授权并热更新)",
)
async def request_local_node_dir(
        payload: LocalNodeDirRequest,
        current_user_id: str = Depends(get_current_user_id),
        locale: str = Depends(get_request_locale),
) -> Response[dict]:
    """转发目录授权请求到用户在线节点(kind=request_dirs帧):

    节点面板弹确认卡——用户"允许"后经S3 set_dirs热更新正式授权并刷新
    本端点元数据; 未授权/拒绝/离线的目录永不生效(只收紧红线不破)。
    必须注册在GET /{session_id}之前(同local-node)。

    Args:
        payload: 载荷数据
        current_user_id: 当前用户 ID
        locale: 请求语言
    """
    from app.bootstrap.wiring.resources import get_local_node_bridge

    bridge = get_local_node_bridge()
    dir_path = payload.dir.strip().rstrip("\\/").replace("/", "\\")
    # 仅接受Windows绝对盘符路径(AE最小面: 当前节点形态为Windows)
    if not re.fullmatch(r"[A-Za-z]:\\.{1,248}", dir_path):
        return Response.fail(
            code=400,
            msg=localize_message("Invalid directory path (a Windows absolute path is required, e.g. D:\\WorkDocs)", locale),
        )
    try:
        node = await bridge.get_online_node(current_user_id)
    except Exception:
        node = None
    if not node:
        return Response.success(data={
            "requested": False,
            "reason": localize_message(localized("The local node is offline"), locale),
        })
    # 去抖: 同目录60秒内不重复弹确认卡(面板体验)
    dedup_key = f"app:dirreq:{current_user_id}:{dir_path.lower()}"
    if not await get_redis().client.set(dedup_key, "1", nx=True, ex=60):
        return Response.success(data={
            "requested": False,
            "reason": localize_message(
                localized("Request sent; confirm it in the panel"), locale,
            ),
        })
    await bridge.publish_request_dirs(node["node_id"], dir_path, payload.session_id)
    return Response.success(data={"requested": True})


@router.get(
    path="/{session_id}",
    response_model=Response[GetSessionResponse],
    summary="获取指定会话详情信息",
    description="根据传递的会话id获取该会话的对话详情",
)
async def get_session(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[GetSessionResponse]:
    # 超管与平台管理员跨用户只读放行(用户管理→查看会话详情场景)
    """获取会话

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(
        session_service, session_id, current_user_id,
        allow_cross_user_read=True,
    )
    session = await session_service.get_session(session_id)
    if not session:
        raise NotFoundError("The session does not exist, please verify and try again")

    # 会话级本地作用域(W2, Redis权威源): 前端回填会话UI, 消除localStorage
    # 丢失后作用域静默扩大; 读取降级(load内建)不阻断详情主流程;
    # 未配置可用模型时AgentService不可用, 视为无本地作用域, 仍允许查看会话详情
    agent_service = await _get_optional_agent_service()
    local_prefs = await agent_service.load_local_prefs(session_id) if agent_service is not None else None

    # 时区显式化(会话状态行时长计算修复): 容器时钟为UTC且Session模型存naive时间,
    # 直接序列化无时区后缀会被前端Date.parse按浏览器本地时区解析→执行时长恒差8小时
    # (会话ca3d079d根因)。统一补UTC标识,前端解析为绝对时间。
    return Response.success(
        msg="获取会话详情成功",
        data=GetSessionResponse(
            session_id=session.id,
            title=session.title,
            status=session.status,
            events=EventMapper.events_to_sse_events(session.events),
            kb_ids=session.kb_ids,
            sandbox_id=session.sandbox_id,
            local_approval_mode=(local_prefs or {}).get("mode") or None,
            local_workspace_dirs=(local_prefs or {}).get("dirs") or None,
            bot_id=session.bot_id,
            bot_version_id=session.bot_version_id,
            bot_mode=session.bot_mode,
            origin=session.origin,
            created_at=as_utc(session.created_at),
            updated_at=as_utc(session.updated_at),
        )
    )


@router.get(
    path="/{session_id}/replay-view",
    response_model=Response[ReplayView],
    summary="获取会话复盘聚合视图",
    description="S2轨迹回放与分叉: 将事件流聚合为'轮次→步骤→工具调用'的复盘结构"
                "(每轮耗时/计划快照/步骤状态/工具链/最终回复),服务Watchdog介入"
                "事后审计与失败步骤快速定位;grouped_events与total_events恒等"
                "(完整率100%,心跳/思考以聚合计数收纳)",
)
async def get_session_replay_view(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[ReplayView]:
    # 超管与平台管理员跨用户只读放行(用户管理→复盘审计场景,对齐详情端点)
    """获取会话重放查看

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(
        session_service, session_id, current_user_id,
        allow_cross_user_read=True,
    )
    session = await session_service.get_session(session_id)
    if not session:
        raise NotFoundError("The session does not exist, please verify and try again")
    return Response.success(
        msg="获取复盘聚合视图成功",
        data=build_replay_view(session.events),
    )


@router.post(
    path="/{session_id}/stop",
    response_model=Response[Optional[Dict]],
    summary="停止指定任务会话",
    description="根据传递的指定会话id停止对应任务会话",
)
async def stop_session(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
        agent_service: AgentService = Depends(get_agent_service),
) -> Response[Optional[Dict]]:
    """停止会话

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
        agent_service: 智能体服务
    """
    await _validate_session_ownership(session_service, session_id, current_user_id)
    await agent_service.stop_session(session_id)
    return Response.success(msg="停止任务会话成功")