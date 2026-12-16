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
# Linux 部署脚本 (deploy.ps1 的 bash 等效实现)
# 用法:
#   ./deploy.sh               # 生产环境(默认): 前后端全容器化
#   ./deploy.sh development   # 开发环境(后端容器化,前端本地跑)
#
# 说明:
#   - 脚本只校验 .env,绝不覆盖服务器上已修正的 .env
#   - 全量重建镜像(分层缓存,重复执行很快);有停机窗口
# ============================================================================
set -euo pipefail

ENVIRONMENT="${1:-production}"
IS_PROD=false
if [ "$ENVIRONMENT" = "production" ]; then
    IS_PROD=true
fi

API_REPLICAS="${API_REPLICAS:-3}"
COMPOSE_FILES=(-f docker/docker-compose.yml -f docker/docker-compose.prod.yml)

# 仅生产用双compose文件;开发只用base
if [ "$IS_PROD" = "false" ]; then
    COMPOSE_FILES=(-f docker/docker-compose.yml)
fi

# --env-file .env: 编排文件位于 docker/ 子目录,compose v2 只从"项目目录"(docker/)读 .env,
# 根 .env 不再参与 ${...} 插值(REDIS_PASSWORD/NGINX_PROD_CONF/API_PORT 等会回落默认值),
# 故必须显式指定根 .env(脚本约定在仓库根目录执行)
compose() { docker compose --env-file .env "${COMPOSE_FILES[@]}" "$@"; }

echo "========================================"
echo "  ${ENVIRONMENT} Docker Deployment (Linux)"
echo "  Nginx + PgBouncer + ${API_REPLICAS}-API Replicas"
[ "$IS_PROD" = true ] && echo "  + UI Container" || true
echo "========================================"

# 1. 检查Docker运行
echo "[1/8] Checking Docker..."
docker info >/dev/null 2>&1 || { echo "[ERROR] Docker is not running"; exit 1; }
echo "[OK] Docker is running"

# 2. 检查.env(生产强制校验,但不修改)
echo "[2/8] Checking .env..."
if [ ! -f .env ]; then
    if [ "$IS_PROD" = true ]; then
        cp .env.production.example .env
        echo "[ACTION REQUIRED] .env created from template, edit it before next run!"
        exit 1
    else
        cp api/.env.example .env
        echo "[OK] .env created from api/.env.example"
    fi
fi
if [ "$IS_PROD" = true ]; then
    grep -qE '^ENV=production' .env || { echo "[ERROR] .env missing ENV=production"; exit 1; }
    if grep -vE '^\s*#' .env | grep -q 'CHANGE_ME_'; then
        echo "[ERROR] .env still contains CHANGE_ME_* placeholders"; exit 1
    fi
    # 值中不允许反引号(曾因复制markdown导致CORS/回调带`而校验失败)
    if grep -qE '^[A-Z_0-9]+=`' .env; then
        echo "[ERROR] .env values contain backticks, run: sed -i 's/\`//g' .env"; exit 1
    fi
    # 生产校验项快速预检(默认SECRET_KEY会被应用层拒绝启动)
    if grep -qE '^SECRET_KEY=web-app-secret-key-change-in-production' .env; then
        echo "[ERROR] SECRET_KEY is still the built-in default, replace it first"; exit 1
    fi
    echo "[OK] .env validated for production"
else
    echo "[OK] .env exists"
fi

# 沙箱镜像名: 与 .env SANDBOX_IMAGE 保持一致,同一宿主机并行部署多套实例时
# 各自使用独立 tag,避免构建时互相覆盖 sandbox:latest
sandbox_image="$(sed -n 's/^SANDBOX_IMAGE[[:space:]]*=[[:space:]]*//p' .env 2>/dev/null | tail -n1 | tr -d '\r')"
sandbox_image="${sandbox_image:-sandbox:latest}"

# 3. 停止旧服务(先停API,阻止沙箱预热池继续创建)
# 容错: 监控栈等外部容器也挂web-app-network,或沙箱容器仍挂着网络时,down删网络会报
#       active endpoints,但容器已停止删除,up会复用现存网络,不应中断部署
echo "[3/8] Stopping services..."
compose down --remove-orphans || echo "[WARN] Some resources failed to delete during down (network in use by external containers), continuing deployment"

