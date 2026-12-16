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

"""文件同步后台服务(P1/P3/P2.5, 文件交付链路优化方案.md)

四层分离中的"传输层": 与任务生命周期解耦的独立上传通道。

核心机制:
- FileSyncWorker: 每API副本一个;会话级任务派发+退避重试(1/5/15min)
- OSSCircuitBreaker: 连续失败熔断(跳过上传直接PENDING),周期探活恢复
- Reconciler: 崩溃恢复兜底,定时扫描DB中SYNCING/PENDING文件重建队列
- finalize_session: 沙箱销毁守卫,销毁前最后一轮强制同步,残余标LOST

设计约束:
- File记录(session.files JSONB)是唯一事实源,内存队列仅是加速器
- 任务主循环永不await本模块(done不等上传,P1任务隔离)
- 上传成功才更新DB(持久层优先,与既有_sync_file_to_storage一致)
"""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from fastapi import UploadFile

from app.core.config import get_settings

from app.domain.ports.sandbox.contract import (
    is_sandbox_internal_path,
    upgrade_delivery_semantics,
)
from app.domain.sessions.models.event import FileEvent, FileSyncStatus
from app.domain.files.models.file import File

logger = logging.getLogger(__name__)

# 沙箱提供者: 按sandbox_id重挂沙箱实例(销毁/失联返回None)
SandboxProvider = Callable[[str], Awaitable[Optional[Any]]]
# 事件发布器: 将FileEvent写入任务输出流(实时推送给在线SSE连接)
EventPublisher = Callable[[Any, FileEvent], Awaitable[None]]


def _parse_backoff(raw: str) -> List[int]:
    """解析退避配置"60,300,900"为整数列表,非法项回退默认值"""
    try:
        values = [int(x.strip()) for x in raw.split(",") if x.strip()]
        return values if values else [60, 300, 900]
    except ValueError:
        return [60, 300, 900]


