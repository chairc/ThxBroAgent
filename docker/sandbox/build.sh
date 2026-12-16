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
# 沙箱镜像构建脚本 (三层: base -> runtime -> app)
# 用法:
#   ./build.sh            # 构建全部三层(base 有缓存则秒级跳过)
#   ./build.sh app        # 仅重建应用层(改沙箱 API 代码后使用)
#   ./build.sh runtime    # 重建 runtime + app
#   ./build.sh base       # 重建全部三层(系统依赖变更时使用)
#   ./build.sh --no-cache # 忽略构建缓存全量重建
#
# 说明:
#   - 必须在 sandbox 目录下执行(脚本会自动 cd 到自身所在目录)
#   - 分层继承: ubuntu:22.04 -> sandbox-base -> sandbox-runtime -> sandbox:latest
# ============================================================================
set -euo pipefail

cd "$(dirname "$0")"

TARGET="all"
NO_CACHE=""
for arg in "$@"; do
    case "$arg" in
        all|app|runtime|base) TARGET="$arg" ;;
        --no-cache) NO_CACHE="--no-cache" ;;
        *) echo "[ERROR] Unknown argument: $arg"; exit 1 ;;
    esac
done

# 构建参数: 仅在 --no-cache 时附加
BUILD_ARGS=()
[ -n "$NO_CACHE" ] && BUILD_ARGS+=("$NO_CACHE")

# 镜像名: 优先取仓库根 .env 的 SANDBOX_IMAGE,同一宿主机并行部署多套实例时
# 各自使用独立 tag,避免构建时互相覆盖 sandbox:latest
IMAGE="$(sed -n 's/^SANDBOX_IMAGE[[:space:]]*=[[:space:]]*//p' ../../.env 2>/dev/null | tail -n1 | tr -d '\r')"
IMAGE="${IMAGE:-sandbox:latest}"

echo "========================================"
echo "  沙箱镜像构建 (target: ${TARGET})"
echo "========================================"

# 1. 检查 Docker 可用
docker info >/dev/null 2>&1 || { echo "[ERROR] Docker is not running"; exit 1; }
echo "[OK] Docker is running"

# 2. 按层构建
build_app() {
    echo "[BUILD] app layer -> ${IMAGE} (秒级, 无网络依赖)"
    docker build "${BUILD_ARGS[@]}" -t "${IMAGE}" .
}

build_runtime() {
    echo "[BUILD] runtime layer -> sandbox-runtime:latest (周级, 3-5分钟)"
    docker build "${BUILD_ARGS[@]}" -f Dockerfile.runtime -t sandbox-runtime:latest .
}

build_base() {
    echo "[BUILD] base layer -> sandbox-base:latest (月级, 8-10分钟, 依赖网络)"
    docker build "${BUILD_ARGS[@]}" -f Dockerfile.base -t sandbox-base:latest .
}

case "$TARGET" in
    app)     build_app ;;
    runtime) build_runtime && build_app ;;
    base)    build_base && build_runtime && build_app ;;
    all)
        # base/runtime 已有镜像时走缓存, 不重复下载系统依赖
        build_base
        build_runtime
        build_app
        ;;
esac

echo "[OK] 沙箱镜像构建完成: ${IMAGE}"
docker images --format '{{.Repository}}:{{.Tag}}  {{.Size}}' \
    | grep -E '^(sandbox-base|sandbox-runtime):latest$|^'"${IMAGE}"'$' || true