# 4. 清理残留沙箱容器(必须在API停止后清理,否则API预热池会继续创建新沙箱,
#    且会中断正在执行任务的用户沙箱)
# 限域: 仅清理带本项目沙箱归属标签(SANDBOX_LABEL_PREFIX.sandbox.managed=true)的容器,
# 共享Docker主机上其他项目即使使用相同 sandbox-{8位hex} 命名也不会被误删。
# 注意: grep无匹配返回1,须显式容错,否则set -e会终止脚本
echo "[4/8] Cleaning sandbox containers..."
sandbox_label_prefix="$(sed -n 's/^SANDBOX_LABEL_PREFIX[[:space:]]*=[[:space:]]*//p' .env 2>/dev/null | tail -n1 | tr -d '\r')"
sandbox_label_prefix="${sandbox_label_prefix:-web-app}"
sandbox_name_prefix="$(sed -n 's/^SANDBOX_NAME_PREFIX[[:space:]]*=[[:space:]]*//p' .env 2>/dev/null | tail -n1 | tr -d '\r')"
sandbox_name_prefix="${sandbox_name_prefix:-sandbox}"
sandbox_list=$(docker ps -a --filter "label=${sandbox_label_prefix}.sandbox.managed=true" --format "{{.Names}}" \
    | grep -E "^${sandbox_name_prefix}-[0-9a-f]{8}$" || true)
if [ -n "$sandbox_list" ]; then
    echo "$sandbox_list" | xargs docker rm -f
    echo "[OK] Removed sandbox containers"
else
    echo "[OK] No sandbox containers"
fi

# 5. 拉取无构建段的基础镜像(pull_policy: never,本地缺失会启动失败)
echo "[5/8] Ensuring base images..."
for img in redis:7.2.4 postgres:15-alpine nginx:latest searxng/searxng:latest; do
    docker image inspect "$img" >/dev/null 2>&1 || docker pull "$img"
done
echo "[OK] Base images ready"

# 6. 构建镜像(沙箱三层: base月级/runtime周级/app秒级)
echo "[6/8] Building images..."
( cd docker/sandbox
  docker build -f Dockerfile.base    -t sandbox-base:latest .
  docker build -f Dockerfile.runtime -t sandbox-runtime:latest .
  docker build                      -t "${sandbox_image}" . )
docker build -t api:latest ./api
docker build -t pgbouncer:latest ./docker/pgbouncer
if [ "$IS_PROD" = true ]; then
    docker build -t ui:latest --build-arg NEXT_PUBLIC_API_BASE_URL=/api ./ui
fi
echo "[OK] Images built"

# 7. 启动全栈(api-migrate先跑Alembic迁移,健康后nginx/ui再启动)
echo "[7/8] Starting services (${API_REPLICAS} API replicas)..."
compose up -d --scale api="$API_REPLICAS"

# 7.5 nginx配置自检与自愈(根治: nginx容器不重建时绑定旧inode,驻留缺少WebSocket
#     转发头的旧配置,导致VNC远程桌面握手404。
#     根因机制: 单文件bind mount在git pull/reset替换宿主机文件(新inode)后,
#     运行中容器仍挂载旧inode;nginx -s reload重读的仍是旧内容,
#     必须force-recreate容器才能重新绑定宿主机当前文件)
echo "[7.5/8] Verifying nginx config (WebSocket forwarding)..."
if compose exec -T nginx sh -c "nginx -T 2>/dev/null | grep -q 'proxy_set_header Upgrade'"; then
    echo "[OK] nginx WebSocket(Upgrade) forwarding active"
    # 配置文件可能原地更新(同inode)而容器尚未reload,补一次reload确保运行态一致
    if compose exec -T nginx sh -c "nginx -t -q 2>/dev/null"; then
        compose exec -T nginx nginx -s reload 2>/dev/null || true
        echo "[OK] nginx config reloaded"
    fi
else
    # 自愈: 强制重建nginx容器重新绑定宿主机当前配置(reload对旧inode无效)
    echo "[WARN] nginx running config LACKS WebSocket forwarding - VNC remote desktop will fail to connect!" >&2
    echo "[FIX] Force-recreating nginx container to rebind current config files..." >&2
    if compose up -d --force-recreate nginx; then
        sleep 3
        if compose exec -T nginx sh -c "nginx -T 2>/dev/null | grep -q 'proxy_set_header Upgrade'"; then
            echo "[OK] nginx recreated, WebSocket(Upgrade) forwarding active"
        else
            echo "[ERROR] nginx still lacks WebSocket forwarding after recreate!" >&2
            echo "        Check .env NGINX_PROD_CONF target and docker/nginx/conf.d/ content:" >&2
            echo "        docker compose --env-file .env ${COMPOSE_FILES[*]} exec nginx nginx -T | grep -A2 'location /api/'" >&2
        fi
    else
        echo "[ERROR] nginx force-recreate failed, please check docker compose output" >&2
    fi
fi

# 8. 健康检查
echo "[8/8] Waiting for services (approx 60s)..."
sleep 60
compose ps

