#!/usr/bin/env python3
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

"""沙箱回调代理(Batch 40 / 方向1: P11 沙箱异步任务通知)

设计目标:
- 监控沙箱内后台任务完成状态,主动 HTTP POST 回调 API
- 替代 API 层轮询,实现"沙箱完成即通知",延迟 < 1s
- 轻量: 纯标准库实现,无外部依赖

== 状态文件契约(生产方: api侧shell_execute async_mode wrapper; 消费方: 本代理) ==
路径: /tmp/task_status/{task_id}.json
字段:
    task_id           任务ID(与文件名一致)
    api_callback_url  API回调端点(如 http://api:8000/api/internal/sandbox/callback)
    result            任务完成结果(生产方写入,出现即触发回调):
                        {success: bool, message: str, data: Any, exit_code: int}
    _callback_retries 本代理维护的重试计数(上限_MAX_RETRIES)

生命周期:
    回调成功           -> 删除状态文件(幂等)
    重试耗尽           -> 移入死信目录 _TASK_DLQ_DIR(保留_DLQ_RETENTION_SECONDS后清理)
    JSON解析失败       -> 删除(非法载荷)
工作流程:
1. API 通过 shell_execute(async_mode=true) 提交命令时,在沙箱创建状态文件
2. 沙箱 exec_command 完成后,向状态文件写入结果
3. callback_agent 轮询 /tmp/task_status/ 目录,发现已完成任务后 HTTP POST 到 API
4. POST 成功后删除状态文件(幂等: 已删除的文件不会重复回调)

部署方式:
- supervisord 配置中新增 callback_agent 进程,随沙箱启动
- 与 supervisord 其他进程(xvfb, chromium, vnc)平级运行

降级策略:
- callback_agent 进程异常退出时,supervisord 自动重启
- API 侧保留 asyncio.Task 降级兜底(回调失败时仍由 API 轮询)
"""
import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

# 任务状态目录
_TASK_STATUS_DIR = Path("/tmp/task_status")
# 回调重试耗尽后的死信目录(S1.3): 保留现场供排障,超期自动清理
_TASK_DLQ_DIR = Path("/tmp/task_status_dlq")
# 死信保留时长(秒)
_DLQ_RETENTION_SECONDS = 24 * 3600
# 轮询间隔(秒)
_POLL_INTERVAL = 1.0
# HTTP 回调超时(秒)
_HTTP_TIMEOUT = 5
# 最大重试次数
_MAX_RETRIES = 3
# 重试间隔(秒)
_RETRY_INTERVAL = 2.0


def ensure_status_dir() -> None:
    """确保任务状态目录与死信目录存在"""
    _TASK_STATUS_DIR.mkdir(parents=True, exist_ok=True)
    _TASK_DLQ_DIR.mkdir(parents=True, exist_ok=True)


def purge_expired_dlq() -> int:
    """清理超过保留时长的死信文件,返回清理数量"""
    if not _TASK_DLQ_DIR.exists():
        return 0

    purged = 0
    now = time.time()
    for dlq_file in _TASK_DLQ_DIR.glob("*.json"):
        try:
            if now - dlq_file.stat().st_mtime > _DLQ_RETENTION_SECONDS:
                dlq_file.unlink(missing_ok=True)
                purged += 1
        except OSError as e:
            print(f"[callback_agent] Failed to purge dead-letter file: {dlq_file}, error={e}")
    return purged


def move_to_dlq(status_file: Path, task_id: str) -> None:
    """将重试耗尽的状态文件移入死信目录(S1.3)

    移动而非删除: 保留任务现场(回调URL/结果/重试次数)供排障,
    超过保留时长后由 purge_expired_dlq 统一清理。
    """
    try:
        dlq_target = _TASK_DLQ_DIR / status_file.name
        # 目标已存在时先移除,保证最新现场覆盖
        dlq_target.unlink(missing_ok=True)
        status_file.rename(dlq_target)
        print(f"[callback_agent] Callback retries exhausted for task [{task_id}], moved to dead-letter directory: {dlq_target}")
    except OSError as e:
        print(f"[callback_agent] Failed to move to dead-letter directory: {status_file}, error={e}")
        status_file.unlink(missing_ok=True)


