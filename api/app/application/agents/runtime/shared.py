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

"""Agent 运行时共享层：常量、模块级工具函数与会话级运行时状态。

集中会话锁、跨实例停止标记、任务创建标记、本地节点作用域等
多 mixin 共用的状态读写，避免各模块重复实现同类逻辑。"""
import asyncio
import json
import logging
from app.core.config import get_settings
from app.core.timeutil import utc_now
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


# 沙箱空闲销毁TTL默认值(秒): 会话结束后沙箱保留时长,超时自动销毁释放资源。
# 实际运行时从Settings.sandbox_idle_ttl_seconds读取(支持.env/环境变量覆盖)。
# TTL内续接会话可复用沙箱(_cancel_sandbox_ttl取消延迟销毁任务)。
# 默认2小时(7200秒);此常量仅作为文档性默认值,实例属性self._sandbox_idle_ttl_seconds为实际值。
SANDBOX_IDLE_TTL_SECONDS = 7200  # 2小时

# S1子预算登记上限: Worker终态会主动清理,此上限仅兜底异常路径残留,防内存无界增长
_MAX_SESSION_BUDGET_OVERRIDES = 500

# SSE断连恢复配置
_MAX_REPLAY_COUNT = 50  # 单次补发断连事件上限，避免大量事件阻塞SSE
_FALLBACK_REPLAY_COUNT = 10  # last_event_id未找到时的回退补发数
_BROWSER_CLEANUP_TIMEOUT = 5.0  # 停止会话时浏览器清理超时(秒)

# 输出流读取阻塞时长(毫秒)：有限阻塞确保及时检测后台任务失败，
# 避免block_ms=0(无限阻塞)导致Redis XREAD挂起至socket_timeout(30s)
OUTPUT_STREAM_BLOCK_MS = 5000

# 任务无事件超时(秒)(T0.4配置化:从Settings派生,支持.env的TASK_NO_EVENT_TIMEOUT_SECONDS覆盖)
# 连续N秒无事件产出则认为任务卡死(沙箱supervisor不可达/LLM无响应等),
# 发送ErrorEvent通知前端并取消卡死任务,避免用户长时间无反馈等待。
# 300秒=5分钟,覆盖ensure_sandbox自适应重试的极端场景(40次重试+指数退避,
# 高并发下supervisor服务启动可能需2~4分钟)。原值180s在并发沙箱场景下
# 会在ensure_sandbox尚未完成时误判超时,导致任务被取消。
TASK_NO_EVENT_TIMEOUT = get_settings().task_no_event_timeout_seconds

# _create_task最大允许耗时(秒)
# shield保护下_create_task可能因沙箱Supervisor启动缓慢而耗时较长(实测24秒+)。
# SSE重连请求在此期间到达时,若task_id为空且会话PENDING,说明_create_task仍在执行。
# 超过此阈值才认为_create_task失败,允许将PENDING标记为COMPLETED。
# 120秒覆盖ensure_sandbox极端重试场景(40次重试+指数退避)。
_CREATE_TASK_TIMEOUT = 120

# 用户MCP/A2A配置Redis缓存(避免每次_create_task重复查4张表)
# Key前缀与TTL常量见文件头部import(单一事实源: user_tool_config_cache);
# 变更失效: AdminService/AppConfigService的MCP/A2A/权限变更点调用
# invalidate_user_tool_config主动DEL, TTL为失效失败兜底
# 降级: Redis不可用时直接查DB,不影响功能

# 任务就绪轮询间隔(秒)
# chat()内联轮询session.task_id的间隔。原值2s平均引入1s延迟(任务创建后
# 需等到下一次轮询才能感知)。降至0.5s后平均延迟0.25s,DB查询走索引单次~1ms,负载可控。
_TASK_POLL_INTERVAL = 0.5

# 任务无事件软警告间隔(秒)
# 连续N秒无事件产出时,发送is_streaming软警告MessageEvent给用户反馈"任务执行中"。
# 连接保活由EventSourceResponse(ping=15)的SSE comment帧自动处理,无需额外心跳MessageEvent。
# 软警告消息不持久化DB(is_streaming=True),前端isHeartbeatMessage识别后自动过滤。
# 60秒=1分钟,在300秒硬超时前提供4次进度反馈(60s/120s/180s/240s)。
_TASK_SOFT_WARNING_TIMEOUT = 60