compose exec -T pgbouncer pg_isready -h 127.0.0.1 -p 5432 -U postgres -q \
    && echo "[OK] PgBouncer healthy" || echo "[WARN] PgBouncer check failed"

if [ "$IS_PROD" = true ]; then
    BASE="http://localhost"
    CURL_FLAGS=(-s)
    if ! grep -qE '^NGINX_PROD_CONF=prod-http\.conf' .env; then
        BASE="https://localhost"
        CURL_FLAGS=(-sk)
    fi
    # 免认证存活探针(详情端点/api/status已要求JWT,部署机无令牌)
    curl "${CURL_FLAGS[@]}" -o /dev/null -w "API: %{http_code}\n" --max-time 10 "$BASE/api/status/live" || true
    curl "${CURL_FLAGS[@]}" -o /dev/null -w "UI:  %{http_code}\n" --max-time 10 "$BASE/" || true

    # 内外网双域名SSO配置验证:
    #   默认来源(内网)应返回可用的 authorize_url;
    #   公网回调从 .env 的 OIDC_REDIRECT_URIS 提取(不硬编码域名),模拟公网来源应返回公网 issuer。
    #   未配置公网 https 回调时为单域名模式,仅提示不报错。
    public_callback=$(grep -E '^OIDC_REDIRECT_URIS=' .env 2>/dev/null \
        | head -1 | cut -d= -f2- | tr ',' '\n' | grep -E '^https://' | head -1)
    sso_default=$(curl "${CURL_FLAGS[@]}" --max-time 10 "$BASE/api/auth/sso/config" 2>/dev/null || true)
    if [ -n "$public_callback" ]; then
        sso_public=$(curl "${CURL_FLAGS[@]}" --max-time 10 \
            "$BASE/api/auth/sso/config?callback_uri=${public_callback}" 2>/dev/null || true)
    else
        sso_public=""
    fi
    if echo "$sso_default" | grep -q 'authorize_url'; then
        echo "[OK] SSO config reachable (default/intranet origin)"
    else
        echo "[WARN] SSO config fetch failed, check API logs"
    fi
    if [ -z "$public_callback" ]; then
        echo "[INFO] Dual-domain SSO not configured (OIDC_REDIRECT_URIS has no https entry), single-domain mode"
    elif echo "$sso_public" | grep -q 'authorize_url'; then
        echo "[OK] Dual-domain SSO: public origin resolved ($public_callback)"
    else
        echo "[WARN] Dual-domain SSO: public origin did NOT resolve"
        echo "       Check .env OIDC_PUBLIC_ORIGINS / OIDC_PUBLIC_ISSUER"
    fi
else
    # 免认证存活探针(详情端点/api/status已要求JWT)
    curl -s -o /dev/null -w "API: %{http_code}\n" --max-time 10 "http://localhost:8000/api/status/live" || true
fi

# SearXNG健康检查(仅COMPOSE_PROFILES启用searxng时执行:
# profile未激活的服务不会启动,对其exec会直接失败;未启用时搜索自动降级Bing兜底)
if grep -qE '^COMPOSE_PROFILES=.*searxng' .env; then
    compose exec -T searxng wget -qO- http://127.0.0.1:8080/healthz >/dev/null \
        && echo "[OK] SearXNG healthy" || echo "[WARN] SearXNG check failed"
else
    echo "[INFO] SearXNG disabled (COMPOSE_PROFILES without searxng), search falls back to Bing"
fi

# 对象存储冒烟测试(用api容器内真实env实测: 上传探针对象+生成预签名地址)
echo "[8/8] Verifying object storage from api container..."
oss_result=$(compose exec -T api python -c "
import asyncio
from app.infrastructure.external.file_storage.factory import get_file_storage
async def t():
    try:
        key = await get_file_storage().health_check()
        print('OK ' + key)
    except Exception as e:
        print(f'FAIL {type(e).__name__} {str(e)[:120]}')
asyncio.run(t())
" 2>/dev/null || echo "FAIL exec_error")
case "$oss_result" in
    OK*)   echo "[OK] object storage reachable (${oss_result%% *})" ;;
    *)     echo "[WARN] object storage check failed: $oss_result"
           echo "       Check: .env OSS_PROVIDER / OSS_ENDPOINT / OSS_ACCESS_KEY / OSS_SECRET_KEY / OSS_BUCKET" ;;
esac

echo ""
echo "========================================"
echo "  ${ENVIRONMENT} Deployment Complete"
echo "========================================"
echo "Logs:   docker compose --env-file .env ${COMPOSE_FILES[*]} logs -f"
echo "Stop:   docker compose --env-file .env ${COMPOSE_FILES[*]} down"
echo "Scale:  docker compose --env-file .env ${COMPOSE_FILES[*]} up -d --scale api=N"
