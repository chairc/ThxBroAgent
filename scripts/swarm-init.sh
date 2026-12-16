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
# Docker Swarm 集群初始化脚本 (swarm-init.ps1 的 Linux 等价实现)
#
# 初始化 Docker Swarm 集群并创建 overlay 网络,为多宿主沙箱调度做准备。
# Manager 节点执行本脚本;Worker 节点按输出的 join 命令加入后,
# SwarmScheduler 会自动把沙箱服务调度到最空闲的节点。
#
# 用法:
#   ./scripts/swarm-init.sh -a 127.0.0.1              # 单机初始化(Manager 兼 Worker)
#   ./scripts/swarm-init.sh -a 192.168.1.100          # 生产环境(指定 Manager IP)
#   ./scripts/swarm-init.sh -a 192.168.1.100 -n web-app-overlay
#
# 参数:
#   -a, --advertise-addr   Manager 对外通信地址(必填,如本机IP)
#   -n, --overlay-network  overlay 网络名(默认 web-app-overlay,
#                          需与 .env 的 SANDBOX_SWARM_NETWORK 一致)
# ============================================================================
set -euo pipefail

ADVERTISE_ADDR=""
OVERLAY_NETWORK="web-app-overlay"

usage() {
    sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
    case "$1" in
        -a|--advertise-addr)
            [ $# -ge 2 ] || { echo "[ERROR] $1 requires a value" >&2; exit 2; }
            ADVERTISE_ADDR="$2"; shift 2 ;;
        -n|--overlay-network)
            [ $# -ge 2 ] || { echo "[ERROR] $1 requires a value" >&2; exit 2; }
            OVERLAY_NETWORK="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "[ERROR] Unknown option: $1" >&2; exit 2 ;;
    esac
done

if [ -z "$ADVERTISE_ADDR" ]; then
    echo "[ERROR] --advertise-addr is required" >&2
    usage >&2
    exit 2
fi

echo "========================================"
echo "  Docker Swarm 集群初始化"
echo "========================================"
echo "Manager 通信地址: ${ADVERTISE_ADDR}"
echo "Overlay 网络: ${OVERLAY_NETWORK}"
echo ""

# 1. 检查 Docker 运行状态
echo "[1/4] 检查 Docker 环境..."
docker info >/dev/null 2>&1 || { echo "[ERROR] Docker 未运行,请先启动 Docker" >&2; exit 1; }
echo "[OK] Docker 正在运行"

# 2. 检查是否已初始化 Swarm
echo ""
echo "[2/4] 检查 Swarm 状态..."
swarm_status=$(docker info --format '{{.Swarm.LocalNodeState}}' 2>/dev/null || true)
if [ "$swarm_status" = "active" ]; then
    echo "[WARN] Swarm 已激活,跳过初始化"
    echo "  当前节点ID: $(docker info --format '{{.Swarm.NodeID}}' 2>/dev/null || true)"
else
    echo "  初始化 Swarm(Manager 模式)..."
    docker swarm init --advertise-addr "$ADVERTISE_ADDR" || { echo "[ERROR] Swarm 初始化失败" >&2; exit 1; }
    echo "[OK] Swarm 已初始化(当前节点为 Manager)"
fi

# 3. 创建 overlay 网络(支持 sandbox 服务名 DNS 解析)
echo ""
echo "[3/4] 创建 overlay 网络..."
existing_network=$(docker network ls --filter "name=^${OVERLAY_NETWORK}$" --format '{{.Name}}' 2>/dev/null || true)
if [ "$existing_network" = "$OVERLAY_NETWORK" ]; then
    echo "[WARN] overlay 网络[${OVERLAY_NETWORK}]已存在,跳过创建"
else
    docker network create -d overlay --attachable "$OVERLAY_NETWORK" \
        || { echo "[ERROR] overlay 网络创建失败" >&2; exit 1; }
    echo "[OK] overlay 网络[${OVERLAY_NETWORK}]已创建"
fi

# 4. 输出 Worker 加入命令
echo ""
echo "[4/4] 获取 Worker 加入令牌..."
worker_token=$(docker swarm join-token worker -q 2>/dev/null || true)

echo ""
echo "========================================"
echo "  Swarm 初始化完成"
echo "========================================"
echo ""
echo "集群信息:"
docker node ls
echo ""
echo "Worker 节点加入命令(在其他沙箱宿主执行):"
echo "  docker swarm join --token ${worker_token} ${ADVERTISE_ADDR}:2377"
echo ""
echo "后续步骤:"
echo "  1. 在 .env 中配置:"
echo "     SANDBOX_SCHEDULER_MODE=swarm"
echo "     SANDBOX_SWARM_NETWORK=${OVERLAY_NETWORK}"
echo "  2. 在所有 Worker 节点构建 sandbox 镜像:"
echo "     cd docker/sandbox && docker build -t sandbox:latest ."
echo "  3. 使用 Swarm 模式部署:"
echo "     docker stack deploy -c docker/docker-stack.yml web-app"
echo ""
echo "查看节点: docker node ls"
echo "查看服务: docker service ls"
echo "移除集群: docker stack rm web-app"