# 环境准备阶段软警告文案由 app.domain.agents.language.status_text 按工作语言渲染
# (键: prepare_env / task_running)，前端 isHeartbeatMessage 以结构化 is_heartbeat 为主判据。


def _make_heartbeat_warning(message: str) -> MessageEvent:
    """构造SSE-only软警告心跳事件(is_streaming+is_heartbeat,不持久化DB)"""
    return MessageEvent(
        role="assistant", message=message, is_streaming=True, is_heartbeat=True
    )

# 跨实例停止标记Redis配置
# _stop_requested原为进程内set,Nginx ip_hash失效时跨实例不共享,导致停止标记丢失。
# 改造: 进程内set作为快路径缓存(命中即返回,避免每次查Redis); Redis作为权威源(跨实例共享)。
# 双写一致性: _add_stop_request/_remove_stop_request 同时操作set+Redis;
#             _is_stop_requested 先查set未命中再查Redis,命中回填set加速后续检查。
# TTL=300s覆盖_CREATE_TASK_TIMEOUT(120s)+余量,防止僵尸标记长期占用Redis。
# 降级: redis_lock=None(单实例部署)时退化为仅进程内set,行为等价于改造前。
_STOP_REQUESTED_KEY_PREFIX = "session_stop_requested"
_STOP_REQUESTED_TTL = 300

# 跨实例"任务创建中"标记Redis配置
# 场景: SSE重连请求在后台_create_task执行期间到达(跨副本),task_id尚未保存,
# 若无此标记,重连请求会因task=None误标会话COMPLETED并持久化DoneEvent,
# 与后台创建流程竞态(生产会话624b4eb8根因)。
# 重连请求依据此标记进入等待轮询而非立即标记COMPLETED;
# 创建流程开始时写入,finally清理,TTL兜底创建副本崩溃后的残留标记。
# 降级: redis_client=None(单实例部署)时标记不可用,回退为按本轮消息时间判定。
_TASK_CREATING_KEY_PREFIX = "task_creating"
_TASK_CREATING_TTL = _CREATE_TASK_TIMEOUT + 60

# 本轮启动失败的用户可见文案(失败细节仅记日志,避免向前端泄露内部栈信息)
_ROUND_START_ERROR_TEXT = "任务启动失败，请重试"
_ROUND_INTERRUPTED_ERROR_TEXT = "任务被中断，请重试"

# 跨副本任务可见性宽限(秒)
# SSE重连遇到"task_id已落库但Task.get()返回None"时,判死前先短周期重查:
# 覆盖invoke()状态键写入窗口与Redis瞬时抖动两类误杀场景(生产cb362859根因);
# 真死任务(执行副本崩溃,状态键未写入)最多延迟此时长后被收敛。
_TASK_VISIBILITY_GRACE = 10

# 会话级本地节点作用域(W2)Redis持久化配置
# 背景: 作用域原仅存进程内存(self._session_local_prefs), 多副本部署下
# 任务调度副本≠登记副本时作用域丢失——本地Shell工具静默退化为节点面板
# 默认行为(审批模式/工作目录双双失真)。Redis为权威层(TTL兜底清理残留),
# 进程内存为降级层(Redis异常时兜底, 兼容单实例无Redis部署)。
_LOCAL_PREFS_KEY_PREFIX = "agent:session:local_prefs"
# TTL=7天: 覆盖跨天续用会话的活跃周期(24h对隔周续用偏短, 过期回退节点默认
# 语义虽安全但作用域回填失效); 每轮消息覆盖写入天然去旧
_LOCAL_PREFS_TTL_SECONDS = 7 * 24 * 3600


def _seconds_since(dt: datetime) -> float:
    """计算距给定时间点的秒数(兼容naive与aware datetime)

    Session领域对象的created_at/latest_message_at在DB序列化时可能带/不带时区,
    统一按各自时区取当前时间做差,避免naive/aware相减抛TypeError。
    naive值按仓库约定的UTC基准(utc_now)取当前时间, 不能跟随进程本地时区。
    """
    now = datetime.now(dt.tzinfo) if dt.tzinfo else utc_now()
    return (now - dt).total_seconds()


