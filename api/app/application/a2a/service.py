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

"""A2A 入站服务（U5）

边界：
- 只复用 `AgentService.chat` 的公开生成器与 `SessionService.create_session`，
  不触碰 `agent_task_runner.py` 内部；
- Card 由 `BotRuntimeProfile`（与执行期同一解析器）生成，不读取 `card_json`，
  从结构上保证“Card 与 bot_versions.config 一致”，不存在第二份能力声明；
- 凭证只保存 SHA-256 哈希；HMAC 的签名密钥由客户端用 `sha256(secret)` 派生，
  服务端直接用存储的哈希校验（详见 `_verify_hmac`）；
- 幂等/并发/超时的数据面保证见 `db_a2a_inbound_repository.py`。

错误响应统一为 `A2AInboundError`，路由层转换为机器可读 JSON。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import secrets
import socket
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.application.errors.exceptions import ForbiddenError, NotFoundError
from app.application.bots.registry.service import can_manage_bot
from app.core.features import is_a2a_inbound_enabled
from app.core.metrics import (
    observe_a2a_lease_event,
    observe_a2a_rate_limit_fallback,
)
from app.core.timeutil import utc_now
from app.domain.a2a.models.a2a_inbound import (
    A2AInboundClient,
    A2AInboundClientStatus,
    A2AInboundScheme,
    A2AInboundTask,
    A2AInboundTaskStatus,
)
from app.domain.bots.models.bot import (
    BotDescriptor,
    BotStatus,
    BotTransport,
    BotVersionSnapshot,
)
from app.domain.bots.models.bot_runtime import BotRuntimeProfile
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.identity.models.user import User
from app.domain.ports.storage.uow import IUnitOfWork
from app.core.config import get_settings

logger = logging.getLogger(__name__)
audit_logger = logging.getLogger("bot.audit")

_PINNABLE_VERSION_STATUS = "published"
_TOKEN_SEPARATOR = "."
_HMAC_SIGNATURE_LABEL = "A2A-HMAC-SHA256"

# 后台执行任务强引用（防止事件循环回收未完成协程）
_BACKGROUND_TASKS: set[asyncio.Task] = set()

#: 当前进程作为执行副本的身份（仅用于租约归属判定，不对外暴露）
_WORKER_ID = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

#: 进程内兜底令牌桶清理阈值（避免客户端数量增长导致内存无界）
_LOCAL_BUCKET_PRUNE_THRESHOLD = 4096
_LOCAL_BUCKET_IDLE_SECONDS = 120.0


def _role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


class A2AInboundError(Exception):
    """入站协议错误（路由层转为机器可读 JSON）"""

    def __init__(
            self,
            status_code: int,
            code: str,
            message: str,
            retryable: bool = False,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(message)


@dataclass(frozen=True)
class InboundIdentity:
    """鉴权通过后的调用身份（不含凭证明文）"""

    client: A2AInboundClient
    bot: BotDescriptor
    version: BotVersionSnapshot


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _constant_time_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(left or "", right or "")


def _spawn_background(coro) -> None:
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


class A2AInboundService:
    """入站 Agent Card / 凭证 / 异步任务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            session_service,
            agent_service,
            redis_client=None,
    ) -> None:
        self._uow_factory = uow_factory
        self._session_service = session_service
        self._agent_service = agent_service
        self._redis = redis_client
        self._last_purge_at = 0.0
        self._worker_id = _WORKER_ID
        # 进程内兜底限流：client_id -> [tokens, last_refill_monotonic]
        self._local_buckets: Dict[str, List[float]] = {}
        self._reclaimer_task: Optional[asyncio.Task] = None

    # ==================== Agent Card ====================

    async def get_agent_card(self, slug: str, base_url: str) -> Dict[str, Any]:
        """生成 Agent Card（能力声明与执行配置同源）

        Args:
            slug: 标识
            base_url: 基础 URL
        """
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_by_slug(slug)
            if bot is None or bot.status is not BotStatus.ACTIVE:
                raise self._bot_not_found()
            try:
                version = await self._load_runnable_version(uow, bot)
            except A2AInboundError as exc:
                # Card 是公开发现入口：不可用与不存在统一 404
                raise self._bot_not_found() from exc
            clients = await uow.a2a_inbound.list_clients(bot.id)

        try:
            profile = BotRuntimeProfile.from_records(bot, version)
        except ValueError as exc:
            logger.warning("Bot[%s] invalid inbound Card config: %s", bot.id, exc)
            raise self._bot_not_found() from exc

        active_schemes = sorted({
            client.scheme.value
            for client in clients
            if client.status is A2AInboundClientStatus.ACTIVE
        })
        settings = get_settings()
        config = profile.config
        model_name = config.model.name.strip()
        tool_policy = config.tool_policy

        return {
            "protocolVersion": "0.2.0",
            "name": bot.name,
            "description": bot.description or "",
            "url": f"{base_url.rstrip('/')}/api/a2a/bots/{bot.slug}",
            "version": str(version.version_no),
            "capabilities": {
                "streaming": False,
                "pushNotifications": False,
                "stateTransitionHistory": True,
            },
            "defaultInputModes": ["text/plain"],
            "defaultOutputModes": ["text/plain"],
            # 技能严格来自版本配置，不做名称美化或额外声明
            "skills": [
                {
                    "id": skill_id,
                    "name": skill_id,
                    "description": "",
                    "inputModes": ["text/plain"],
                    "outputModes": ["text/plain"],
                }
                for skill_id in config.skill_ids
            ],
            "securitySchemes": {
                "bearer": {"type": "http", "scheme": "bearer"},
                "api_key": {
                    "type": "apiKey", "in": "header", "name": "X-API-Key",
                },
                "hmac": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-A2A-Signature",
                    "description": (
                        f"{_HMAC_SIGNATURE_LABEL}; 签名串为 "
                        "timestamp.METHOD.path.sha256(body)，密钥为 sha256(secret)"
                    ),
                },
            },
            "security": [{"bearer": []}, {"api_key": []}, {"hmac": []}],
            "x-bot": {
                "slug": bot.slug,
                "bot_id": bot.id,
                "bot_version_id": version.id,
                "version_no": version.version_no,
                "model": {
                    "name": model_name or None,
                    "source": "bot_version" if model_name else "deployment_default",
                },
                "skills": list(config.skill_ids),
                "tool_policy": {
                    "allow": list(tool_policy.allow),
                    "deny": list(tool_policy.deny),
                    "max_effect": tool_policy.max_effect,
                    "allowlist_enforced": bool(tool_policy.allow),
                    "enforcement": (
                        "explicit_allowlist" if tool_policy.allow
                        else "deployment_default"
                    ),
                },
                "memory": {"scope": config.memory.scope},
                "limits": {
                    "max_iterations": config.limits.max_iterations,
                    "max_members": config.limits.max_members,
                    "max_body_bytes": settings.a2a_inbound_max_body_bytes,
                    "max_concurrent_tasks": (
                        settings.a2a_inbound_max_concurrent_tasks
                    ),
                    "rate_limit_per_minute": (
                        settings.a2a_inbound_rate_limit_per_minute
                    ),
                    "task_timeout_seconds": (
                        settings.a2a_inbound_task_timeout_seconds
                    ),
                    "task_retention_days": (
                        settings.a2a_inbound_task_retention_days
                    ),
                },
                "task_protocol": {
                    "send": f"/api/a2a/bots/{bot.slug}/message/send",
                    "get": f"/api/a2a/bots/{bot.slug}/tasks/get",
                },
                "inbound_clients": {
                    "active": len([
                        c for c in clients
                        if c.status is A2AInboundClientStatus.ACTIVE
                    ]),
                    "schemes": active_schemes,
                },
            },
        }

    # ==================== 凭证管理 ====================

    async def issue_client(
            self,
            user: User,
            bot_id: str,
            name: str,
            scheme: A2AInboundScheme,
    ) -> Tuple[A2AInboundClient, str]:
        """下发凭证；明文只在本方法返回值中出现一次

        Args:
            user: 用户对象
            bot_id: 机器人 ID
            name: 名称
            scheme: 认证方案
        """
        await self._require_manage(user, bot_id)
        key_id = secrets.token_hex(8)
        secret = secrets.token_urlsafe(32)
        created_at = utc_now()
        client = A2AInboundClient(
            id=secrets.token_hex(16),
            bot_id=bot_id,
            name=(name or "").strip()[:128],
            scheme=scheme,
            key_id=key_id,
            status=A2AInboundClientStatus.ACTIVE,
            created_by=user.id,
            created_at=created_at,
        )
        async with self._uow_factory() as uow:
            await uow.a2a_inbound.create_client({
                "id": client.id,
                "bot_id": bot_id,
                "name": client.name,
                "scheme": scheme.value,
                "key_id": key_id,
                "secret_hash": _sha256_hex(secret),
                "status": A2AInboundClientStatus.ACTIVE.value,
                "created_by": user.id,
                "created_at": created_at,
            })
        audit_logger.info(
            "bot_audit actor=%s action=a2a_client_issue bot=%s client=%s scheme=%s",
            user.id, bot_id, client.id, scheme.value,
        )
        return client, f"{key_id}{_TOKEN_SEPARATOR}{secret}"

    async def list_clients(self, user: User, bot_id: str) -> List[A2AInboundClient]:
        """列出客户端

        Args:
            user: 用户对象
            bot_id: 机器人 ID
        """
        await self._require_manage(user, bot_id)
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.list_clients(bot_id)

    async def revoke_client(
            self,
            user: User,
            bot_id: str,
            client_id: str,
    ) -> None:
        """吊销客户端

        Args:
            user: 用户对象
            bot_id: 机器人 ID
            client_id: 客户端 ID
        """
        await self._require_manage(user, bot_id)
        async with self._uow_factory() as uow:
            revoked = await uow.a2a_inbound.revoke_client(
                bot_id, client_id, utc_now(),
            )
        if not revoked:
            raise NotFoundError("The credential does not exist or has been revoked")
        audit_logger.info(
            "bot_audit actor=%s action=a2a_client_revoke bot=%s client=%s",
            user.id, bot_id, client_id,
        )

    # ==================== 入站协议 ====================

    async def submit_message(
            self,
            slug: str,
            headers: Dict[str, str],
            method: str,
            path: str,
            raw_body: bytes,
            client_message_id: str,
            text: str,
            request_id: str = "",
    ) -> Tuple[A2AInboundTask, bool]:
        """提交异步任务；返回 (任务, 是否幂等重放)

        Args:
            slug: 标识
            headers: 请求头
            method: HTTP 方法
            path: 路径
            raw_body: 原始请求体
            client_message_id: 客户端消息 ID
            text: 文本内容
            request_id: 请求 ID
        """
        message_id = (client_message_id or "").strip()
        message_text = (text or "").strip()
        if not message_id or len(message_id) > 128:
            raise A2AInboundError(
                400, "A2A_MESSAGE_INVALID",
                "message.messageId 必填且长度不超过 128",
            )
        if not message_text:
            raise A2AInboundError(
                400, "A2A_MESSAGE_INVALID", "message 至少包含一段非空 text",
            )

        identity = await self._authenticate(slug, headers, method, path, raw_body)
        await self._check_rate_limit(identity.client.id)

        settings = get_settings()
        timeout_seconds = settings.a2a_inbound_task_timeout_seconds
        task_id = secrets.token_hex(16)
        now = utc_now()

        try:
            async with self._uow_factory() as uow:
                # 事务级 advisory lock：同一 Bot 的幂等检查/计数/插入串行化
                await uow.a2a_inbound.acquire_bot_lock(identity.bot.id)
                existing = await uow.a2a_inbound.get_task_by_idempotency(
                    identity.bot.id, identity.client.id, message_id,
                )
                if existing is not None:
                    audit_logger.info(
                        "bot_audit action=a2a_message_replay client=%s bot=%s "
                        "task=%s request_id=%s",
                        identity.client.id, identity.bot.id, existing.id, request_id,
                    )
                    return existing, True

                active = await uow.a2a_inbound.count_active_tasks(identity.bot.id)
                if active >= settings.a2a_inbound_max_concurrent_tasks:
                    raise A2AInboundError(
                        429, "A2A_BOT_OVERLOADED",
                        "该 Bot 的并发任务已达上限，请稍后重试",
                        retryable=True,
                    )

                task, created = await uow.a2a_inbound.insert_task({
                    "id": task_id,
                    "bot_id": identity.bot.id,
                    "bot_version_id": identity.version.id,
                    "client_id": identity.client.id,
                    "client_message_id": message_id,
                    "status": A2AInboundTaskStatus.QUEUED.value,
                    "request": {"text": message_text},
                    "timeout_seconds": timeout_seconds,
                    "created_at": now,
                })
                if not created or task is None:
                    # 唯一约束兜底命中：同一幂等键的并发赢家已插入
                    task = await uow.a2a_inbound.get_task_by_idempotency(
                        identity.bot.id, identity.client.id, message_id,
                    )
                    if task is None:
                        raise A2AInboundError(
                            409, "A2A_IDEMPOTENCY_CONFLICT",
                            "幂等键冲突，请重试", retryable=True,
                        )
                    return task, True
        except A2AInboundError:
            raise
        except Exception as exc:
            # advisory lock 超时 / 数据库异常统一返回可重试错误
            logger.warning("inbound task submission failed bot=%s: %s", identity.bot.id, exc)
            raise A2AInboundError(
                503, "A2A_TEMPORARILY_UNAVAILABLE",
                "服务繁忙，请稍后重试", retryable=True,
            ) from exc

        _spawn_background(self._execute_task(task.id))
        self._schedule_purge()
        audit_logger.info(
            "bot_audit action=a2a_message_send client=%s bot=%s task=%s "
            "message_id=%s request_id=%s",
            identity.client.id, identity.bot.id, task.id, message_id, request_id,
        )
        return task, False

    async def get_task_status(
            self,
            slug: str,
            headers: Dict[str, str],
            method: str,
            path: str,
            raw_body: bytes,
            task_id: str,
            request_id: str = "",
    ) -> A2AInboundTask:
        """轮询任务状态（只能读取本凭证创建的任务）

        Args:
            slug: 标识
            headers: 请求头
            method: HTTP 方法
            path: 路径
            raw_body: 原始请求体
            task_id: 任务 ID
            request_id: 请求 ID
        """
        identity = await self._authenticate(slug, headers, method, path, raw_body)
        async with self._uow_factory() as uow:
            task = await uow.a2a_inbound.get_task((task_id or "").strip())
        if (
                task is None
                or task.client_id != identity.client.id
                or task.bot_id != identity.bot.id
        ):
            # 不区分“不存在”和“无权查看”，避免泄露任务存在性
            raise A2AInboundError(404, "A2A_TASK_NOT_FOUND", "任务不存在")
        audit_logger.info(
            "bot_audit action=a2a_task_get client=%s bot=%s task=%s status=%s "
            "request_id=%s",
            identity.client.id, identity.bot.id, task.id, task.status.value,
            request_id,
        )
        return task

    # ==================== 启动恢复 / 清理 ====================

    async def startup_recovery(self) -> None:
        """进程启动恢复：只终结“真正超期”的任务，并启动租约接管扫描

        与 U5 的区别：不再把重启前遗留的 queued/running 一概置 failed。
        正在执行的任务保留租约，租约到期后任何副本都可接管；
        只有超过任务期限（created_at + timeout）的才置 timed_out。
        """
        settings = get_settings()
        now = utc_now()
        overdue_before = now - timedelta(
            seconds=settings.a2a_inbound_task_timeout_seconds,
        )
        retention_before = now - timedelta(
            days=settings.a2a_inbound_task_retention_days,
        )
        try:
            async with self._uow_factory() as uow:
                expired = await uow.a2a_inbound.expire_overdue_tasks(
                    overdue_before, now,
                    "A2A_TASK_TIMED_OUT",
                    "任务已超过执行期限，已终止",
                )
                purged = await uow.a2a_inbound.purge_terminal_tasks(
                    retention_before,
                )
            self._last_purge_at = time.monotonic()
            if expired or purged:
                logger.info(
                    "A2A inbound startup recovery: overdue tasks=%s purged expired tasks=%s",
                    expired, purged,
                )
        except Exception as exc:
            logger.warning("A2A inbound startup recovery failed (non-blocking startup): %s", exc)
        finally:
            # 开关关闭时不执行任何入站任务，只保留数据清理
            if is_a2a_inbound_enabled():
                self.start_lease_reclaimer()

    def start_lease_reclaimer(self) -> None:
        """启动租约接管扫描（进程内单例，幂等）"""
        if self._reclaimer_task is not None and not self._reclaimer_task.done():
            return
        self._reclaimer_task = asyncio.create_task(self._lease_reclaimer_loop())
        _BACKGROUND_TASKS.add(self._reclaimer_task)
        self._reclaimer_task.add_done_callback(_BACKGROUND_TASKS.discard)

    async def _lease_reclaimer_loop(self) -> None:
        interval = max(2, get_settings().a2a_inbound_lease_reconcile_seconds)
        while True:
            try:
                await asyncio.sleep(interval)
                await self._reclaim_expired_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("A2A inbound lease takeover scan failed: %s", exc)

    async def _reclaim_expired_once(self) -> int:
        """扫描 queued / 租约过期的 running 并尝试接管执行"""
        async with self._uow_factory() as uow:
            task_ids = await uow.a2a_inbound.list_reclaimable(utc_now())
        for task_id in task_ids:
            _spawn_background(self._execute_task(task_id))
        if task_ids:
            logger.info("A2A inbound lease scan: %s candidate tasks", len(task_ids))
        return len(task_ids)

    # ==================== 内部：鉴权 ====================

    async def _authenticate(
            self,
            slug: str,
            headers: Dict[str, str],
            method: str,
            path: str,
            raw_body: bytes,
    ) -> InboundIdentity:
        lowered = {key.lower(): value for key, value in (headers or {}).items()}
        key_id, secret, signature, timestamp = self._extract_credentials(lowered)
        if not key_id:
            raise A2AInboundError(
                401, "A2A_AUTH_MISSING", "缺少鉴权凭证",
            )

        async with self._uow_factory() as uow:
            client = await uow.a2a_inbound.get_client_by_key_id(key_id)
            if client is None:
                # 与“凭证错误”同响应，避免枚举 key_id
                raise A2AInboundError(401, "A2A_AUTH_INVALID", "鉴权失败")
            if client.status is A2AInboundClientStatus.REVOKED:
                raise A2AInboundError(
                    403, "A2A_CREDENTIAL_REVOKED", "凭证已吊销",
                )
            secret_hash = await uow.a2a_inbound.get_secret_hash(client.id)
            if not self._verify_credential(
                    client, secret_hash, secret, signature, timestamp,
                    method, path, raw_body,
            ):
                raise A2AInboundError(401, "A2A_AUTH_INVALID", "鉴权失败")

            bot = await uow.bot.get_by_slug((slug or "").strip())
            if bot is None or bot.id != client.bot_id:
                # 鉴权通过但目标不属于该凭证：统一 403，不泄露 Bot 是否存在
                raise A2AInboundError(403, "A2A_FORBIDDEN", "无权访问该 Bot")
            if bot.transport is not BotTransport.LOCAL:
                raise A2AInboundError(403, "A2A_FORBIDDEN", "无权访问该 Bot")
            version = await self._load_runnable_version(uow, bot)
            await uow.a2a_inbound.touch_client(client.id, utc_now())

        return InboundIdentity(client=client, bot=bot, version=version)

    @staticmethod
    def _extract_credentials(
            headers: Dict[str, str],
    ) -> Tuple[str, str, str, str]:
        """从请求头提取 key_id / secret / signature / timestamp"""
        api_key = (headers.get("x-api-key") or "").strip()
        auth_header = (headers.get("authorization") or "").strip()
        bearer = ""
        if auth_header.lower().startswith("bearer "):
            bearer = auth_header[7:].strip()
        hmac_key_id = (headers.get("x-a2a-key-id") or "").strip()
        signature = (headers.get("x-a2a-signature") or "").strip()
        timestamp = (headers.get("x-a2a-timestamp") or "").strip()

        token = bearer or api_key
        if token:
            key_id, _, secret = token.partition(_TOKEN_SEPARATOR)
            return key_id.strip(), secret.strip(), "", ""
        if hmac_key_id and signature and timestamp:
            return hmac_key_id, "", signature, timestamp
        return "", "", "", ""

    def _verify_credential(
            self,
            client: A2AInboundClient,
            secret_hash: str,
            secret: str,
            signature: str,
            timestamp: str,
            method: str,
            path: str,
            raw_body: bytes,
    ) -> bool:
        if client.scheme in (A2AInboundScheme.BEARER, A2AInboundScheme.API_KEY):
            if not secret or not secret_hash:
                return False
            return _constant_time_equal(_sha256_hex(secret), secret_hash)
        if not signature or not timestamp or not secret_hash:
            return False
        now_ts = int(time.time())
        try:
            request_ts = int(timestamp)
        except ValueError:
            return False
        window = get_settings().a2a_inbound_hmac_window_seconds
        if abs(now_ts - request_ts) > window:
            raise A2AInboundError(
                401, "A2A_AUTH_EXPIRED",
                "签名时间戳超出允许窗口，请校准时钟后重试",
            )
        body_hash = hashlib.sha256(raw_body or b"").hexdigest()
        signing_string = (
            f"{timestamp}.{method.upper()}.{path}.{body_hash}"
        ).encode("utf-8")
        # HMAC 密钥 = sha256(secret)；服务端只持有该哈希，无明文
        expected = hmac.new(
            bytes.fromhex(secret_hash),
            signing_string,
            hashlib.sha256,
        ).hexdigest()
        return _constant_time_equal(expected, signature)

    # ==================== 内部：执行 ====================

    async def _execute_task(self, task_id: str) -> None:
        """后台执行：租约领取 → 建会话 → 消费 chat（心跳续租）→ 条件落终态

        租约语义（U6）：
        - 领取是一条条件 UPDATE，queued 可领，running 仅租约过期可接管；
        - 执行期间心跳续租，续租失败说明执行权已被其他副本拿走，立即停止会话，
          不写终态（由新持有者写）；
        - `finish_task` 带 `claimed_by` 条件，旧执行者无法覆盖接管者的结果；
        - 任务期限从 `created_at` 起算，接管不会重置，超期一律 timed_out。
        """
        task = await self._load_task(task_id)
        if task is None or task.is_terminal:
            return

        settings = get_settings()
        lease_seconds = max(5, settings.a2a_inbound_lease_seconds)
        previous_owner = task.claimed_by
        previous_status = task.status
        claimed = await self._claim(task_id, lease_seconds)
        if claimed is None:
            # 已被其他执行者有效持有或已终态：绝不重复执行
            return
        if (
                previous_status is A2AInboundTaskStatus.RUNNING
                and previous_owner
                and previous_owner != self._worker_id
        ):
            observe_a2a_lease_event("taken_over")
            logger.warning(
                "A2A inbound task[%s] lease expired and taken over: %s -> %s",
                task_id, previous_owner, self._worker_id,
            )
        else:
            observe_a2a_lease_event("claimed")

        deadline = (claimed.created_at or utc_now()) + timedelta(
            seconds=claimed.timeout_seconds,
        )
        remaining = (deadline - utc_now()).total_seconds()
        if remaining <= 0:
            await self._finish(
                task_id, A2AInboundTaskStatus.TIMED_OUT,
                error_code="A2A_TASK_TIMED_OUT",
                error_message="任务已超过执行期限，未执行",
                claimed_by=self._worker_id,
            )
            observe_a2a_lease_event("timed_out")
            return

        bot, version = await self._load_run_target(claimed)
        if bot is None or version is None:
            await self._finish(
                task_id, A2AInboundTaskStatus.FAILED,
                error_code="A2A_BOT_UNAVAILABLE",
                error_message="Bot 已停用或版本已撤回，任务未执行",
                claimed_by=self._worker_id,
            )
            return

        # 接管场景：上一次中断留下的会话先停掉，避免僵尸会话继续写事件
        if claimed.session_id:
            await self._stop_session(claimed.session_id)

        session_id = ""
        lease_lost = asyncio.Event()
        heartbeat_task = asyncio.create_task(
            self._heartbeat_loop(task_id, lease_seconds, lease_lost),
        )
        consume_task: Optional[asyncio.Task] = None
        lost_task: Optional[asyncio.Task] = None
        try:
            session = await self._session_service.create_session(
                user_id=None,
                title=f"[A2A] {bot.name}",
                bot_id=bot.id,
                bot_version_id=version.id,
                bot_mode="single",
                origin="inbound",
            )
            session_id = session.id
            await self._set_session(task_id, session_id)

            text = (claimed.request or {}).get("text", "")
            consume_task = asyncio.create_task(
                self._consume_chat(session_id, text),
            )
            lost_task = asyncio.create_task(lease_lost.wait())
            done, _ = await asyncio.wait(
                {consume_task, lost_task},
                timeout=max(1.0, remaining),
                return_when=asyncio.FIRST_COMPLETED,
            )

            if not done:
                # 到达任务期限：停止会话并落 timed_out
                consume_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await consume_task
                await self._stop_session(session_id)
                await self._finish(
                    task_id, A2AInboundTaskStatus.TIMED_OUT,
                    error_code="A2A_TASK_TIMED_OUT",
                    error_message="任务执行超时，已停止",
                    claimed_by=self._worker_id,
                )
                observe_a2a_lease_event("timed_out")
                audit_logger.info(
                    "bot_audit action=a2a_task_timeout bot=%s task=%s",
                    claimed.bot_id, task_id,
                )
                return

            if consume_task not in done or consume_task.cancelled():
                # 租约易主：立即停止旧会话，终态由新持有者负责
                if not consume_task.done():
                    consume_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await consume_task
                await self._stop_session(session_id)
                observe_a2a_lease_event("lost")
                logger.warning(
                    "A2A inbound task[%s] lease lost, stopping execution on this instance", task_id,
                )
                return

            result_text, error = consume_task.result()
        except asyncio.CancelledError:
            await self._stop_session(session_id)
            raise
        except Exception as exc:
            logger.exception("inbound task[%s] execution error", task_id)
            await self._stop_session(session_id)
            await self._finish(
                task_id, A2AInboundTaskStatus.FAILED,
                error_code="A2A_TASK_FAILED",
                error_message=f"任务执行失败: {exc}",
                claimed_by=self._worker_id,
            )
            return
        finally:
            for pending in (heartbeat_task, lost_task, consume_task):
                if pending is not None and not pending.done():
                    pending.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await pending

        if error:
            finished = await self._finish(
                task_id, A2AInboundTaskStatus.FAILED,
                error_code="A2A_TASK_FAILED", error_message=error,
                claimed_by=self._worker_id,
            )
        else:
            finished = await self._finish(
                task_id, A2AInboundTaskStatus.COMPLETED,
                result_text=result_text or "",
                claimed_by=self._worker_id,
            )
        if not finished:
            logger.warning(
                "A2A inbound task[%s] terminal state write failed (lease transferred or already terminal)", task_id,
            )
            return
        audit_logger.info(
            "bot_audit action=a2a_task_finish bot=%s task=%s status=%s",
            claimed.bot_id, task_id,
            "failed" if error else "completed",
        )

    async def _heartbeat_loop(
            self,
            task_id: str,
            lease_seconds: int,
            lease_lost: asyncio.Event,
    ) -> None:
        """执行期心跳续租；续租失败即认定执行权丢失"""
        interval = max(1.0, lease_seconds / 3.0)
        try:
            while True:
                await asyncio.sleep(interval)
                if not await self._renew_lease(task_id, lease_seconds):
                    lease_lost.set()
                    return
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("A2A inbound task[%s] lease renewal error: %s", task_id, exc)
            lease_lost.set()

    async def _consume_chat(
            self,
            session_id: str,
            text: str,
    ) -> Tuple[str, str]:
        """消费 chat 生成器至终态，返回 (最终消息, 错误信息)"""
        final_message = ""
        async for event in self._agent_service.chat(
                session_id=session_id, message=text,
        ):
            if isinstance(event, MessageEvent) and getattr(event, "is_final", False):
                final_message = event.message or ""
            elif isinstance(event, ErrorEvent):
                return final_message, event.error or "Agent 执行失败"
        if not final_message:
            return "", "Bot 未产出最终消息"
        return final_message, ""

    async def _stop_session(self, session_id: str) -> None:
        if not session_id:
            return
        try:
            await self._agent_service.stop_session(session_id)
        except Exception as exc:
            logger.warning("inbound task failed to stop session[%s]: %s", session_id, exc)

    # ==================== 内部：数据访问 ====================

    async def _load_task(self, task_id: str) -> Optional[A2AInboundTask]:
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.get_task(task_id)

    async def _claim(
            self,
            task_id: str,
            lease_seconds: int,
    ) -> Optional[A2AInboundTask]:
        now = utc_now()
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.claim_task(
                task_id,
                self._worker_id,
                now,
                now + timedelta(seconds=lease_seconds),
            )

    async def _renew_lease(self, task_id: str, lease_seconds: int) -> bool:
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.renew_lease(
                task_id,
                self._worker_id,
                utc_now() + timedelta(seconds=lease_seconds),
            )

    async def _finish(
            self,
            task_id: str,
            status: A2AInboundTaskStatus,
            result_text: Optional[str] = None,
            error_code: Optional[str] = None,
            error_message: Optional[str] = None,
            from_statuses=("running",),
            claimed_by: Optional[str] = None,
    ) -> bool:
        async with self._uow_factory() as uow:
            return await uow.a2a_inbound.finish_task(
                task_id, status.value, utc_now(),
                result_text=result_text,
                error_code=error_code,
                error_message=error_message,
                from_statuses=from_statuses,
                claimed_by=claimed_by,
            )

    async def _set_session(self, task_id: str, session_id: str) -> None:
        async with self._uow_factory() as uow:
            await uow.a2a_inbound.set_task_session(task_id, session_id)

    async def _load_run_target(
            self,
            task: A2AInboundTask,
    ) -> Tuple[Optional[BotDescriptor], Optional[BotVersionSnapshot]]:
        """执行前复核：Bot 仍启用且固定版本仍发布"""
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(task.bot_id)
            if bot is None or bot.status is not BotStatus.ACTIVE:
                return None, None
            if not task.bot_version_id:
                return None, None
            version = await uow.bot.get_version(task.bot_version_id)
            if (
                    version is None
                    or version.bot_id != bot.id
                    or version.status != _PINNABLE_VERSION_STATUS
            ):
                return None, None
            try:
                BotRuntimeProfile.from_records(bot, version)
            except ValueError:
                return None, None
        return bot, version

    # ==================== 内部：开关/防护/权限 ====================

    async def _check_rate_limit(self, client_id: str) -> None:
        """客户端级限流：Redis 固定窗口优先，故障时退到进程内令牌桶

        边界说明：
        - Redis 可用时以 Redis 计数为准（多副本一致）；
        - 入站路径上的 Redis 操作受端到端总预算约束（INCR+EXPIRE 共用一个
          deadline）：依赖变慢/超时时立即降级，请求线程不会被 10s 连接超时
          与重试链拖住；
        - Redis 不可用/超预算/未配置时，不能无限放行，改用本进程令牌桶
          （近似限流）：多副本各自独立计数，集群整体上限约为
          “单副本阈值 × 副本数”，这是可用性优先下的已知近似；
        - 降级会递增 `a2a_inbound_rate_limit_fallback_total{reason=...}`，
          其中 budget_exceeded 明确区分“超预算降级”与“未配置”。
        """
        limit = get_settings().a2a_inbound_rate_limit_per_minute
        if limit <= 0:
            return
        if self._redis is None:
            self._enforce_local_rate_limit(client_id, "redis_not_configured")
            return
        budget = max(float(get_settings().a2a_inbound_redis_budget_seconds), 0.0)
        deadline = time.monotonic() + budget
        minute = int(time.time() // 60)
        key = f"a2a:inbound:rl:{client_id}:{minute}"
        try:
            count = int(await self._redis_within_budget(
                lambda: self._redis.incr(key), deadline,
            ))
            if count == 1:
                await self._redis_within_budget(
                    lambda: self._redis.expire(key, 65), deadline,
                )
            if count > limit:
                raise A2AInboundError(
                    429, "A2A_RATE_LIMITED",
                    "请求过于频繁，请稍后重试", retryable=True,
                )
        except A2AInboundError:
            raise
        except (asyncio.TimeoutError, TimeoutError):
            logger.warning(
                "inbound rate limit Redis exceeded end-to-end budget (%.2fs), degrading to in-process fallback", budget,
            )
            self._enforce_local_rate_limit(client_id, "budget_exceeded")
        except Exception as exc:
            logger.warning("inbound rate limit Redis unavailable, degrading to in-process fallback: %s", exc)
            self._enforce_local_rate_limit(client_id, "redis_unavailable")

    async def _redis_within_budget(self, operation, deadline: float):
        """在入站总预算内执行一次 Redis 操作（超预算抛 TimeoutError）

        operation 用可调用对象而非协程：deadline 已过时不会创建无人 await
        的协程对象（避免 RuntimeWarning: coroutine was never awaited）。
        """
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise asyncio.TimeoutError
        return await asyncio.wait_for(operation(), timeout=remaining)

    def _enforce_local_rate_limit(self, client_id: str, reason: str) -> None:
        """进程内令牌桶兜底：容量 = fallback 每分钟上限，按秒匀速补充"""
        observe_a2a_rate_limit_fallback(reason)
        capacity = max(
            1, get_settings().a2a_inbound_fallback_rate_limit_per_minute,
        )
        now = time.monotonic()
        bucket = self._local_buckets.get(client_id)
        if bucket is None:
            self._local_buckets[client_id] = [float(capacity - 1), now]
            self._prune_local_buckets(now)
            return
        tokens = min(
            float(capacity),
            bucket[0] + (now - bucket[1]) * (capacity / 60.0),
        )
        if tokens < 1.0:
            bucket[0] = tokens
            bucket[1] = now
            raise A2AInboundError(
                429, "A2A_RATE_LIMITED",
                "请求过于频繁，请稍后重试", retryable=True,
            )
        bucket[0] = tokens - 1.0
        bucket[1] = now

    def _prune_local_buckets(self, now: float) -> None:
        if len(self._local_buckets) <= _LOCAL_BUCKET_PRUNE_THRESHOLD:
            return
        stale = [
            key for key, bucket in self._local_buckets.items()
            if now - bucket[1] > _LOCAL_BUCKET_IDLE_SECONDS
        ]
        for key in stale:
            self._local_buckets.pop(key, None)

    def _schedule_purge(self) -> None:
        """机会式清理：每进程每小时最多一次，异步执行不阻塞提交"""
        now = time.monotonic()
        if now - self._last_purge_at < 3600:
            return
        self._last_purge_at = now
        _spawn_background(self._purge_once())

    async def _purge_once(self) -> None:
        retention_before = utc_now() - timedelta(
            days=get_settings().a2a_inbound_task_retention_days,
        )
        try:
            async with self._uow_factory() as uow:
                purged = await uow.a2a_inbound.purge_terminal_tasks(
                    retention_before,
                )
            if purged:
                logger.info("A2A inbound purged expired terminal tasks: %s", purged)
        except Exception as exc:
            logger.warning("A2A inbound expired task cleanup failed: %s", exc)

    async def _require_manage(self, user: User, bot_id: str) -> BotDescriptor:
        async with self._uow_factory() as uow:
            bot = await uow.bot.get_any(bot_id)
            if bot is None:
                raise NotFoundError("Bot not found")
            grants = await uow.bot.list_grants(bot_id)
        if not can_manage_bot(
                bot, user.id, _role_value(user), grants,
        ):
            raise ForbiddenError(
                "You cannot manage the inbound credentials of this Bot: only the owner or members with manage authorization can; contact the owner for authorization or contact a super administrator",
            )
        return bot

    @staticmethod
    def _bot_not_found() -> A2AInboundError:
        return A2AInboundError(404, "A2A_BOT_NOT_FOUND", "Bot 不存在或不可用")

    @staticmethod
    async def _load_runnable_version(
            uow: IUnitOfWork,
            bot: BotDescriptor,
    ) -> BotVersionSnapshot:
        if not bot.active_version_id:
            raise A2AInboundError(
                403, "A2A_BOT_UNAVAILABLE", "Bot 暂无可用版本",
            )
        version = await uow.bot.get_version(bot.active_version_id)
        if (
                version is None
                or version.bot_id != bot.id
                or version.status != _PINNABLE_VERSION_STATUS
        ):
            raise A2AInboundError(
                403, "A2A_BOT_UNAVAILABLE", "Bot 暂无可用版本",
            )
        return version