def send_callback(task_id: str, callback_url: str, payload: dict) -> bool:
    """发送 HTTP 回调到 API

    Args:
        task_id: 任务 ID
        callback_url: API 回调端点 URL
        payload: 回调载荷(含 success/message/data)

    Returns:
        True 表示回调成功
    """
    for attempt in range(_MAX_RETRIES):
        try:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                callback_url,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT) as resp:
                if resp.status == 200:
                    print(f"[callback_agent] Callback succeeded: task_id={task_id}")
                    return True
                else:
                    print(f"[callback_agent] Callback returned non-200: task_id={task_id}, status={resp.status}")
        except urllib.error.URLError as e:
            print(f"[callback_agent] Callback failed (attempt {attempt+1}): task_id={task_id}, error={e}")
        except Exception as e:
            print(f"[callback_agent] Callback exception (attempt {attempt+1}): task_id={task_id}, error={e}")

        if attempt < _MAX_RETRIES - 1:
            time.sleep(_RETRY_INTERVAL)

    print(f"[callback_agent] Callback ultimately failed: task_id={task_id}, retried {_MAX_RETRIES} times")
    return False


def process_completed_tasks() -> int:
    """扫描状态目录,处理已完成但未回调的任务

    Returns:
        本次处理的任务数
    """
    if not _TASK_STATUS_DIR.exists():
        return 0

    processed = 0
    for status_file in _TASK_STATUS_DIR.glob("*.json"):
        try:
            raw = status_file.read_text(encoding="utf-8")
            task_data = json.loads(raw)

            # 检查任务是否已完成(result 字段存在表示已完成)
            if "result" not in task_data:
                continue

            task_id = task_data.get("task_id", status_file.stem)
            callback_url = task_data.get("api_callback_url", "")
            if not callback_url:
                print(f"[callback_agent] Task [{task_id}] has no callback URL, skipped")
                status_file.unlink(missing_ok=True)
                continue

            payload = {
                "task_id": task_id,
                "success": task_data["result"].get("success", False),
                "message": task_data["result"].get("message", ""),
                "data": task_data["result"].get("data"),
                "exit_code": task_data["result"].get("exit_code", -1),
            }

            if send_callback(task_id, callback_url, payload):
                # 回调成功,删除状态文件(幂等)
                status_file.unlink(missing_ok=True)
                processed += 1
            else:
                # 回调失败,保留文件等待下次重试(但标记重试次数)
                retries = task_data.get("_callback_retries", 0) + 1
                if retries >= _MAX_RETRIES:
                    # 重试耗尽: 移入死信目录保留现场(S1.3),不再直接删除
                    move_to_dlq(status_file, task_id)
                else:
                    task_data["_callback_retries"] = retries
                    status_file.write_text(
                        json.dumps(task_data, ensure_ascii=False), encoding="utf-8"
                    )

        except json.JSONDecodeError as e:
            print(f"[callback_agent] Failed to parse status file: {status_file}, error={e}")
            status_file.unlink(missing_ok=True)
        except Exception as e:
            print(f"[callback_agent] Exception while processing status file: {status_file}, error={e}")

    return processed


def main() -> None:
    """主循环: 轮询状态目录,处理已完成任务;每600轮顺带清理过期死信"""
    print("[callback_agent] Starting sandbox callback agent")
    ensure_status_dir()

    loop_count = 0
    while True:
        try:
            count = process_completed_tasks()
            if count > 0:
                print(f"[callback_agent] Processed {count} completed tasks")

            # 死信清理低频执行(约10分钟一次),避免每秒扫描开销
            loop_count += 1
            if loop_count % 600 == 0:
                purged = purge_expired_dlq()
                if purged > 0:
                    print(f"[callback_agent] Purged {purged} expired dead letters")
        except Exception as e:
            print(f"[callback_agent] Main loop exception (continuing): {e}")

        time.sleep(_POLL_INTERVAL)


if __name__ == "__main__":
    main()
