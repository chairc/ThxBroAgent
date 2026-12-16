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
# 沙箱孤儿容器周期清理脚本 (cleanup-sandbox.ps1 的 Linux 等价实现)
#
# 清理 exited/dead/removing 状态的 sandbox-* 容器,防止容器堆积导致 Docker
# daemon 不稳定。严格匹配 ^sandbox-[0-9a-f]{8}$,不误删镜像构建容器。
#
# 用法:
#   ./scripts/cleanup-sandbox.sh                          # 默认只清理创建超过1小时的
#   ./scripts/cleanup-sandbox.sh --max-age-seconds 0      # 不做年龄过滤
#   ./scripts/cleanup-sandbox.sh --dry-run                # 预演(仅列举不删除)
#   ./scripts/install-cleanup-task.sh                     # 安装 cron 定时任务
# ============================================================================
set -euo pipefail

MAX_AGE_SECONDS=3600
DRY_RUN=false

usage() {
    sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
    case "$1" in
        --max-age-seconds)
            [ $# -ge 2 ] || { echo "[ERROR] --max-age-seconds requires a value" >&2; exit 2; }
            MAX_AGE_SECONDS="$2"; shift 2 ;;
        --dry-run) DRY_RUN=true; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "[ERROR] Unknown option: $1" >&2; exit 2 ;;
    esac
done

if ! [[ "$MAX_AGE_SECONDS" =~ ^[0-9]+$ ]]; then
    echo "[ERROR] --max-age-seconds must be a non-negative integer" >&2
    exit 2
fi

echo "========================================"
echo "  Sandbox Orphan Container Cleanup"
echo "========================================"
echo "  MaxAge: ${MAX_AGE_SECONDS} seconds"
echo "  DryRun: ${DRY_RUN}"
echo "  Time:   $(date '+%Y-%m-%d %H:%M:%S')"
echo ""

# 1. 检查 Docker 是否运行
docker info >/dev/null 2>&1 || { echo "[ERROR] Docker is not running" >&2; exit 1; }

# 2. 列举所有 sandbox-* 容器(包括已停止的)
all_containers=$(docker ps -a --filter "name=sandbox-" \
    --format '{{.Names}}|{{.Status}}|{{.CreatedAt}}' 2>/dev/null || true)

if [ -z "$all_containers" ]; then
    echo "[OK] No sandbox-* containers found"
    exit 0
fi

# 3. 解析并过滤
orphans=()
skipped=()
while IFS='|' read -r name status created_at; do
    [ -n "$name" ] || continue

    # 严格正则: 仅匹配 sandbox-{8位hex}
    if ! [[ "$name" =~ ^sandbox-[0-9a-f]{8}$ ]]; then
        skipped+=("$name (non-matching name pattern)")
        continue
    fi

    # 状态白名单: 只清理 exited/dead/removing,保留 running/paused
    status_lc=$(printf '%s' "$status" | tr '[:upper:]' '[:lower:]')
    case "$status_lc" in
        exited*|dead*|removing*) ;;
        *) skipped+=("$name (status: ${status_lc})"); continue ;;
    esac

    # 年龄过滤(可选);解析失败时不跳过(宁可多清理也不漏清理)
    if [ "$MAX_AGE_SECONDS" -gt 0 ]; then
        if created_ts=$(date -d "$created_at" +%s 2>/dev/null); then
            age=$(( $(date +%s) - created_ts ))
            if [ "$age" -lt "$MAX_AGE_SECONDS" ]; then
                skipped+=("$name (age: $((age / 60))min < $((MAX_AGE_SECONDS / 60))min)")
                continue
            fi
        fi
    fi

    orphans+=("$name")
done <<< "$all_containers"

# 4. 输出扫描结果
echo "Scan Results:"
echo "  Orphaned (will clean): ${#orphans[@]}"
echo "  Skipped:               ${#skipped[@]}"
if [ "${#skipped[@]}" -gt 0 ]; then
    printf '    - %s\n' "${skipped[@]}"
fi
echo ""

if [ "${#orphans[@]}" -eq 0 ]; then
    echo "[OK] No orphaned containers to clean"
    exit 0
fi

if [ "$DRY_RUN" = true ]; then
    echo "[DRY RUN] Would remove ${#orphans[@]} containers:"
    printf '  - %s\n' "${orphans[@]}"
    exit 0
fi

# 5. 执行清理
echo "Cleaning ${#orphans[@]} orphaned containers..."
cleaned=0
failed=0
for name in "${orphans[@]}"; do
    if docker rm -f "$name" >/dev/null 2>&1; then
        echo "  [OK] Removed: $name"
        cleaned=$((cleaned + 1))
    else
        echo "  [FAIL] $name" >&2
        failed=$((failed + 1))
    fi
done

# 6. 输出汇总
echo ""
echo "========================================"
echo "  Cleanup Summary"
echo "========================================"
echo "  Cleaned: ${cleaned}"
echo "  Failed:  ${failed}"
echo "  Time:    $(date '+%Y-%m-%d %H:%M:%S')"

[ "$failed" -eq 0 ]
