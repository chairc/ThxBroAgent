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

"""本地节点桥 —— 桌面连接器(v3-P1最小切片)的云端侧: 在线注册表 + 命令-响应通道

架构(双形态升级方案轨道二, 对标Manus My Computer"云端大脑→本地双手"):
- 桌面EXE经出站WSS连到任一api副本(鉴权后注册), 该副本承担协议桥:
  Redis命令流 → WSS下发节点 / WSS回传结果 → Redis结果流
- 会话侧(LocalNodeSandbox)仅经Redis读写命令与结果, 与节点连接所在副本
  无关——多副本一致性哈希下天然副本无关, 复用项目Redis基建零新增组件

键设计:
- connector:nodes            ZSET  node_id → last_seen(心跳TTL判在线)
- connector:node:{id}        HASH  元数据(user_id/platform/hostname/authorized_dirs)
- connector:cmd:{node_id}    STREAM 待下发命令(桥任务XREAD消费)
- connector:result:{cmd_id}  STREAM 命令结果(等待方XREAD消费, TTL兜底清理)
"""
import asyncio
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from app.infrastructure.storage.redis import get_redis

logger = logging.getLogger(__name__)

# 在线判定: 心跳超过该秒数视为离线(心跳间隔20s, 4倍容错)
NODE_ONLINE_TTL_SECONDS = 90
# 命令默认执行超时(秒, 与shell工具默认对齐)
DEFAULT_CMD_TIMEOUT_SECONDS = 300
# 结果流TTL(秒): 等待方超时放弃后自动清理, 防残留
_RESULT_STREAM_TTL_SECONDS = 600
# 单次XREAD BLOCK上限(毫秒): 必须显著低于Redis客户端socket_timeout(30s),
# 否则客户端读超时先于服务端BLOCK到期触发TimeoutError, 心跳/等待循环失效
_POLL_BLOCK_MAX_MS = 20_000

_CMD_STREAM = "connector:cmd:{node_id}"
_RESULT_STREAM = "connector:result:{cmd_id}"
_NODE_META = "connector:node:{node_id}"
_NODE_INDEX = "connector:nodes"


def _now() -> float:
    return time.time()


