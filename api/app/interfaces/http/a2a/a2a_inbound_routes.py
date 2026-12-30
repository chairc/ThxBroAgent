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

"""A2A 入站协议路由（U5）

路径按 Bot 独立 base path（api_router 统一挂在 /api 前缀下）：
- `GET  /api/a2a/bots/{slug}/.well-known/agent-card.json`（能力发现）
- `POST /api/a2a/bots/{slug}/message/send`（提交异步任务）
- `POST /api/a2a/bots/{slug}/tasks/get`（轮询任务终态）

开关：`A2A_INBOUND_MODE=off`（默认）时三条路径统一 404，响应体与
`A2A_INBOUND_DISABLED` 错误结构一致，不暴露任何 Bot 信息。

错误结构（机器可读，不使用平台通用 Response 信封）：
```json
{"error": {"code": "...", "message": "...", "retryable": false, "request_id": "..."}}
```
"""
import json
import logging
import uuid
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.application.a2a.service import (
    A2AInboundError,
)
from app.core.features import is_a2a_inbound_enabled, is_failure_card_enabled
from app.bootstrap.wiring.a2a import get_a2a_inbound_service
from app.core.i18n import localize_message, localized
from app.core.i18n.locale import resolve_request_locale
from app.domain.agents.delivery.failure_guidance import inbound_suggestion
from app.core.config import get_settings

logger = logging.getLogger(__name__)
audit_logger = logging.getLogger("bot.audit")

router = APIRouter(prefix="/a2a", tags=["A2A入站"])

# 可替换构造器（测试注入 fake service；生产走 service_dependencies）
_service_factory = get_a2a_inbound_service


def _request_id(request: Request) -> str:
    return (request.headers.get("x-request-id") or uuid.uuid4().hex)[:64]


def _language(request: Request) -> str:
    """本次请求的文案语言（`I18N_MODE=off` 时恒为 legacy 中文）"""
    return resolve_request_locale(
        request.headers.get("X-Locale"), request.headers.get("Accept-Language"),
    )


def _error(
        status_code: int,
        code: str,
        message: str,
        request_id: str,
        retryable: bool = False,
        language: str = "",
) -> JSONResponse:
    error: dict = {
        "code": code,
        "message": localize_message(message, language),
        "retryable": retryable,
        "request_id": request_id,
    }
    # U1: 开关开启时补充"为什么 + 可执行建议"（只增不改；关闭时响应体与现状一致）
    # hint 按调用方请求语言渲染，未声明语言时保持中文
    if is_failure_card_enabled():
        hint, suggested_action = inbound_suggestion(code, language=language)
        error["hint"] = hint
        error["suggested_action"] = suggested_action
    return JSONResponse(
        status_code=status_code,
        content={"error": error},
    )


def _disabled(request_id: str, language: str = "") -> JSONResponse:
    return _error(
        404, "A2A_INBOUND_DISABLED", "A2A inbound is disabled", request_id,
        language=language,
    )


async def _read_limited_body(
        request: Request,
        request_id: str,
) -> Tuple[Optional[bytes], Optional[JSONResponse]]:
    """读取请求体并强制大小上限（chunked 请求也受控）"""
    limit = get_settings().a2a_inbound_max_body_bytes
    language = _language(request)
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > limit:
                return None, _error(
                    413, "A2A_BODY_TOO_LARGE",
                    localized("Request body exceeds the {limit} byte limit", limit=limit),
                    request_id, language=language,
                )
        except ValueError:
            pass
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > limit:
            return None, _error(
                413, "A2A_BODY_TOO_LARGE",
                localized("Request body exceeds the {limit} byte limit", limit=limit),
                request_id, language=language,
            )
    return bytes(chunks), None


def _headers(request: Request) -> Dict[str, str]:
    return {key: value for key, value in request.headers.items()}


def _parse_message(payload: Dict[str, Any]) -> Tuple[str, str]:
    """解析 A2A message：兼容标准 parts 与简化 text 两种写法"""
    message = payload.get("message")
    if isinstance(message, dict):
        message_id = (
            message.get("messageId")
            or message.get("message_id")
            or ""
        )
        parts = message.get("parts") or []
        texts = []
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict) and part.get("text"):
                    texts.append(str(part["text"]))
        return str(message_id), "\n".join(texts)
    if isinstance(message, str):
        message_id = payload.get("messageId") or payload.get("message_id") or ""
        return str(message_id), message
    message_id = payload.get("messageId") or payload.get("message_id") or ""
    text = payload.get("text") or ""
    return str(message_id), str(text)


def _parse_task_id(payload: Dict[str, Any]) -> str:
    return str(
        payload.get("task_id")
        or payload.get("taskId")
        or payload.get("id")
        or ""
    )


