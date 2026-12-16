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

"""会话VNC路由 - WebSocket代理

路由拆分: 从session_routes.py拆出,聚焦VNC WebSocket双向代理职责。
- WS /sessions/{session_id}/vnc: VNC WebSocket代理(双向转发Web<->沙箱VNC)

设计要点:
- 双向转发: 启动两个forward任务(Web->Sandbox + Sandbox->Web),任一完成即关闭
- 协议协商: 支持binary与base64子协议
- 异常隔离: forward任务异常不影响主连接,记录日志后正常关闭
"""
import asyncio
import logging

import websockets
from fastapi import APIRouter, Depends
from starlette.websockets import WebSocket, WebSocketDisconnect
from websockets import ConnectionClosed

from app.application.sessions.lifecycle.service import SessionService
from app.core.security import _ACCESS_TOKEN_TYPE, _validate_token_type
from app.domain.files.services.vnc_tracker import VNCStatusTracker
from app.bootstrap.wiring.sessions import get_session_service
from app.interfaces.http.sessions._session_common import _validate_session_ownership

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["会话模块"])


@router.websocket(
    path="/{session_id}/vnc",
)
async def vnc_websocket(
        websocket: WebSocket,
        session_id: str,
        session_service: SessionService = Depends(get_session_service),
) -> None:
    # 0.认证门禁: 浏览器WebSocket无法携带Authorization头,
    # 与AuthMiddleware的token查询参数回退通道保持一致(?token={access_token})
    # 注意: AuthMiddleware(BaseHTTPMiddleware)对websocket作用域不生效,
    # 本端点必须自行校验,否则VNC代理对所有客户端无差别开放
    """VNC WebSocket 连接

    Args:
        websocket: WebSocket
        session_id: 会话 ID
        session_service: 会话服务
    """
    ws_token = websocket.query_params.get("token", "")
    try:
        ws_user_id = _validate_token_type(ws_token, _ACCESS_TOKEN_TYPE)
    except Exception:
        logger.warning(f"Session [{session_id}] VNC connection authentication failed, rejecting handshake")
        # accept前close → 服务端以403拒绝握手(浏览器语义: 未授权)
        await websocket.close(code=1008, reason="认证令牌缺失或无效")
        return

    # 归属校验: 本人/超管/平台管理员(非超管属主)可连, 写操作不存在于VNC代理
    try:
        await _validate_session_ownership(
            session_service, session_id, ws_user_id,
            allow_cross_user_read=True,
        )
    except Exception:
        logger.warning(f"Session [{session_id}] VNC access denied for user [{ws_user_id}]")
        await websocket.close(code=1008, reason="You cannot access this session")
        return

    # 1.协议协商: 优先binary,次选base64
    protocols_str = websocket.headers.get("sec-websocket-protocol", "")
    protocols = [p.strip() for p in protocols_str.split(",")]

    selected_protocol = None
    if "binary" in protocols:
        selected_protocol = "binary"
    elif "base64" in protocols:
        selected_protocol = "base64"

    logger.info(f"Opening WebSocket connection for session [{session_id}]")
    await websocket.accept(subprotocol=selected_protocol)

    # 混合方案: 标记VNC已连接,AgentTaskRunner据此降低截图频率
    await VNCStatusTracker.set_connected(session_id, True)

    try:
        # 2.建立到沙箱VNC的后端WebSocket连接
        sandbox_vnc_url = await session_service.get_vnc_url(session_id)
        logger.info(f"Establishing VNC backend connection for session [{session_id}]: {sandbox_vnc_url}")

        async with websockets.connect(sandbox_vnc_url) as sandbox_ws:
            # 3.启动双向转发任务: Web->Sandbox + Sandbox->Web
            async def forward_to_sandbox():
                """Web客户端 -> 沙箱VNC方向转发"""
                try:
                    while True:
                        data = await websocket.receive_bytes()
                        await sandbox_ws.send(data)
                except WebSocketDisconnect:
                    logger.info(f"Session [{session_id}] Web->VNC frontend connection closed")
                except Exception as forward_e:
                    logger.error(f"Session [{session_id}] Web->VNC forwarding error: {forward_e}")

            async def forward_from_sandbox():
                """沙箱VNC -> Web客户端方向转发"""
                try:
                    while True:
                        data = await sandbox_ws.recv()
                        await websocket.send_bytes(data)
                except ConnectionClosed:
                    logger.info(f"Session [{session_id}] VNC->Web backend connection closed")
                except Exception as forward_e:
                    logger.error(f"Session [{session_id}] VNC->Web forwarding error: {forward_e}")

            forward_task1 = asyncio.create_task(forward_to_sandbox())
            forward_task2 = asyncio.create_task(forward_from_sandbox())

            # 4.任一方向完成即关闭连接,取消另一方向未完成任务
            done, pending = await asyncio.wait(
                [forward_task1, forward_task2],
                return_when=asyncio.FIRST_COMPLETED,
            )
            logger.info("WebSocket connection closed")

            for task in pending:
                task.cancel()
    except ConnectionError as connection_e:
        logger.error(f"Failed to connect to sandbox environment: {str(connection_e)}")
        await websocket.close(code=1011, reason=f"连接沙箱环境失败: {str(connection_e)}")
    except Exception as e:
        logger.error(f"WebSocket error: {str(e)}")
        await websocket.close(code=1011, reason=f"WebSocket异常: {str(e)}")
    finally:
        # 混合方案: VNC断开时恢复完整截图模式
        await VNCStatusTracker.set_connected(session_id, False)