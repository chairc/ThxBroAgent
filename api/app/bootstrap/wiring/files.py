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

"""文件服务与文件同步后台 Worker 的装配。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import Optional

from fastapi import Depends

from app.application.files.service import FileService
from app.core.config import get_settings
from app.domain.files.services.sync_worker import FileSyncWorker
from app.domain.ports.storage.file_storage import FileStorage
from app.domain.sessions.models.event import FileEvent
from app.infrastructure.external.file_storage.factory import get_file_storage
from app.infrastructure.external.sandbox.docker_sandbox import DockerSandbox
from app.infrastructure.storage.distributed_lock import RedisSessionLock
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)
settings = get_settings()


def get_file_service(
        file_storage: FileStorage = Depends(get_file_storage),
) -> FileService:
    """获取文件服务

    Args:
        file_storage: 对象存储适配器
    """
    return FileService(
        uow_factory=get_uow,
        file_storage=file_storage,
    )


# ==================== 文件同步Worker(单例管理,P1文件交付链路优化) ====================
# FileSyncWorker为进程级单例(每API副本一个): 会话级任务派发+退避重试+熔断+对账恢复。
# 在lifespan中start(启动Reconciler对账循环)/stop(优雅退出)。
_FILE_SYNC_WORKER_UNINITIALIZED = object()
_file_sync_worker_singleton: Optional[FileSyncWorker] = _FILE_SYNC_WORKER_UNINITIALIZED  # type: ignore[assignment]


async def _publish_file_event(output_stream: object, event: FileEvent) -> None:
    """将文件状态事件写入任务输出流(仅SSE实时展示,不持久化DB)"""
    await output_stream.put(event.model_dump_json())


def get_file_sync_worker() -> FileSyncWorker:
    """获取文件同步后台Worker单例(进程级, 惰性初始化)

    无论异步开关状态均创建: 销毁守卫(P2.5)与对账补传(P3)依赖Worker,
    异步开关仅控制Runner的登记路径(关闭时Runner走既有同步上传)。
    """
    global _file_sync_worker_singleton
    if _file_sync_worker_singleton is not _FILE_SYNC_WORKER_UNINITIALIZED:
        return _file_sync_worker_singleton  # type: ignore[return-value]
    _file_sync_worker_singleton = FileSyncWorker(
        uow_factory=get_uow,
        file_storage=get_file_storage(),
        sandbox_provider=DockerSandbox.get,
        event_publisher=_publish_file_event,
        # 跨副本会话互斥锁: 防同会话文件被多副本重复上传OSS(TTL覆盖单次上传时长)
        # P1-4: 文件同步锁不参与会话锁加固, 显式保持旧语义(无条件DEL)
        session_lock=RedisSessionLock(
            redis_client=get_redis(),
            key_prefix="file_sync_lock",
            ttl=120,
            hardened=False,
        ),
    )
    logger.info(
        f"FileSyncWorker singleton created: async={settings.file_sync_async_enabled}"
    )
    return _file_sync_worker_singleton  # type: ignore[return-value]


def start_file_sync_worker() -> None:
    """在应用lifespan中启动文件同步Worker(Reconciler对账循环)"""
    get_file_sync_worker().start()


async def shutdown_file_sync_worker() -> None:
    """在应用lifespan关闭时停止文件同步Worker(取消后台任务)"""
    global _file_sync_worker_singleton
    worker = _file_sync_worker_singleton
    if worker is not None and worker is not _FILE_SYNC_WORKER_UNINITIALIZED:
        await worker.stop()
    _file_sync_worker_singleton = _FILE_SYNC_WORKER_UNINITIALIZED