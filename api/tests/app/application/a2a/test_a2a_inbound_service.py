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

"""A2A 入站服务特征测试（假 UoW/会话/Agent/Redis）"""
import hashlib
import hmac
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.application.a2a.service import A2AInboundError, A2AInboundService
from app.application.errors.exceptions import ForbiddenError, NotFoundError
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
    BotVisibility,
)
from app.domain.identity.models.user import User
from app.domain.sessions.models.event import ErrorEvent, MessageEvent

_SLUG = "demo-bot"
_SEND_PATH = f"/api/a2a/bots/{_SLUG}/message/send"


class _FakeA2ARepo:
    """内存 A2A 入站仓储"""

    def __init__(self) -> None:
        self.clients = {}
        self.secret_hashes = {}
        self.tasks = {}
        self.lock_calls = []
        self.insert_values = []
        self.touched = []
        self.finish_calls = []
        self.deny_claim = False
        self.always_conflict = False
        self.finish_result = True
        self.renew_result = True
        self.reclaimable = []

    async def create_client(self, values):
        client = A2AInboundClient(
            id=values["id"],
            bot_id=values["bot_id"],
            name=values["name"],
            scheme=A2AInboundScheme(values["scheme"]),
            key_id=values["key_id"],
            status=A2AInboundClientStatus(values["status"]),
            created_by=values["created_by"],
            created_at=values["created_at"],
        )
        self.clients[client.id] = client
        self.secret_hashes[client.id] = values["secret_hash"]

    async def get_client_by_key_id(self, key_id):
        for client in self.clients.values():
            if client.key_id == key_id:
                return client
        return None

    async def get_secret_hash(self, client_id):
        return self.secret_hashes.get(client_id, "")

    async def list_clients(self, bot_id):
        return [c for c in self.clients.values() if c.bot_id == bot_id]

    async def revoke_client(self, bot_id, client_id, revoked_at):
        client = self.clients.get(client_id)
        if client is None or client.bot_id != bot_id:
            return False
        if client.status is A2AInboundClientStatus.REVOKED:
            return False
        self.clients[client_id] = client.model_copy(update={
            "status": A2AInboundClientStatus.REVOKED,
            "revoked_at": revoked_at,
        })
        return True

    async def touch_client(self, client_id, used_at):
        self.touched.append(client_id)

    async def acquire_bot_lock(self, bot_id, timeout_ms=3000):
        self.lock_calls.append(bot_id)

    async def get_task(self, task_id):
        return self.tasks.get(task_id)

    async def get_task_by_idempotency(self, bot_id, client_id, client_message_id):
        for task in self.tasks.values():
            if (task.bot_id, task.client_id, task.client_message_id) == (
                    bot_id, client_id, client_message_id,
            ):
                return task
        return None

    async def insert_task(self, values):
        self.insert_values.append(values)
        if self.always_conflict:
            return None, False
        task = A2AInboundTask(**{
            key: value for key, value in values.items()
            if key in A2AInboundTask.model_fields
        })
        self.tasks[task.id] = task
        return task, True

    async def count_active_tasks(self, bot_id):
        active = {
            A2AInboundTaskStatus.QUEUED,
            A2AInboundTaskStatus.RUNNING,
        }
        return sum(
            1 for task in self.tasks.values()
            if task.bot_id == bot_id and task.status in active
        )

    async def claim_task(self, task_id, worker_id, claimed_at, lease_expires_at):
        if self.deny_claim:
            return None
        task = self.tasks.get(task_id)
        if task is None or task.is_terminal:
            return None
        claimed = task.model_copy(update={
            "status": A2AInboundTaskStatus.RUNNING,
            "claimed_by": worker_id,
            "started_at": claimed_at,
            "lease_expires_at": lease_expires_at,
        })
        self.tasks[task_id] = claimed
        return claimed

    async def renew_lease(self, task_id, worker_id, lease_expires_at):
        return self.renew_result

    async def list_reclaimable(self, now, limit=50):
        return list(self.reclaimable)

    async def set_task_session(self, task_id, session_id):
        task = self.tasks.get(task_id)
        if task is not None:
            self.tasks[task_id] = task.model_copy(update={"session_id": session_id})

    async def finish_task(
            self,
            task_id,
            to_status,
            finished_at,
            result_text=None,
            error_code=None,
            error_message=None,
            from_statuses=("running",),
            claimed_by=None,
    ):
        self.finish_calls.append({
            "task_id": task_id,
            "to_status": to_status,
            "result_text": result_text,
            "error_code": error_code,
            "error_message": error_message,
            "from_statuses": tuple(from_statuses),
            "claimed_by": claimed_by,
        })
        if not self.finish_result:
            return False
        task = self.tasks.get(task_id)
        if task is not None:
            update = {
                "status": A2AInboundTaskStatus(to_status),
                "finished_at": finished_at,
            }
            if result_text is not None:
                update["result_text"] = result_text
            if error_code is not None:
                update["error_code"] = error_code
            if error_message is not None:
                update["error_message"] = error_message
            self.tasks[task_id] = task.model_copy(update=update)
        return True

    async def purge_terminal_tasks(self, before):
        return 0

    async def expire_overdue_tasks(
            self, created_before, finished_at, error_code, error_message,
    ):
        return 0


