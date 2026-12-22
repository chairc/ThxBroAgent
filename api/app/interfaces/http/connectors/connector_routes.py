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

"""本地节点连接路由(轨道二v3-P1最小切片) - 桌面连接器EXE的WSS接入端点

- WS /connector/ws: 桌面连接器出站连接(鉴权→注册在线→Redis协议桥→下线清理)
- 鉴权与VNC端点同款: 浏览器外客户端可携Authorization头, 两者取其一
- 断开即unregister(会话侧按在线表决定local_shell工具注入与否)
"""
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketDisconnect as StarletteWebSocketDisconnect

from app.core.security import _validate_token_type
from app.bootstrap.wiring.resources import bridge_loop_to_node, get_local_node_bridge

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/connector", tags=["本地节点连接器"])


@router.websocket(path="/ws")
async def connector_ws(websocket: WebSocket) -> None:
    """桌面连接器协议桥入口(多副本安全: 桥仅操作Redis, 与会话副本无关)

    Args:
        websocket: WebSocket
    """
    # 1.认证: Authorization头(EXE客户端)或?token=回退通道, 与既有WS惯例一致
    token = websocket.headers.get("authorization", "").removeprefix("Bearer ").strip() \
        or websocket.query_params.get("token", "")
    try:
        user_id = _validate_token_type(token, "access")
    except Exception:
        logger.warning("Local node connection authentication failed, rejecting handshake")
        await websocket.close(code=1008, reason="认证令牌缺失或无效")
        return

    # 2.握手并等待节点注册帧(node_id/platform/hostname/authorized_dirs)
    await websocket.accept()
    try:
        hello = await websocket.receive_json()
    except Exception:
        return
    if hello.get("type") != "register":
        await websocket.send_json({"type": "error", "message": "首帧必须为register"})
        return
    node_id = str(hello.get("node_id") or "")[:64]
    if not node_id:
        await websocket.send_json({"type": "error", "message": "node_id不能为空"})
        return

    meta = {
        "platform": str(hello.get("platform") or "")[:64],
        "hostname": str(hello.get("hostname") or "")[:128],
        "authorized_dirs": str(hello.get("authorized_dirs") or "")[:1024],
        # 面板审批模式(AA): 会话UI按其禁用更宽选项(节点侧仍兜底裁决)
        "approval_mode": str(hello.get("approval_mode") or "")[:16],
    }
    bridge = get_local_node_bridge()
    await bridge.register(node_id, user_id, meta)
    await websocket.send_json({"type": "registered"})
    logger.info(f"Local node online: node={node_id}, user={user_id}, platform={meta['platform']}")

    # 3.协议桥主循环: 任一方向断开即结束
    try:
        await bridge_loop_to_node(node_id, websocket.send_json, websocket.receive_json)
    except (WebSocketDisconnect, StarletteWebSocketDisconnect, RuntimeError):
        pass  # 节点断连属正常生命周期, 不作错误处理
    except Exception as e:
        logger.warning(f"Local node bridge went offline abnormally: node={node_id}, error={e}")
    finally:
        await bridge.unregister(node_id)
        logger.info(f"Local node offline: node={node_id}")