class LocalNodeBridge:
    """本地节点桥: 在线注册表维护 + 命令发布/结果等待(纯Redis操作,无状态)"""

    # ── 注册表(WS桥与会话装配共用) ──────────────────────

    async def register(self, node_id: str, user_id: str, meta: Dict[str, Any]) -> None:
        """注册/续期节点在线(WSS连接建立与心跳时调用)

        Args:
            node_id: 节点 ID
            user_id: 用户 ID
            meta: 元数据
        """
        r = get_redis().client
        pipe = r.pipeline()
        pipe.hset(_NODE_META.format(node_id=node_id), mapping={
            "user_id": user_id, **{k: str(v) for k, v in meta.items()},
        })
        pipe.zadd(_NODE_INDEX, {node_id: _now()})
        await pipe.execute()

    async def unregister(self, node_id: str) -> None:
        """节点下线(WSS断开时调用), 保留元数据供重连比对

        Args:
            node_id: 节点 ID
        """
        await get_redis().client.zrem(_NODE_INDEX, node_id)

    async def update_node_dirs(self, node_id: str, authorized_dirs: str) -> None:
        """热更新节点授权目录元数据(S3): 面板set_dirs→dirs_changed上行时调用

        刷新Redis HASH, 下一轮任务装配(_build_local_shell_tool)即读到最新目录
        注入工具提示词; 在途命令不受影响(节点侧按启动时目录集判定, RS4)。

        Args:
            node_id: 节点 ID
            authorized_dirs: 已授权目录
        """
        await get_redis().client.hset(
            _NODE_META.format(node_id=node_id),
            "authorized_dirs", str(authorized_dirs)[:1024],
        )

    async def update_node_mode(self, node_id: str, approval_mode: str) -> None:
        """热更新节点审批模式元数据(AA): 面板set_mode→mode_changed上行时调用

        仅值域合法时写入(空/非法忽略, fail-safe); 会话UI据此禁用宽于面板的
        权限选项——真正的裁决兜底仍在节点侧(帧模式只收紧不放宽)。

        Args:
            node_id: 节点 ID
            approval_mode: 审批模式
        """
        if approval_mode not in ("auto", "confirm", "readonly"):
            return
        await get_redis().client.hset(
            _NODE_META.format(node_id=node_id), "approval_mode", approval_mode,
        )

    async def heartbeat(self, node_id: str) -> None:
        """心跳续期(桥任务周期调用)

        Args:
            node_id: 节点 ID
        """
        await get_redis().client.zadd(_NODE_INDEX, {node_id: _now()})

    async def get_online_node(self, user_id: str) -> Optional[Dict[str, Any]]:
        """取该用户最近心跳的在线节点(最小切片单节点语义;多节点管理随v3-P4)

        Args:
            user_id: 用户 ID
        """
        r = get_redis().client
        members = await r.zrevrange(_NODE_INDEX, 0, -1, withscores=True)
        for node_id, seen in members:
            if _now() - float(seen) > NODE_ONLINE_TTL_SECONDS:
                continue  # 过期心跳视作离线(惰性淘汰)
            meta = await r.hgetall(_NODE_META.format(node_id=node_id))
            if meta.get("user_id") == user_id:
                return {"node_id": node_id, **meta}
        return None

    # ── 命令通道(会话侧发布/等待, WS桥侧消费/回填) ────────

    async def publish_command(
            self,
            node_id: str,
            command: str,
            exec_dir: str,
            timeout_seconds: int = DEFAULT_CMD_TIMEOUT_SECONDS,
            mode: str = "",
            dirs: str = "",
    ) -> str:
        """向节点发布命令, 返回cmd_id(等待方凭此取结果)

        mode/dirs为会话级作用域(W2, 均可缺省=节点默认行为):
        mode仅影响本条命令审批判定(auto/confirm/readonly);
        dirs为授权目录子集(逗号分隔), 节点侧与全局授权目录取交集(只收紧)。

        Args:
            node_id: 节点 ID
            command: 命令
            exec_dir: 执行目录
            timeout_seconds: 超时秒数
            mode: 模式
            dirs: 目录列表
        """
        cmd_id = f"lnc_{uuid.uuid4().hex[:12]}"
        payload: Dict[str, str] = {
            "cmd_id": cmd_id, "command": command,
            "exec_dir": exec_dir, "timeout": str(timeout_seconds),
        }
        if mode:
            payload["mode"] = mode
        if dirs:
            payload["dirs"] = dirs
        await get_redis().client.xadd(_CMD_STREAM.format(node_id=node_id), payload)
        return cmd_id

    async def publish_notify(
            self, user_id: str, event: str, title: str, message: str,
    ) -> bool:
        """向用户在线节点推送桌面通知(S2): 复用命令流通道(kind=notify)

        云端会话终局(done/error)时调用, 节点侧转发壳弹系统通知;
        用户无在线节点时静默跳过(通知为增强能力, 不阻断任何主链路)。

        Returns:
            是否已投递(节点在线)
        """
        try:
            node = await self.get_online_node(user_id)
            if not node:
                return False
            await get_redis().client.xadd(
                _CMD_STREAM.format(node_id=node["node_id"]),
                {"kind": "notify", "event": event, "title": title, "message": message},
            )
            return True
        except Exception as e:
            logger.warning(f"Failed to push desktop notification to user [{user_id}] (degraded, ignored): {e}")
            return False

    async def publish_request_dirs(self, node_id: str, dir_path: str,
                                   session_id: str = "") -> None:
        """向节点发布目录授权请求(AE): 会话工作空间选定未授权目录时,

        经命令流(kind=request_dirs)下发, 节点面板弹确认卡——用户"允许"后
        走S3 set_dirs热更新正式授权(Manus Folder-Scoped语义, 不放宽只收紧
        红线: 未经本地确认的目录永不生效)。

        Args:
            node_id: 节点 ID
            dir_path: 目录路径
            session_id: 会话 ID
        """
        await get_redis().client.xadd(
            _CMD_STREAM.format(node_id=node_id),
            {"kind": "request_dirs", "dir": dir_path[:260], "session_id": session_id[:64]},
        )

    async def read_commands(self, node_id: str, last_id: str, block_ms: int = _POLL_BLOCK_MAX_MS) -> List[tuple]:
        """桥任务读取待下发命令(XREAD BLOCK, 单片≤socket_timeout防客户端读超时)

        Returns:
            [(entry_id, fields)]; entry_id作下轮游标(首轮'$'仅新命令,
            之后必须用返回id续读——'$'每轮重解释会漏掉BLOCK期间积压命令)
        """
        result = await get_redis().client.xread(
            {_CMD_STREAM.format(node_id=node_id): last_id},
            count=10, block=min(block_ms, _POLL_BLOCK_MAX_MS),
        )
        entries: List[tuple] = []
        for _stream, stream_entries in result:
            entries.extend((entry_id, dict(fields)) for entry_id, fields in stream_entries)
        return entries

    async def submit_result(self, cmd_id: str, result: Dict[str, Any]) -> None:
        """桥任务回填节点执行结果

        Args:
            cmd_id: 命令 ID
            result: 结果数据
        """
        r = get_redis().client
        key = _RESULT_STREAM.format(cmd_id=cmd_id)
        await r.xadd(key, result)
        await r.expire(key, _RESULT_STREAM_TTL_SECONDS)

    async def wait_result(self, cmd_id: str, timeout_seconds: int) -> Optional[Dict[str, str]]:
        """等待命令结果(分片XREAD BLOCK轮片直至超时); None=超时(节点离线/执行超时)

        分片上限_POLL_BLOCK_MAX_MS: 长超时(默认300s)单次BLOCK会远超Redis客户端
        socket_timeout触发TimeoutError, 必须切片轮询。

        Args:
            cmd_id: 命令 ID
            timeout_seconds: 超时秒数
        """
        r = get_redis().client
        deadline = _now() + timeout_seconds
        last_id = "0"
        key = _RESULT_STREAM.format(cmd_id=cmd_id)
        while _now() < deadline:
            remaining_ms = max(1000, int((deadline - _now()) * 1000))
            result = await r.xread({key: last_id}, count=1, block=min(remaining_ms, _POLL_BLOCK_MAX_MS))
            for _stream, entries in result:
                for _entry_id, fields in entries:
                    return dict(fields)  # 单命令单结果,首条即终态
        return None