class _FakeBotRepo:
    """内存 Bot 仓储"""

    def __init__(self, bots=None, versions=None, grants=None) -> None:
        self.bots = {bot.id: bot for bot in (bots or [])}
        self.versions = {version.id: version for version in (versions or [])}
        self.grants = dict(grants or {})

    async def get_by_slug(self, slug):
        for bot in self.bots.values():
            if bot.slug == slug:
                return bot
        return None

    async def get_any(self, bot_id):
        return self.bots.get(bot_id)

    async def get_version(self, version_id):
        return self.versions.get(version_id)

    async def list_grants(self, bot_id):
        return self.grants.get(bot_id, [])


class _FakeUow:
    """最小工作单元桩"""

    def __init__(self, bot_repo=None, a2a_repo=None) -> None:
        self.bot = bot_repo or _FakeBotRepo()
        self.a2a_inbound = a2a_repo or _FakeA2ARepo()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeSessionService:
    def __init__(self) -> None:
        self.created = []

    async def create_session(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(id="sess-1")


class _FakeAgentService:
    def __init__(self, events=None) -> None:
        self.events = list(events or [])
        self.chat_calls = []
        self.stopped = []

    async def chat(self, *, session_id, message):
        self.chat_calls.append((session_id, message))
        for event in self.events:
            yield event

    async def stop_session(self, session_id):
        self.stopped.append(session_id)


class _FakeRedis:
    def __init__(self, count=1, fail=False) -> None:
        self.count = count
        self.fail = fail
        self.expire_calls = []

    async def incr(self, key):
        if self.fail:
            raise RuntimeError("redis down")
        return self.count

    async def expire(self, key, seconds):
        self.expire_calls.append((key, seconds))
        return True


def _bot(
        *,
        status=BotStatus.ACTIVE,
        transport=BotTransport.LOCAL,
        active_version_id="v1",
        owner_user_id="owner-1",
):
    return BotDescriptor(
        id="bot-1",
        slug=_SLUG,
        name="Demo Bot",
        description="demo description",
        transport=transport,
        visibility=BotVisibility.PRIVATE,
        status=status,
        owner_user_id=owner_user_id,
        active_version_id=active_version_id,
    )


def _version(status="published"):
    return BotVersionSnapshot(
        id="v1",
        bot_id="bot-1",
        version_no=2,
        status=status,
        config={
            "model": {"name": "model-x"},
            "skill_ids": ["alpha-skill", "beta-skill"],
            "tool_policy": {"allow": ["tool_a", "tool_b"], "deny": [], "max_effect": "read_only"},
        },
    )


def _add_client(
        repo: _FakeA2ARepo,
        *,
        scheme=A2AInboundScheme.BEARER,
        status=A2AInboundClientStatus.ACTIVE,
        key_id="kid-1",
        secret="top-secret",
        client_id="client-1",
):
    client = A2AInboundClient(
        id=client_id,
        bot_id="bot-1",
        name="client",
        scheme=scheme,
        key_id=key_id,
        status=status,
        created_by="owner-1",
    )
    repo.clients[client.id] = client
    repo.secret_hashes[client.id] = hashlib.sha256(secret.encode("utf-8")).hexdigest()
    return client, f"{key_id}.{secret}"


def _task(
        task_id="task-1",
        *,
        status=A2AInboundTaskStatus.QUEUED,
        client_id="client-1",
        message_id="msg-1",
        created_at=None,
        timeout_seconds=300,
):
    return A2AInboundTask(
        id=task_id,
        bot_id="bot-1",
        bot_version_id="v1",
        client_id=client_id,
        client_message_id=message_id,
        status=status,
        request={"text": "hello"},
        timeout_seconds=timeout_seconds,
        created_at=created_at or utc_now(),
    )


def _hmac_headers(
        secret_hash,
        body,
        *,
        key_id="kid-hmac",
        method="POST",
        path=_SEND_PATH,
        timestamp=None,
):
    ts = str(int(time.time()) if timestamp is None else timestamp)
    body_hash = hashlib.sha256(body).hexdigest()
    signing = f"{ts}.{method}.{path}.{body_hash}".encode("utf-8")
    signature = hmac.new(
        bytes.fromhex(secret_hash), signing, hashlib.sha256,
    ).hexdigest()
    return {
        "x-a2a-key-id": key_id,
        "x-a2a-timestamp": ts,
        "x-a2a-signature": signature,
    }


def _build_service(
        *,
        bot=None,
        version=None,
        agent_events=None,
        redis_client=None,
        grants=None,
):
    repo = _FakeA2ARepo()
    bot_repo = _FakeBotRepo(
        bots=[bot or _bot()],
        versions=[version or _version()],
        grants=grants,
    )
    uow = _FakeUow(bot_repo=bot_repo, a2a_repo=repo)
    sessions = _FakeSessionService()
    agent = _FakeAgentService(events=agent_events)
    service = A2AInboundService(
        uow_factory=lambda: uow,
        session_service=sessions,
        agent_service=agent,
        redis_client=redis_client,
    )
    return service, repo, bot_repo, sessions, agent


@pytest.fixture
def captured_spawn(monkeypatch):
    """拦截后台任务创建并收回未等待协程"""
    coros = []

    def _fake_spawn(coro):
        coros.append(coro)

    monkeypatch.setattr(
        "app.application.a2a.a2a_protocol_mixin._spawn_background",
        _fake_spawn,
    )
    yield coros
    for coro in coros:
        coro.close()


# ==================== Agent Card ====================

@pytest.mark.asyncio
async def test_agent_card_derived_from_runtime_profile():
    service, repo, *_ = _build_service()
    _add_client(repo, scheme=A2AInboundScheme.BEARER)
    _add_client(repo, scheme=A2AInboundScheme.HMAC, key_id="kid-2", client_id="client-2")

    card = await service.get_agent_card(_SLUG, "https://example.com/")

    assert card["url"] == f"https://example.com/api/a2a/bots/{_SLUG}"
    assert card["name"] == "Demo Bot"
    assert [s["id"] for s in card["skills"]] == ["alpha-skill", "beta-skill"]
    assert card["x-bot"]["model"] == {"name": "model-x", "source": "bot_version"}
    assert card["x-bot"]["tool_policy"]["enforcement"] == "explicit_allowlist"
    assert card["x-bot"]["inbound_clients"]["active"] == 2
    assert card["x-bot"]["inbound_clients"]["schemes"] == ["bearer", "hmac"]


@pytest.mark.asyncio
async def test_agent_card_inactive_bot_is_not_found():
    service, *_ = _build_service(bot=_bot(status=BotStatus.DISABLED))

    with pytest.raises(A2AInboundError) as exc_info:
        await service.get_agent_card(_SLUG, "https://example.com/")

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "A2A_BOT_NOT_FOUND"


# ==================== 凭证管理 ====================

@pytest.mark.asyncio
async def test_issue_list_revoke_client_keeps_only_secret_hash():
    service, repo, *_ = _build_service()
    owner = User(id="owner-1", username="owner")

    client, token = await service.issue_client(owner, "bot-1", "ci", A2AInboundScheme.BEARER)

    key_id, _, secret = token.partition(".")
    assert key_id == client.key_id
    assert secret
    assert repo.secret_hashes[client.id] == hashlib.sha256(secret.encode("utf-8")).hexdigest()
    assert secret not in repo.secret_hashes[client.id]

    listed = await service.list_clients(owner, "bot-1")
    assert [c.id for c in listed] == [client.id]

    await service.revoke_client(owner, "bot-1", client.id)
    assert repo.clients[client.id].status is A2AInboundClientStatus.REVOKED

    with pytest.raises(NotFoundError):
        await service.revoke_client(owner, "bot-1", client.id)


@pytest.mark.asyncio
async def test_issue_client_requires_manage_permission():
    service, *_ = _build_service()
    stranger = User(id="stranger", username="stranger")

    with pytest.raises(ForbiddenError):
        await service.issue_client(stranger, "bot-1", "ci", A2AInboundScheme.BEARER)


# ==================== 来源认证 ====================

@pytest.mark.asyncio
async def test_submit_message_validates_message_before_auth():
    service, *_ = _build_service()

    with pytest.raises(A2AInboundError) as exc_info:
        await service.submit_message(
            _SLUG, {}, "POST", _SEND_PATH, b"{}", "", "hello",
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "A2A_MESSAGE_INVALID"


@pytest.mark.asyncio
async def test_authenticate_rejects_missing_credentials():
    service, *_ = _build_service()

    with pytest.raises(A2AInboundError) as exc_info:
        await service._authenticate(_SLUG, {}, "POST", _SEND_PATH, b"{}")

    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "A2A_AUTH_MISSING"


@pytest.mark.asyncio
async def test_authenticate_rejects_invalid_secret():
    service, repo, *_ = _build_service()
    _add_client(repo, key_id="kid-1", secret="right")

    headers = {"X-API-Key": "kid-1.wrong"}
    with pytest.raises(A2AInboundError) as exc_info:
        await service._authenticate(_SLUG, headers, "POST", _SEND_PATH, b"{}")

    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "A2A_AUTH_INVALID"


@pytest.mark.asyncio
async def test_authenticate_rejects_revoked_client():
    service, repo, *_ = _build_service()
    _add_client(
        repo, key_id="kid-1", secret="right",
        status=A2AInboundClientStatus.REVOKED,
    )

    with pytest.raises(A2AInboundError) as exc_info:
        await service._authenticate(
            _SLUG, {"Authorization": "Bearer kid-1.right"},
            "POST", _SEND_PATH, b"{}",
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "A2A_CREDENTIAL_REVOKED"


@pytest.mark.asyncio
async def test_authenticate_rejects_bot_slug_mismatch():
    service, repo, *_ = _build_service()
    _add_client(repo, key_id="kid-1", secret="right")

    with pytest.raises(A2AInboundError) as exc_info:
        await service._authenticate(
            "other-bot", {"Authorization": "Bearer kid-1.right"},
            "POST", _SEND_PATH, b"{}",
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "A2A_FORBIDDEN"


@pytest.mark.asyncio
async def test_authenticate_accepts_valid_bearer_and_touches_client():
    service, repo, *_ = _build_service()
    client, token = _add_client(repo, key_id="kid-1", secret="right")

    identity = await service._authenticate(
        _SLUG, {"Authorization": f"Bearer {token}"},
        "POST", _SEND_PATH, b"{}",
    )

    assert identity.client.id == client.id
    assert identity.bot.slug == _SLUG
    assert identity.version.id == "v1"
    assert repo.touched == [client.id]


@pytest.mark.asyncio
async def test_authenticate_accepts_valid_hmac_signature():
    service, repo, *_ = _build_service()
    _add_client(repo, scheme=A2AInboundScheme.HMAC, key_id="kid-hmac", secret="hmac-secret")
    secret_hash = repo.secret_hashes["client-1"]
    body = b'{"message":{"messageId":"m1","parts":[{"text":"hi"}]}}'
    headers = _hmac_headers(secret_hash, body)

    identity = await service._authenticate(_SLUG, headers, "POST", _SEND_PATH, body)

    assert identity.client.id == "client-1"


@pytest.mark.asyncio
async def test_authenticate_rejects_expired_hmac_timestamp():
    service, repo, *_ = _build_service()
    _add_client(repo, scheme=A2AInboundScheme.HMAC, key_id="kid-hmac", secret="hmac-secret")
    secret_hash = repo.secret_hashes["client-1"]
    body = b"{}"
    headers = _hmac_headers(secret_hash, body, timestamp=int(time.time()) - 1000)

    with pytest.raises(A2AInboundError) as exc_info:
        await service._authenticate(_SLUG, headers, "POST", _SEND_PATH, body)

    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "A2A_AUTH_EXPIRED"


# ==================== 幂等与提交 ====================

@pytest.mark.asyncio
async def test_submit_message_idempotent_replay_returns_existing_task(captured_spawn):
    service, repo, *_ = _build_service()
    _, token = _add_client(repo, key_id="kid-1", secret="right")
    existing = _task(status=A2AInboundTaskStatus.COMPLETED)
    repo.tasks[existing.id] = existing
    service._last_purge_at = time.monotonic()

    task, replayed = await service.submit_message(
        _SLUG, {"Authorization": f"Bearer {token}"}, "POST", _SEND_PATH,
        b"{}", "msg-1", "hello",
    )

    assert task.id == existing.id
    assert replayed is True
    assert repo.insert_values == []
    assert captured_spawn == []


@pytest.mark.asyncio
async def test_submit_message_creates_task_and_spawns_execution(captured_spawn):
    service, repo, *_ = _build_service()
    _, token = _add_client(repo, key_id="kid-1", secret="right")
    service._last_purge_at = time.monotonic()

    task, replayed = await service.submit_message(
        _SLUG, {"Authorization": f"Bearer {token}"}, "POST", _SEND_PATH,
        b"{}", "msg-1", "hello",
    )

    assert replayed is False
    assert task.status is A2AInboundTaskStatus.QUEUED
    assert repo.lock_calls == ["bot-1"]
    assert len(repo.insert_values) == 1
    assert repo.insert_values[0]["request"] == {"text": "hello"}
    assert repo.tasks[task.id].bot_version_id == "v1"
    assert len(captured_spawn) == 1


@pytest.mark.asyncio
async def test_submit_message_rejects_when_active_limit_reached(captured_spawn):
    service, repo, *_ = _build_service()
    _, token = _add_client(repo, key_id="kid-1", secret="right")
    for index in range(4):
        repo.tasks[f"t{index}"] = _task(task_id=f"t{index}", message_id=f"m{index}")

    with pytest.raises(A2AInboundError) as exc_info:
        await service.submit_message(
            _SLUG, {"Authorization": f"Bearer {token}"}, "POST", _SEND_PATH,
            b"{}", "msg-new", "hello",
        )

    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "A2A_BOT_OVERLOADED"
    assert repo.insert_values == []
    assert captured_spawn == []


@pytest.mark.asyncio
async def test_get_task_status_hides_other_client_task():
    service, repo, *_ = _build_service()
    _, token = _add_client(repo, key_id="kid-1", secret="right")
    task = _task(task_id="task-1", client_id="other-client")
    repo.tasks[task.id] = task

    with pytest.raises(A2AInboundError) as exc_info:
        await service.get_task_status(
            _SLUG, {"Authorization": f"Bearer {token}"}, "POST",
            f"/api/a2a/bots/{_SLUG}/tasks/get", b"{}", "task-1",
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "A2A_TASK_NOT_FOUND"


# ==================== 执行与回执 ====================

@pytest.mark.asyncio
async def test_execute_task_completes_with_final_message():
    final = MessageEvent(message="final answer", is_final=True)
    service, repo, _bot_repo, sessions, agent = _build_service(agent_events=[final])
    task = _task()
    repo.tasks[task.id] = task

    await service._execute_task(task.id)

    stored = repo.tasks[task.id]
    assert stored.status is A2AInboundTaskStatus.COMPLETED
    assert stored.result_text == "final answer"
    assert stored.session_id == "sess-1"
    assert repo.finish_calls[0]["to_status"] == "completed"
    assert repo.finish_calls[0]["claimed_by"] == service._worker_id
    assert repo.finish_calls[0]["from_statuses"] == ("running",)
    assert sessions.created[0]["origin"] == "inbound"
    assert sessions.created[0]["bot_id"] == "bot-1"
    assert sessions.created[0]["bot_version_id"] == "v1"
    assert agent.chat_calls == [("sess-1", "hello")]


@pytest.mark.asyncio
async def test_execute_task_records_failed_receipt_on_agent_error():
    service, repo, _bot_repo, _sessions, _agent = _build_service(
        agent_events=[ErrorEvent(error="llm failed")],
    )
    task = _task()
    repo.tasks[task.id] = task

    await service._execute_task(task.id)

    stored = repo.tasks[task.id]
    assert stored.status is A2AInboundTaskStatus.FAILED
    assert stored.error_code == "A2A_TASK_FAILED"
    assert stored.error_message == "llm failed"
    assert repo.finish_calls[0]["to_status"] == "failed"


@pytest.mark.asyncio
async def test_execute_task_fails_when_bot_unavailable():
    service, repo, bot_repo, sessions, _agent = _build_service(
        bot=_bot(status=BotStatus.DISABLED),
    )
    task = _task()
    repo.tasks[task.id] = task

    await service._execute_task(task.id)

    stored = repo.tasks[task.id]
    assert stored.status is A2AInboundTaskStatus.FAILED
    assert stored.error_code == "A2A_BOT_UNAVAILABLE"
    assert sessions.created == []
    assert bot_repo.bots["bot-1"].status is BotStatus.DISABLED


@pytest.mark.asyncio
async def test_execute_task_times_out_before_execution_when_deadline_passed():
    service, repo, _bot_repo, sessions, _agent = _build_service()
    task = _task(
        created_at=utc_now() - timedelta(seconds=400),
        timeout_seconds=300,
    )
    repo.tasks[task.id] = task

    await service._execute_task(task.id)

    stored = repo.tasks[task.id]
    assert stored.status is A2AInboundTaskStatus.TIMED_OUT
    assert stored.error_code == "A2A_TASK_TIMED_OUT"
    assert sessions.created == []


@pytest.mark.asyncio
async def test_execute_task_skips_when_claim_denied():
    service, repo, _bot_repo, sessions, _agent = _build_service()
    repo.deny_claim = True
    task = _task()
    repo.tasks[task.id] = task

    await service._execute_task(task.id)

    assert sessions.created == []
    assert repo.finish_calls == []
    assert repo.tasks[task.id].status is A2AInboundTaskStatus.QUEUED


# ==================== 限流 ====================

@pytest.mark.asyncio
async def test_rate_limit_rejects_when_redis_count_exceeds_limit(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "a2a_inbound_rate_limit_per_minute", 1)
    redis = _FakeRedis(count=2)
    service, *_ = _build_service(redis_client=redis)

    with pytest.raises(A2AInboundError) as exc_info:
        await service._check_rate_limit("client-1")

    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "A2A_RATE_LIMITED"


@pytest.mark.asyncio
async def test_rate_limit_falls_back_to_local_bucket_when_redis_unavailable(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "a2a_inbound_rate_limit_per_minute", 60)
    monkeypatch.setattr(get_settings(), "a2a_inbound_fallback_rate_limit_per_minute", 1)
    redis = _FakeRedis(fail=True)
    service, *_ = _build_service(redis_client=redis)

    await service._check_rate_limit("client-1")
    assert "client-1" in service._local_buckets

    with pytest.raises(A2AInboundError) as exc_info:
        await service._check_rate_limit("client-1")

    assert exc_info.value.code == "A2A_RATE_LIMITED"