@router.get(
    path="/bots/{slug}/.well-known/agent-card.json",
    summary="获取 Bot 的 Agent Card",
    description="能力声明与 bot_versions.config 同源生成；开关关闭时 404",
)
async def get_agent_card(
        slug: str,
        request: Request,
) -> JSONResponse:
    """获取智能体卡片

    Args:
        slug: 标识
        request: 请求对象
    """
    request_id = _request_id(request)
    language = _language(request)
    if not is_a2a_inbound_enabled():
        return _disabled(request_id, language)
    service = await _service_factory()
    try:
        card = await service.get_agent_card(
            slug, base_url=str(request.base_url),
        )
    except A2AInboundError as exc:
        return _error(
            exc.status_code, exc.code, exc.message, request_id, exc.retryable,
            language=language,
        )
    return JSONResponse(status_code=200, content=card)


@router.post(
    path="/bots/{slug}/message/send",
    summary="提交异步任务",
    description="立即返回 task id；幂等键 (bot_id, client_id, messageId)",
)
async def send_message(
        slug: str,
        request: Request,
) -> JSONResponse:
    """提交 A2A 异步消息

    Args:
        slug: 标识
        request: 请求对象
    """
    request_id = _request_id(request)
    language = _language(request)
    if not is_a2a_inbound_enabled():
        return _disabled(request_id, language)
    raw_body, error_response = await _read_limited_body(request, request_id)
    if error_response is not None:
        return error_response
    try:
        payload = json.loads(raw_body or b"{}")
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")
    except (ValueError, UnicodeDecodeError):
        return _error(
            400, "A2A_BAD_REQUEST", "Request body must be a JSON object",
            request_id,
            language=language,
        )

    message_id, text = _parse_message(payload)
    service = await _service_factory()
    try:
        task, replayed = await service.submit_message(
            slug=slug,
            headers=_headers(request),
            method=request.method,
            path=request.url.path,
            raw_body=raw_body or b"",
            client_message_id=message_id,
            text=text,
            request_id=request_id,
        )
    except A2AInboundError as exc:
        audit_logger.info(
            "bot_audit action=a2a_message_reject slug=%s code=%s status=%s "
            "request_id=%s",
            slug, exc.code, exc.status_code, request_id,
        )
        return _error(
            exc.status_code, exc.code, exc.message, request_id, exc.retryable,
            language=language,
        )
    except Exception:
        logger.exception("A2A inbound submit error slug=%s", slug)
        return _error(
            500, "A2A_INTERNAL", "Internal server error", request_id,
            language=language,
        )

    return JSONResponse(
        status_code=202,
        content={
            "task": task.to_public_dict(),
            "idempotent_replay": replayed,
        },
    )


@router.post(
    path="/bots/{slug}/tasks/get",
    summary="轮询任务状态",
    description="只能读取本凭证创建的任务；终态包括 completed/failed/canceled/timed_out",
)
async def get_task(
        slug: str,
        request: Request,
) -> JSONResponse:
    """获取任务

    Args:
        slug: 标识
        request: 请求对象
    """
    request_id = _request_id(request)
    language = _language(request)
    if not is_a2a_inbound_enabled():
        return _disabled(request_id, language)
    raw_body, error_response = await _read_limited_body(request, request_id)
    if error_response is not None:
        return error_response
    try:
        payload = json.loads(raw_body or b"{}")
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object")
    except (ValueError, UnicodeDecodeError):
        return _error(
            400, "A2A_BAD_REQUEST", "Request body must be a JSON object",
            request_id,
            language=language,
        )

    service = await _service_factory()
    try:
        task = await service.get_task_status(
            slug=slug,
            headers=_headers(request),
            method=request.method,
            path=request.url.path,
            raw_body=raw_body or b"",
            task_id=_parse_task_id(payload),
            request_id=request_id,
        )
    except A2AInboundError as exc:
        return _error(
            exc.status_code, exc.code, exc.message, request_id, exc.retryable,
            language=language,
        )
    except Exception:
        logger.exception("A2A inbound query error slug=%s", slug)
        return _error(
            500, "A2A_INTERNAL", "Internal server error", request_id,
            language=language,
        )

    task_view = task.to_public_dict()
    # 失败任务的 message 按调用方请求语言渲染（英文为源，词典为 zh-CN 译文）
    if isinstance(task_view.get("error"), dict):
        task_view["error"]["message"] = localize_message(
            task_view["error"].get("message") or "", language,
        )
    # U1: 失败任务补充"为什么 + 可执行建议"（开关关闭时不加，视图与现状一致）
    # hint 按调用方请求语言渲染，未声明语言时保持中文
    if is_failure_card_enabled() and isinstance(task_view.get("error"), dict):
        hint, suggested_action = inbound_suggestion(
            task_view["error"].get("code", ""), language=language,
        )
        task_view["error"]["hint"] = hint
        task_view["error"]["suggested_action"] = suggested_action
    return JSONResponse(status_code=200, content={"task": task_view})