# 模块级单例(无状态纯Redis操作,进程内共享连接池)
bridge = LocalNodeBridge()


async def bridge_loop_to_node(node_id: str, ws_send, ws_recv) -> None:
    """WSS协议桥主循环: Redis命令流→节点 / 节点结果→Redis结果流

    ws_send/ws_recv: 已accept的FastAPI WebSocket的send_json/receive_json
    (以协程传入便于单测注入假通道)。任意一侧断开即由调用方触发下线清理。

    Args:
        node_id: 节点 ID
        ws_send: WebSocket 发送通道
        ws_recv: WebSocket 接收通道
    """
    last_cmd_id = "$"

    async def pump_commands() -> None:
        """Redis命令流 → WSS下发 + 心跳续期(entry_id游标防漏积压命令)"""
        nonlocal last_cmd_id
        while True:
            entries = await bridge.read_commands(node_id, last_cmd_id)
            if not entries:
                await bridge.heartbeat(node_id)
                continue
            for entry_id, cmd in entries:
                last_cmd_id = entry_id
                # kind=notify: 通知帧直接下发(节点转发壳弹系统通知, S2)
                if cmd.get("kind") == "notify":
                    await ws_send({
                        "type": "notify", "event": cmd.get("event", ""),
                        "title": cmd.get("title", ""), "message": cmd.get("message", ""),
                    })
                    continue
                # AE: 目录授权请求帧下发(节点面板确认卡)
                if cmd.get("kind") == "request_dirs":
                    await ws_send({
                        "type": "request_dirs",
                        "dir": cmd.get("dir", ""),
                        "session_id": cmd.get("session_id", ""),
                    })
                    continue
                await ws_send({"type": "cmd", **cmd})

    async def pump_results() -> None:
        """WSS结果 → Redis结果流"""
        while True:
            msg = await ws_recv()
            if msg.get("type") == "result":
                await bridge.submit_result(msg["cmd_id"], msg["result"])
            elif msg.get("type") == "ping":
                await bridge.heartbeat(node_id)
            elif msg.get("type") == "dirs_changed":
                # S3目录热更新上行: 刷新元数据HASH(下一轮装配目录hint最新)
                await bridge.update_node_dirs(
                    node_id, str(msg.get("authorized_dirs") or ""),
                )
            elif msg.get("type") == "mode_changed":
                # AA审批模式热更新上行: 刷新meta(会话UI禁用范围即时同步)
                await bridge.update_node_mode(
                    node_id, str(msg.get("approval_mode") or ""),
                )

    done, pending = await asyncio.wait(
        [asyncio.create_task(pump_commands()), asyncio.create_task(pump_results())],
        return_when=asyncio.FIRST_COMPLETED,
    )
    for task in pending:
        task.cancel()
    for task in done:
        # 传播桥任务异常(调用方统一记录并触发下线清理)
        task.result()