class OSSCircuitBreaker:
    """OSS端点熔断器(P3)

    滑动窗口内连续失败达阈值 → OPEN(跳过上传,退避期零浪费);
    半开探活成功 → CLOSED恢复。进程内单例(三副本各自统计,避免强依赖Redis)。
    """

    def __init__(
            self,
            failure_threshold: int = 10,
            window_seconds: float = 300.0,
            probe_interval_seconds: float = 60.0,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._window_seconds = window_seconds
        self._probe_interval_seconds = probe_interval_seconds
        self._failure_times: List[float] = []  # 滑动窗口内失败时间戳
        self._opened_at: float = 0.0  # 熔断开启时刻(0=未熔断)

    @property
    def is_open(self) -> bool:
        """当前是否处于熔断开启状态(供观测/测试断言)"""
        return self._opened_at > 0

    @property
    def failure_threshold(self) -> int:
        """失败阈值(供启动日志/观测读取,避免外部访问私有字段)"""
        return self._failure_threshold

    def record_success(self) -> None:
        """上传成功: 清空失败窗口并闭合熔断"""
        self._failure_times.clear()
        self._opened_at = 0

    def record_failure(self) -> None:
        """上传失败: 记入滑动窗口,达阈值则开启熔断"""
        now = time.monotonic()
        self._failure_times.append(now)
        self._failure_times = [
            t for t in self._failure_times if now - t <= self._window_seconds
        ]
        if len(self._failure_times) >= self._failure_threshold:
            if not self.is_open:
                logger.warning(
                    f"OSS circuit breaker opened: within {self._window_seconds:.0f}s window "
                    f"{len(self._failure_times)} consecutive failures, subsequent uploads go straight to PENDING"
                )
            self._opened_at = now

    def allow(self) -> bool:
        """是否放行上传: CLOSED放行;OPEN且到达探活周期时放行一次探测"""
        if not self.is_open:
            return True
        return time.monotonic() - self._opened_at >= self._probe_interval_seconds


@dataclass
class FileSyncJob:
    """一次文件同步任务(可序列化的最小上下文)"""
    session_id: str  # 所属会话
    filepath: str  # 沙箱内绝对路径(幂等键组成部分)
    sandbox_id: str  # 沙箱容器id(重挂用)
    filename: str = ""  # 文件名(展示用)
    size: int = 0  # 文件大小(字节,发现时预检查值)
    source: str = "scan"  # attachment | scan | skill(P5语义分类)
    is_final: bool = True  # 交付物语义(P5)
    retries: int = 0  # 已重试轮次
    # 登记时的文件id(非空则上传成功后回填,保证 discovered/消息附件/files表 同id)
    file_id: str = ""
    # 活沙箱引用(任务存续期免重挂;Reconciler重建的作业为None走重挂)
    live_sandbox: Optional[Any] = field(default=None, repr=False)
    # 任务输出流(在线时推送file事件;引用失效由put容错覆盖)
    output_stream: Optional[Any] = field(default=None, repr=False)

    @property
    def dedup_key(self) -> str:
        """去重键: 会话内同路径只有一个在途同步任务"""
        return f"{self.session_id}:{self.filepath}"


class FileSyncWorker:
    """文件同步后台Worker(P1): 与任务生命周期解耦的传输层

    生命周期: 服务启动时start(),进程退出时stop()(后台任务为守护态)。
    线程模型: 单事件循环内per-session派发,单会话内串行上传(避免沙箱连接池争抢)。
    """

    # 哨兵错误: 会话同步锁被他副本持有(让出,不消耗退避轮次)
    LOCKED_BY_OTHER = "locked_by_other_replica"

    def __init__(
            self,
            uow_factory: Callable[[], Any],
            file_storage: Any,
            sandbox_provider: SandboxProvider,
            event_publisher: Optional[EventPublisher] = None,
            session_lock: Optional[Any] = None,
    ) -> None:
        settings = get_settings()
        self._uow_factory = uow_factory
        self._file_storage = file_storage
        self._sandbox_provider = sandbox_provider
        self._event_publisher = event_publisher
        # 跨副本会话互斥锁(P1多副本: 防同会话文件被多副本重复上传OSS)
        self._session_lock = session_lock
        self._backoff = _parse_backoff(settings.file_sync_backoff_seconds)
        self._reconcile_interval = settings.file_sync_reconcile_interval_seconds
        self._finalize_timeout = settings.file_sync_finalize_timeout_seconds
        # 对象存储熔断器(上传失败统计;半开探活按时间窗口放行)
        self.breaker = OSSCircuitBreaker(
            failure_threshold=settings.file_sync_circuit_failure_threshold,
            probe_interval_seconds=settings.file_sync_circuit_probe_interval_seconds,
        )
        self._jobs: Dict[str, FileSyncJob] = {}  # 去重表: dedup_key → job
        self._session_tasks: Dict[str, asyncio.Task] = {}  # 会话级派发任务
        self._session_queues: Dict[str, asyncio.Queue] = {}
        self._reconcile_task: Optional[asyncio.Task] = None
        self._started = False

    # ---------- 生命周期 ----------

    def start(self) -> None:
        """启动后台Reconciler(幂等,重复调用安全)"""
        if self._started:
            return
        self._started = True
        self._reconcile_task = asyncio.create_task(self._reconcile_loop())
        logger.info(
            f"FileSyncWorker started: backoff={self._backoff}s, "
            f"reconcile interval={self._reconcile_interval}s, "
            f"circuit breaker threshold={self.breaker.failure_threshold}"
        )

    async def stop(self) -> None:
        """停止后台任务并清理在途队列(进程优雅退出用)"""
        self._started = False
        if self._reconcile_task:
            self._reconcile_task.cancel()
        for task in self._session_tasks.values():
            task.cancel()
        logger.info("FileSyncWorker stopped")

    # ---------- 任务入队 ----------

    def enqueue(self, job: FileSyncJob) -> bool:
        """登记同步任务(去重: 同路径在途任务只保留,刷新其活引用)

        Returns:
            True=新入队; False=已在途(去重合并)
        """
        existing = self._jobs.get(job.dedup_key)
        if existing is not None:
            # 合并: 刷新活沙箱/输出流引用(任务进行中引用更权威)
            if job.live_sandbox is not None:
                existing.live_sandbox = job.live_sandbox
            if job.output_stream is not None:
                existing.output_stream = job.output_stream
            # P5语义升级: attachment覆盖scan,final覆盖非final(契约单一定义点共享规则)
            existing.source, existing.is_final = upgrade_delivery_semantics(
                existing.source, existing.is_final, job.source, job.is_final,
            )
            return False
        self._jobs[job.dedup_key] = job
        queue = self._session_queues.get(job.session_id)
        if queue is None:
            queue = asyncio.Queue()
            self._session_queues[job.session_id] = queue
            self._session_tasks[job.session_id] = asyncio.create_task(
                self._session_loop(job.session_id, queue)
            )
        queue.put_nowait(job)
        return True

    # ---------- 会话级消费循环 ----------

    async def _session_loop(self, session_id: str, queue: asyncio.Queue) -> None:
        """单会话消费循环: 串行处理+退避调度(避免并发打爆沙箱连接池)"""
        try:
            while True:
                job = await queue.get()
                try:
                    await self._process_with_backoff(job)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    # 兜底: 单作业异常不允许杀死会话循环
                    logger.error(f"File sync job error: {job.filepath}, error={e}")
                finally:
                    queue.task_done()
        except asyncio.CancelledError:
            logger.debug(f"Session[{session_id}] file sync loop exited")

    async def _process_with_backoff(self, job: FileSyncJob) -> None:
        """单作业处理: 首试+退避重试,全部失败后挂起PENDING等Reconciler"""
        while True:
            # 熔断开启: 直接挂起PENDING(退避期零浪费,恢复后由对账补传)
            if self.breaker.is_open and not self.breaker.allow():
                await self._update_file_status(job, "PENDING", last_error="circuit_open")
                self._forget(job)
                return

            ok, synced_file, error = await self._attempt_locked(job)
            if ok:
                self.breaker.record_success()
                await self._apply_synced(job, synced_file)
                self._forget(job)
                return

            if str(error) == self.LOCKED_BY_OTHER:
                # 他副本正在上传该会话: 让出不消耗退避轮次,由他副本完成或Reconciler兜底
                logger.debug(f"Session sync lock held by another replica, yielding: session={job.session_id}, filepath={job.filepath}")
                self._forget(job)
                return

            # 404快速终局(纵深防御): 沙箱内无此文件属不可恢复错误,退避重试
            # 无意义(会话b5e757f3实锤: 404被当作可重试错误,3副本独立退避+
            # 对账重建形成2小时重试风暴)。且不计入OSS熔断(文件不在≠OSS故障)。
            if "404" in str(error):
                await self._mark_lost(job, "sandbox_file_not_found")
                return
            self.breaker.record_failure()
            job.retries += 1
            await self._update_file_status(
                job, "SYNCING", retry_count=job.retries, last_error=str(error)[:200],
            )
            if job.retries >= len(self._backoff):
                # 退避轮次耗尽 → 挂起PENDING,交给Reconciler低频补传
                await self._update_file_status(job, "PENDING", last_error=str(error)[:200])
                self._forget(job)
                logger.warning(
                    f"File sync backoff rounds exhausted, suspended as PENDING: session={job.session_id}, "
                    f"filepath={job.filepath}, retries={job.retries}"
                )
                return
            wait = self._backoff[job.retries - 1]
            logger.info(
                f"File sync failed, retrying after {wait}s backoff ({job.retries}/{len(self._backoff)}): "
                f"filepath={job.filepath}, error={error}"
            )
            await asyncio.sleep(wait)

    # ---------- 上传 ----------

    @staticmethod
    def _get_stream_size(f: Any) -> int:
        """获取文件流大小(不消耗数据: 记录指针→seek末尾→tell→恢复)"""
        current_pos = f.tell()
        f.seek(0, 2)
        size = f.tell()
        f.seek(current_pos)
        return size

    async def _upload_to_storage(self, file_data: Any, filename: str, file_id: str = "") -> File:
        """包装UploadFile后上传OSS(与runner同步路径一致的调用契约)

        file_id透传至存储层落库: 保证files表记录与登记快照同一id(P2链路闭环)。
        """
        upload_file = UploadFile(
            file=file_data,
            filename=filename,
            size=self._get_stream_size(file_data),
        )
        return await self._file_storage.upload_file(upload_file, file_id=file_id)

    async def _attempt_locked(self, job: FileSyncJob):
        """跨副本互斥的单次上传尝试: 会话级Redis锁,拿不到则让出

        多副本部署下Reconciler/登记路径可能并发入队同一文件,
        未加锁时同一文件会被多副本各上传一次(files表/OSS产生冗余副本)。
        """
        if self._session_lock is None:
            return await self._attempt(job)
        if not await self._session_lock.acquire(job.session_id):
            return False, None, self.LOCKED_BY_OTHER
        try:
            return await self._attempt(job)
        finally:
            try:
                await self._session_lock.release(job.session_id)
            except Exception as e:
                logger.warning(f"Session sync lock release failed (waiting for TTL expiry): session={job.session_id}, {e}")

    async def _attempt(self, job: FileSyncJob):
        """单次上传尝试: 挂沙箱→下载→上传OSS

        Returns:
            (ok, synced_file, error) 三元组
        """
        try:
            sandbox = job.live_sandbox
            if sandbox is None:
                sandbox = await self._sandbox_provider(job.sandbox_id)
            if sandbox is None:
                # 沙箱已销毁/失联: 内容不可恢复,直接终局LOST
                await self._mark_lost(job, "sandbox_unavailable")
                return True, None, None
            file_data = await sandbox.download_file(job.filepath)
            synced = await self._upload_to_storage(
                file_data, job.filename or job.filepath.split("/")[-1], file_id=job.file_id,
            )
            synced.filepath = job.filepath
            synced.sync_status = "SYNCED"
            if job.file_id:
                # 登记id回填(兜底存储层未透传场景): 保证files表/事件/登记快照同id
                synced.id = job.file_id
            return True, synced, None
        except Exception as e:
            # 失败清除活沙箱引用: 引用可能已失效(休眠/重启),下轮重试经provider重挂
            job.live_sandbox = None
            return False, None, e

    # ---------- DB/事件更新 ----------

    async def _apply_synced(self, job: FileSyncJob, synced: Optional[File]) -> None:
        """上传成功: 更新session.files为SYNCED并推送file事件"""
        if synced is None:
            return
        synced.source = job.source
        synced.is_final = job.is_final
        await self._write_file(job.session_id, synced)
        await self._emit(job, FileEvent(file=synced, status=FileSyncStatus.SYNCED))

    async def _mark_lost(self, job: FileSyncJob, reason: str) -> None:
        """终局丢失: 标LOST并推送file事件(显式告知,杜绝静默404)"""
        lost = File(
            filepath=job.filepath,
            filename=job.filename or job.filepath.split("/")[-1],
            size=job.size,
            sync_status="LOST",
            source=job.source,
            is_final=job.is_final,
            last_error=reason,
        )
        await self._write_file(job.session_id, lost)
        await self._emit(job, FileEvent(file=lost, status=FileSyncStatus.LOST))
        self._forget(job)
        logger.warning(
            f"File marked LOST ({reason}): session={job.session_id}, filepath={job.filepath}"
        )

    async def _update_file_status(
            self, job: FileSyncJob, status: str, **extra: Any,
    ) -> None:
        """更新session.files中同路径文件的同步状态字段(合并现有记录后原子覆写)"""
        async with self._uow_factory() as uow:
            existing = await uow.session.get_file_by_path(job.session_id, job.filepath)
            if existing is None:
                existing = File(
                    filepath=job.filepath,
                    filename=job.filename or job.filepath.split("/")[-1],
                    size=job.size,
                    source=job.source,
                    is_final=job.is_final,
                )
            existing.sync_status = status
            for key, value in extra.items():
                setattr(existing, key, value)
            await uow.session.upsert_file(job.session_id, existing)

    async def _write_file(self, session_id: str, file: File) -> None:
        """按路径原子覆写文件记录(repository行锁保证原子性)"""
        async with self._uow_factory() as uow:
            await uow.session.upsert_file(session_id, file)

    async def _emit(self, job: FileSyncJob, event: FileEvent) -> None:
        """推送file事件到任务输出流(在线SSE实时可见;失败静默,UI由files接口兜底)"""
        if job.output_stream is None or self._event_publisher is None:
            return
        try:
            await self._event_publisher(job.output_stream, event)
        except Exception as e:
            logger.debug(f"Failed to push file event (non-blocking): {job.filepath}, error={e}")

    def _forget(self, job: FileSyncJob) -> None:
        """移除在途登记(终态/挂起后由DB对账接管)"""
        self._jobs.pop(job.dedup_key, None)

    # ---------- Reconciler(崩溃恢复) ----------

    async def _reconcile_loop(self) -> None:
        """定时对账: 重建SYNCING/PENDING文件的同步队列(副本崩溃自愈)"""
        while True:
            try:
                await asyncio.sleep(self._reconcile_interval)
                await self.reconcile()
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.error(f"File sync reconcile loop error (continuing): {e}")

    async def reconcile(self) -> int:
        """扫描DB中未完结文件并重建队列;沙箱已不存在的直接标LOST

        Returns:
            重建的作业数
        """
        rebuilt = 0
        try:
            async with self._uow_factory() as uow:
                sessions = await uow.session.list_sessions_with_unfinished_files()
            for summary in sessions:
                session_id = summary.get("session_id", "")
                sandbox_id = summary.get("sandbox_id") or ""
                for file_dict in summary.get("files", []):
                    filepath = file_dict.get("filepath", "")
                    if not filepath or sandbox_id == "":
                        continue
                    # 非沙箱路径防御(会话b5e757f3实锤): 用户上传附件的外部原路径
                    # (UNC//host/...、http(s)://...)不在沙箱文件系统,"沙箱→OSS"
                    # 同步对其必然404,入队即无限重试风暴。存量记录在此一次性
                    # 终态化为SYNCED(文件已在外部存储),且不再入队。
                    if not is_sandbox_internal_path(filepath):
                        external_file = File(
                            id=file_dict.get("id", ""),
                            filepath=filepath,
                            filename=file_dict.get("filename", "") or filepath.split("/")[-1],
                            size=file_dict.get("size", 0),
                            sync_status="SYNCED",
                            source=file_dict.get("source", "scan"),
                            is_final=file_dict.get("is_final", True),
                        )
                        await self._write_file(session_id, external_file)
                        logger.info(
                            f"Non-sandbox path file finalized as SYNCED during reconcile (not enqueued): session={session_id}, "
                            f"filepath={filepath[:120]}"
                        )
                        continue
                    job = FileSyncJob(
                        session_id=session_id,
                        filepath=filepath,
                        sandbox_id=sandbox_id,
                        filename=file_dict.get("filename", ""),
                        size=file_dict.get("size", 0),
                        source=file_dict.get("source", "scan"),
                        is_final=file_dict.get("is_final", True),
                        file_id=file_dict.get("id", ""),
                    )
                    if self.enqueue(job):
                        rebuilt += 1
            if rebuilt:
                logger.info(f"File sync reconcile rebuilt {rebuilt} jobs")
        except Exception as e:
            # DB不支持新查询方法等场景: 对账静默降级(在途内存队列不受影响)
            logger.debug(f"File sync reconcile degraded and skipped: {e}")
        return rebuilt

    # ---------- 沙箱销毁守卫(P2.5) ----------

    async def finalize_session(self, session_id: str, timeout: Optional[float] = None) -> int:
        """销毁守卫: 对会话内未完结文件做最后一轮强制同步,残余标LOST

        由agent_service._destroy_session_sandbox在销毁沙箱前调用。
        Returns:
            挽救成功的文件数(失败/无文件返回0)
        """
        timeout = timeout if timeout is not None else self._finalize_timeout
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
            if not session or not session.files:
                return 0
            unfinished = [
                f for f in session.files
                if f.sync_status in ("SYNCING", "PENDING")
            ]
            if not unfinished:
                return 0
            logger.info(
                f"Sandbox teardown guard: session[{session_id}] has {len(unfinished)} unsynced files, "
                f"forcing sync (timeout {timeout:.0f}s)"
            )
        except Exception as e:
            logger.warning(f"Teardown guard query failed (allowing teardown, preventing false kill): session={session_id}, {e}")
            return 0

        saved = 0
        try:
            results = await asyncio.wait_for(
                asyncio.gather(
                    *[self._finalize_one(session_id, sandbox_file) for sandbox_file in unfinished],
                    return_exceptions=True,
                ),
                timeout=timeout,
            )
            for result in results:
                if isinstance(result, bool) and result:
                    saved += 1
        except asyncio.TimeoutError:
            logger.warning(f"Teardown guard timed out ({timeout:.0f}s): unfinished files marked LOST")
            await self._mark_remaining_lost(session_id, unfinished)
        # 超时路径外,成功/失败均已由_finalize_one落库
        return saved

    async def _finalize_one(self, session_id: str, file: File) -> bool:
        """守卫单文件终局: 复用_attempt上传流程(成功SYNCED/沙箱不可达LOST/失败LOST)

        会话可能已无活沙箱引用,现查sandbox_id后由_attempt经provider重挂。
        """
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
        except Exception as e:
            logger.warning(f"Teardown guard session lookup failed (marking LOST): session={session_id}, {e}")
            session = None
        sandbox_id = (session.sandbox_id if session else "") or ""
        job = FileSyncJob(
            session_id=session_id,
            filepath=file.filepath,
            sandbox_id=sandbox_id,
            filename=file.filename,
            size=file.size,
            source=file.source,
            is_final=file.is_final,
            file_id=file.id,
        )
        if not sandbox_id:
            await self._mark_lost(job, "finalize_failed:sandbox_id_missing")
            return False
        ok, synced, error = await self._attempt_locked(job)
        if str(error) == self.LOCKED_BY_OTHER:
            # 他副本正在上传: 不标LOST(有望被他副本完成),超时残余逻辑兜底
            logger.debug(f"Teardown guard session lock held by another replica, yielding: session={session_id}, filepath={file.filepath}")
            return False
        if ok and synced is not None:
            synced.source = file.source
            synced.is_final = file.is_final
            await self._write_file(session_id, synced)
            await self._emit(job, FileEvent(file=synced, status=FileSyncStatus.SYNCED))
            return True
        if ok and synced is None:
            # _attempt内部已标LOST(沙箱不可达)
            return False
        await self._mark_lost(job, f"finalize_failed:{str(error)[:100]}")
        return False

    async def _mark_remaining_lost(self, session_id: str, files: List[File]) -> None:
        """超时批量终局: 未完成文件全部标LOST"""
        for file in files:
            try:
                async with self._uow_factory() as uow:
                    current = await uow.session.get_file_by_path(session_id, file.filepath)
                if current is None or current.sync_status not in ("SYNCING", "PENDING"):
                    continue  # 并发已完结(如守卫单文件成功),不覆盖终态
                await self._mark_lost(
                    FileSyncJob(
                        session_id=session_id, filepath=file.filepath, sandbox_id="",
                        filename=file.filename, size=file.size,
                        source=file.source, is_final=file.is_final,
                    ),
                    "finalize_timeout",
                )
            except Exception as e:
                logger.error(f"Failed to mark LOST: {file.filepath}, {e}")