def _merge_persona_blocks(base: Optional[str], extra: Optional[str]) -> Optional[str]:
    """拼接人设块（U4 群聊协调者说明追加在 Bot 人设之后，空值不产生多余分隔）"""
    blocks = [block for block in (base, extra) if block]
    return "\n\n".join(blocks) if blocks else None


class RuntimeStateMixin:
    """Agent 运行时共享层：常量、模块级工具函数与会话级运行时状态。"""

    async def _get_session_lock(self, session_id: str) -> asyncio.Lock:
        """获取会话级别的异步锁，防止同一会话并发chat请求

        双重检查锁优化:
        - 快路径: 无锁检查字典，命中则直接返回(避免高并发下频繁争用_locks_guard)
        - 慢路径: 未命中时进入_locks_guard临界区，再次检查后创建
        确保并发场景下同一session_id拿到同一个Lock实例，互斥生效

        当redis_lock可用时,此方法仅作为进程内兜底(redis_lock已提供跨进程互斥)
        """
        # 1.快路径: 无锁检查(命中即可返回，避免锁争用开销)
        lock = self._session_locks.get(session_id)
        if lock is not None:
            return lock

        # 2.慢路径: 进入临界区再次检查(防止竞态: A和B同时通过快路径检查)
        async with self._locks_guard:
            lock = self._session_locks.get(session_id)
            if lock is None:
                lock = asyncio.Lock()
                self._session_locks[session_id] = lock
                logger.debug(f"session[{session_id}] created new session lock instance")
            return lock

    async def _try_lock_session(self, session_id: str) -> bool:
        """尝试获取会话锁(非阻塞),成功返回True,失败返回False

        Redis分布式锁优先(多进程互斥), asyncio.Lock兜底(单进程)
        """
        if self._redis_lock:
            return await self._redis_lock.acquire(session_id)
        # asyncio.Lock兜底
        lock = await self._get_session_lock(session_id)
        if lock.locked():
            return False
        await lock.acquire()
        return True

    async def _unlock_session(self, session_id: str) -> None:
        """释放会话锁"""
        if self._redis_lock:
            await self._redis_lock.release(session_id)
        else:
            lock = self._session_locks.get(session_id)
            if lock and lock.locked():
                lock.release()

    async def _lock_session_blocking(self, session_id: str, timeout: float = 30.0) -> bool:
        """阻塞式获取会话锁(等待当前操作完成),用于stop_session等需要互斥的场景

        Redis分布式锁使用acquire_with_wait轮询等待(最多timeout秒);
        本地锁遵守相同等待期限
        Returns: True=获取成功, False=等待超时
        """
        if self._redis_lock:
            return await self._redis_lock.acquire_with_wait(session_id, timeout=timeout)
        lock = await self._get_session_lock(session_id)
        try:
            async with asyncio.timeout(timeout):
                await lock.acquire()
        except TimeoutError:
            return False
        return True

    async def remove_session_lock(self, session_id: str) -> None:
        """移除会话锁（删除会话时调用，防止锁字典无限增长）

        redis_lock为DEL(key)异步操作; asyncio.Lock为同步pop

        Args:
            session_id: 会话 ID
        """
        if self._redis_lock:
            await self._redis_lock.release(session_id)
        self._session_locks.pop(session_id, None)

    def _make_stop_request_key(self, session_id: str) -> str:
        """构建跨实例停止标记的Redis key

        key格式 session_stop_requested:{session_id},与_LOCK_KEY_PREFIX命名风格一致
        """
        return f"{_STOP_REQUESTED_KEY_PREFIX}:{session_id}"

    async def _is_stop_requested(self, session_id: str) -> bool:
        """检查会话是否被请求停止

        双层检查保证跨实例一致性 + 进程内快路径性能
        - 快路径: 进程内set命中直接返回True(避免每次查Redis的网络往返)
        - 慢路径: set未命中时查Redis(其它实例设置的停止标记),命中则回填set加速后续检查
        - 降级: redis_client=None(单实例部署)时仅查set
        - 容错: Redis异常时返回False(不阻断_create_task,任务仍可启动,最坏情况任务运行至自然结束)
        - 锁丢失(P1-4加固态): 续期确认丢失且重抢失败时复用本链路中止本轮,
          防止同会话在另一副本上并发双跑
        """
        # 0.锁已确认丢失(P1-4加固态): 立即按停止处理, 由runner收尾
        is_lost = getattr(getattr(self, "_redis_lock", None), "is_lost", None)
        if callable(is_lost) and is_lost(session_id) is True:
            logger.warning(f"session[{session_id}] session lock lost, treating this round as stopped to prevent concurrent double-run")
            return True
        # 1.快路径: 进程内set
        if session_id in self._stop_requested:
            return True
        # 2.降级: 无Redis客户端(单实例部署),仅依赖进程内set
        if self._redis_client is None:
            return False
        # 3.慢路径: 查询Redis(跨实例停止标记)
        try:
            key = self._make_stop_request_key(session_id)
            exists = await self._redis_client.client.exists(key)
            if exists:
                # 回填进程内set,加速后续检查(同实例内_create_task可能多次检查)
                self._stop_requested.add(session_id)
                return True
            return False
        except Exception as e:
            logger.warning(f"session[{session_id}] Redis error querying stop marker, degraded to return False: {e}")
            return False

    async def _add_stop_request(self, session_id: str) -> None:
        """添加停止请求标记

        双写保证跨实例可见 + 进程内快路径
        - 进程内set: 当前实例的_create_task检查时快路径命中
        - Redis(SET EX): 其它实例的_create_task检查时可见,TTL=300s防僵尸标记
        - 降级: redis_client=None时仅写set
        - 容错: Redis异常仅记录日志,进程内set仍生效(本实例_create_task仍可被停止)
        """
        # 1.写进程内set(快路径)
        self._stop_requested.add(session_id)
        # 2.降级: 无Redis客户端,仅进程内set
        if self._redis_client is None:
            return
        # 3.写Redis(跨实例共享),带TTL防僵尸标记
        try:
            key = self._make_stop_request_key(session_id)
            await self._redis_client.client.set(key, "1", ex=_STOP_REQUESTED_TTL)
        except Exception as e:
            logger.warning(f"session[{session_id}] Redis error writing stop marker (in-process set still effective): {e}")

    async def _remove_stop_request(self, session_id: str) -> None:
        """移除停止请求标记

        双删保证两侧状态一致,避免僵尸标记导致后续_create_task误判停止
        - 进程内set: 同步discard(幂等)
        - Redis(DEL): 异步删除,跨实例可见
        - 降级: redis_client=None时仅删set
        - 容错: Redis异常仅记录日志,标记将在TTL=300s后自然过期
        """
        # 1.删进程内set(幂等,discard不存在的key不报错)
        self._stop_requested.discard(session_id)
        # 2.降级: 无Redis客户端,仅进程内set
        if self._redis_client is None:
            return
        # 3.删Redis(跨实例同步)
        try:
            key = self._make_stop_request_key(session_id)
            await self._redis_client.client.delete(key)
        except Exception as e:
            logger.warning(f"session[{session_id}] Redis error deleting stop marker (will rely on TTL={_STOP_REQUESTED_TTL}s natural expiry): {e}")

    def _make_task_creating_key(self, session_id: str) -> str:
        """构建跨实例"任务创建中"标记的Redis key"""
        return f"{_TASK_CREATING_KEY_PREFIX}:{session_id}"

    async def _mark_task_creating(self, session_id: str) -> None:
        """写入"任务创建中"标记(后台创建任务前调用,与停止标记同款容错语义)

        - Redis(SET EX): 跨副本SSE重连请求据此感知创建进行中,进入等待而非误标COMPLETED
        - 降级: redis_client=None(单实例部署)时跳过(重连回退为按本轮消息时间判定)
        - 容错: Redis异常仅记录日志不阻断创建(最坏情况重连请求误标COMPLETED,
          由_create_and_invoke_task_background既有的状态恢复补丁兜底)
        """
        if self._redis_client is None:
            return
        try:
            await self._redis_client.client.set(
                self._make_task_creating_key(session_id), "1", ex=_TASK_CREATING_TTL
            )
        except Exception as e:
            logger.warning(f"session[{session_id}] error writing task creation marker (degraded, skipped): {e}")

    async def _clear_task_creating(self, session_id: str) -> None:
        """清除"任务创建中"标记(创建流程finally调用,成功/失败/异常均清理)

        容错: Redis异常仅记录日志,TTL兜底清理防僵尸标记。
        """
        if self._redis_client is None:
            return
        try:
            await self._redis_client.client.delete(self._make_task_creating_key(session_id))
        except Exception as e:
            logger.warning(f"session[{session_id}] error clearing task creation marker (will rely on TTL={_TASK_CREATING_TTL}s natural expiry): {e}")

    async def _is_task_creating(self, session_id: str) -> bool:
        """检查会话是否正在后台创建任务(跨副本可见)

        容错: Redis异常返回False(视为未在创建),重连请求回退为按本轮消息时间判定。
        """
        if self._redis_client is None:
            return False
        try:
            exists = await self._redis_client.client.exists(self._make_task_creating_key(session_id))
            return bool(exists)
        except Exception as e:
            logger.warning(f"session[{session_id}] error querying task creation marker (treated as not creating): {e}")
            return False

    async def _has_new_round_error(self, uow, session_id: str, cursor_id: str) -> bool:
        """本轮用户消息之后是否已落库错误事件

        用于识别"后台任务尚未创建成功即失败"的场景(Bot 停用/权限撤回/启动异常):
        失败路径先持久化 ErrorEvent 再将会话置 COMPLETED,而创建标记可能在首次
        轮询前就写入并清除,不能只依赖标记生命周期。查询异常按"未失败"处理,
        由原有创建超时兜底。
        """
        try:
            events, found = await uow.session.get_events_after(
                session_id, cursor_id, limit=5, fallback_limit=0,
            )
        except Exception as e:
            logger.warning(f"session[{session_id}] error querying this round error event (treated as not failed): {e}")
            return False
        return bool(found and any(isinstance(ev, ErrorEvent) for ev in events))

    async def save_local_prefs(self, session_id: str, prefs: Optional[dict]) -> None:
        """保存/清除会话级本地节点作用域(Redis权威+内存降级双写)

        prefs为None/空表示清除(双删语义)。Redis写失败仅告警——内存层
        已生效, 单副本场景行为与旧版一致; 跨副本最终一致由下轮消息覆盖收敛。

        Args:
            session_id: 会话 ID
            prefs: 偏好设置
        """
        if prefs:
            self._session_local_prefs[session_id] = prefs
        else:
            self._session_local_prefs.pop(session_id, None)
        key = f"{_LOCAL_PREFS_KEY_PREFIX}:{session_id}"
        try:
            if self._redis_client is None:
                return
            if prefs:
                await self._redis_client.client.set(
                    key, json.dumps(prefs, ensure_ascii=False),
                    ex=_LOCAL_PREFS_TTL_SECONDS,
                )
            else:
                await self._redis_client.client.delete(key)
        except Exception as e:
            logger.warning(f"session[{session_id}] local scope Redis write degraded (in-memory layer effective): {e}")

    async def load_local_prefs(self, session_id: str) -> Optional[dict]:
        """读取会话级本地节点作用域(Redis优先, 异常回退内存降级层)

        Redis可用未命中返回None(=节点默认行为); Redis异常/无客户端时
        回退内存层(单副本自洽)。返回None与空作用域语义等同。

        Args:
            session_id: 会话 ID
        """
        key = f"{_LOCAL_PREFS_KEY_PREFIX}:{session_id}"
        try:
            if self._redis_client is not None:
                raw = await self._redis_client.client.get(key)
                if raw:
                    prefs = json.loads(raw)
                    if prefs:
                        return prefs
                    return None
                return None
        except Exception as e:
            logger.debug(f"session[{session_id}] local scope Redis read degraded (falling back to in-memory layer): {e}")
        return self._session_local_prefs.get(session_id) or None
