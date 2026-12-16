#!/usr/bin/env bash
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

# ============================================================================
# 安装沙箱容器清理定时任务 (install-cleanup-task.ps1 的 Linux 等价实现)
#
# 通过当前用户 crontab 注册定时任务,周期执行 cleanup-sandbox.sh,
# 清理 exited/dead/removing 状态的孤儿沙箱容器。
#
# 用法:
#   ./scripts/install-cleanup-task.sh                        # 每60分钟执行
#   ./scripts/install-cleanup-task.sh --interval-minutes 30  # 每30分钟执行
#   ./scripts/install-cleanup-task.sh --max-age-seconds 1800 # 仅清理创建超过30分钟的
#   ./scripts/install-cleanup-task.sh --status               # 查看已安装任务
#   ./scripts/install-cleanup-task.sh --uninstall            # 卸载任务
#
# 说明:
#   - 依赖 cron 服务(crontab 命令);执行用户需有权限访问 Docker
#     (/var/run/docker.sock,通常需加入 docker 组或用 root)
#   - 与 Windows 计划任务不同,cron 无法直接"立即运行",用 --run-now 手动触发
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLEANUP_SCRIPT="${SCRIPT_DIR}/cleanup-sandbox.sh"
TASK_MARKER="# SandboxCleanup (managed by install-cleanup-task.sh)"

INTERVAL_MINUTES=60
MAX_AGE_SECONDS=3600
ACTION="install"

usage() {
    sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
    case "$1" in
        --interval-minutes)
            [ $# -ge 2 ] || { echo "[ERROR] --interval-minutes requires a value" >&2; exit 2; }
            INTERVAL_MINUTES="$2"; shift 2 ;;
        --max-age-seconds)
            [ $# -ge 2 ] || { echo "[ERROR] --max-age-seconds requires a value" >&2; exit 2; }
            MAX_AGE_SECONDS="$2"; shift 2 ;;
        --status) ACTION="status"; shift ;;
        --uninstall) ACTION="uninstall"; shift ;;
        --run-now) ACTION="run"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "[ERROR] Unknown option: $1" >&2; exit 2 ;;
    esac
done

if [ ! -f "$CLEANUP_SCRIPT" ]; then
    echo "[ERROR] cleanup-sandbox.sh not found at: $CLEANUP_SCRIPT" >&2
    exit 1
fi
command -v crontab >/dev/null 2>&1 || {
    echo "[ERROR] crontab not found, please install cron (e.g. apt install cron)" >&2
    exit 1
}

existing="$(crontab -l 2>/dev/null || true)"
filtered=""
if [ -n "$existing" ]; then
    filtered="$(printf '%s\n' "$existing" \
        | grep -vF -e "$TASK_MARKER" -e "$CLEANUP_SCRIPT" || true)"
fi

case "$ACTION" in
    status)
        echo "Installed task (user: $(id -un)):"
        if printf '%s\n' "$existing" | grep -qF -e "$TASK_MARKER" -e "$CLEANUP_SCRIPT"; then
            printf '%s\n' "$existing" | grep -F -e "$TASK_MARKER" -e "$CLEANUP_SCRIPT"
        else
            echo "  (none)"
        fi
        exit 0
        ;;
    run)
        exec bash "$CLEANUP_SCRIPT" --max-age-seconds "$MAX_AGE_SECONDS"
        ;;
    uninstall)
        if [ -n "$filtered" ]; then
            printf '%s\n' "$filtered" | crontab -
        else
            crontab -r 2>/dev/null || true
        fi
        echo "[OK] Scheduled task removed"
        exit 0
        ;;
esac

# 校验参数并生成 cron 时间表达式(分钟粒度)
if ! [[ "$MAX_AGE_SECONDS" =~ ^[0-9]+$ ]]; then
    echo "[ERROR] --max-age-seconds must be a non-negative integer" >&2
    exit 2
fi
if ! [[ "$INTERVAL_MINUTES" =~ ^[0-9]+$ ]] || [ "$INTERVAL_MINUTES" -lt 1 ] || [ "$INTERVAL_MINUTES" -gt 60 ]; then
    echo "[ERROR] --interval-minutes must be between 1 and 60" >&2
    exit 2
fi
if [ "$INTERVAL_MINUTES" -eq 60 ]; then
    CRON_SCHEDULE="0 * * * *"
else
    CRON_SCHEDULE="*/${INTERVAL_MINUTES} * * * *"
fi

CRON_LINE="${CRON_SCHEDULE} bash $(printf '%q' "$CLEANUP_SCRIPT") --max-age-seconds ${MAX_AGE_SECONDS}"

{
    if [ -n "$filtered" ]; then
        printf '%s\n' "$filtered"
    fi
    printf '%s\n' "$TASK_MARKER"
    printf '%s\n' "$CRON_LINE"
} | crontab -

echo "[OK] Scheduled task installed (user: $(id -un))"
echo "  Schedule: every ${INTERVAL_MINUTES} minutes (${CRON_SCHEDULE})"
echo "  Script:   ${CLEANUP_SCRIPT}"
echo "  MaxAge:   ${MAX_AGE_SECONDS} seconds"
echo ""
echo "Management commands:"
echo "  Status:  $0 --status"
echo "  Run now: $0 --run-now"
echo "  Remove:  $0 --uninstall"
