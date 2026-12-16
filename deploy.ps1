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

<#
.SYNOPSIS
System One-Click Deployment Script
.DESCRIPTION
横向扩展: Nginx负载均衡 + PgBouncer连接池 + 多API副本
Automatically complete Docker image building, service startup, health checks, etc.

.PARAMETER Environment
部署环境: development(默认,后端Docker+前端本地) 或 production(前后端全容器化+HTTPS)
.EXAMPLE
  .\deploy.ps1                              # 开发环境(默认)
  .\deploy.ps1 -Environment production      # 生产环境(前后端+HTTPS)
#>
param(
    [ValidateSet("development", "production")]
    [string]$Environment = "development",
    # Swarm多宿主引导(T3.1): 初始化Swarm管理节点+打sandbox标签+打印worker加入指引。
    # 仅引导集群拓扑;核心栈(api/nginx/pg)仍由compose在管理节点运行,
    # 沙箱跨宿主调度由api侧SANDBOX_SCHEDULER_MODE=swarm启用。
    [switch]$Swarm
)

# 生产环境标志与Compose文件选择
$IsProduction = $Environment -eq "production"
$EnvLabel = if ($IsProduction) { "Production" } else { "Development" }
# 生产环境叠加 docker-compose.prod.yml(新增ui服务+HTTPS+资源限制)
# --env-file .env: 编排文件位于 docker/ 子目录,compose v2 只从"项目目录"(docker/)读 .env,
# 根 .env 不再参与 ${...} 插值(REDIS_PASSWORD/NGINX_PROD_CONF/API_PORT 等会回落默认值),
# 故必须显式指定根 .env(脚本约定在仓库根目录执行)
$ComposeArgs = @("--env-file", ".env", "-f", "docker/docker-compose.yml")
if ($IsProduction) {
    $ComposeArgs += @("-f", "docker/docker-compose.prod.yml")
}

# API副本数量(默认3,可通过环境变量API_REPLICAS覆盖)
$ApiReplicas = if ($env:API_REPLICAS) { $env:API_REPLICAS } else { 3 }

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  ${EnvLabel} Docker Deployment" -ForegroundColor Cyan
Write-Host "  Nginx + PgBouncer + ${ApiReplicas}-API Replicas" -ForegroundColor Cyan
if ($IsProduction) {
    Write-Host "  + UI Container + HTTPS (Production)" -ForegroundColor Cyan
}
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check if Docker is running
Write-Host "[1/11] Checking Docker environment..." -ForegroundColor Yellow
try {
    docker info > $null 2>&1
    Write-Host "[OK] Docker is running" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Docker is not running, please start Docker Desktop first" -ForegroundColor Red
    exit 1
}

# 2. Check .env file (dev: api/.env.example, prod: .env.production.example)
Write-Host ""
Write-Host "[2/11] Checking .env configuration..." -ForegroundColor Yellow
$EnvTemplate = if ($IsProduction) { ".env.production.example" } else { "api/.env.example" }
if (-Not (Test-Path ".env")) {
    Write-Host "[WARN] .env file not found, creating from ${EnvTemplate}..." -ForegroundColor Yellow
    Copy-Item $EnvTemplate ".env"
    Write-Host "[OK] .env file created, please modify the configuration as needed" -ForegroundColor Green
    if ($IsProduction) {
        Write-Host "[ACTION REQUIRED] Edit .env and replace all CHANGE_ME_* placeholders before continuing!" -ForegroundColor Red
    }
} else {
    Write-Host "[OK] .env file exists" -ForegroundColor Green
    # 生产环境校验: 确认ENV=production,防止误用开发配置部署到生产
    # (?m)多行模式: -Raw读入为单字符串,^需按行锚定(首行为注释时行首锚才可靠命中)
    if ($IsProduction) {
        $envContent = Get-Content ".env" -Raw
        if ($envContent -notmatch "(?m)^ENV\s*=\s*production") {
            Write-Host "[ERROR] .env does not have ENV=production! Production deployment requires ENV=production." -ForegroundColor Red
            Write-Host "        Please copy .env.production.example to .env and fill in production values." -ForegroundColor Yellow
            exit 1
        }
        # 校验占位符是否已替换(防止误用模板值部署;仅检查非注释行,注释中提及占位符字样不误报)
        $envActiveLines = (Get-Content ".env") | Where-Object { $_ -notmatch '^\s*#' }
        if (($envActiveLines -join "`n") -match "CHANGE_ME_") {
            Write-Host "[ERROR] .env still contains CHANGE_ME_* placeholders! Replace them with real production values." -ForegroundColor Red
            exit 1
        }
        Write-Host "[OK] .env validated for production (ENV=production, no placeholders)" -ForegroundColor Green
    }
}

# 沙箱镜像名: 与 .env SANDBOX_IMAGE 保持一致,同一宿主机并行部署多套实例时
# 各自使用独立 tag,避免构建时互相覆盖 sandbox:latest
$SandboxImageLine = Get-Content ".env" | Where-Object { $_ -match '^SANDBOX_IMAGE\s*=' } | Select-Object -Last 1
$SandboxImage = if ($SandboxImageLine) { ($SandboxImageLine -split '=', 2)[1].Trim() } else { "sandbox:latest" }
if (-not $SandboxImage) { $SandboxImage = "sandbox:latest" }

# 2.4 Swarm多宿主引导(T3.1, 可选: -Swarm开关)
# 前置: 各worker节点 /etc/docker/daemon.json 配置 {"default-pids-limit": 512}
# (Swarm services API不支持pids_limit,由节点级默认值提供沙箱pids上限)
if ($Swarm) {
    Write-Host ""
    Write-Host "[2.4/11] Bootstrapping Docker Swarm (manager node)..." -ForegroundColor Yellow
    $swarmActive = docker info --format "{{.Swarm.LocalNodeState}}" 2>$null
    if ($swarmActive -ne "active") {
        docker swarm init 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] Swarm initialized on this node (manager)" -ForegroundColor Green
        } else {
            Write-Host "[ERROR] docker swarm init failed" -ForegroundColor Red
            exit 1
        }
    } else {
        Write-Host "[OK] Swarm already active" -ForegroundColor Green
    }
    # 管理节点打sandbox标签(placement约束锚点,worker节点加入后需各自执行)
    docker node update --label-add sandbox=true $(docker node ls --format "{{.ID}}" | Select-Object -First 1) 2>&1 | Out-Null
    Write-Host "[OK] Manager labeled sandbox=true" -ForegroundColor Green
    # 创建沙箱overlay网络(attachable: API容器可动态接入;幂等,已存在则跳过)
    $overlayNet = "sandbox-net"
    $netExists = docker network ls --filter name="^${overlayNet}$" --format "{{.Name}}" 2>$null
    if (-not $netExists) {
        docker network create -d overlay --attachable $overlayNet 2>&1 | Out-Null
        Write-Host "[OK] Overlay network '${overlayNet}' created (attachable)" -ForegroundColor Green
    } else {
        Write-Host "[OK] Overlay network '${overlayNet}' already exists" -ForegroundColor Green
    }
    Write-Host ""
    Write-Host "  Next steps for worker hosts:" -ForegroundColor Cyan
    Write-Host "  1. On each worker: configure /etc/docker/daemon.json with {`"default-pids-limit`": 512} and restart docker" -ForegroundColor White
    $joinCmd = docker swarm join-token worker --format "{{.JoinToken}}" 2>$null
    $managerIp = (docker node inspect self --format "{{.Status.Addr}}" 2>$null)
    Write-Host "  2. On each worker: docker swarm join --token $joinCmd ${managerIp}:2377" -ForegroundColor White
    Write-Host "  3. On each worker: build sandbox image (same repo) or pull from shared registry" -ForegroundColor White
    Write-Host "  4. Label workers: docker node update --label-add sandbox=true <NODE>" -ForegroundColor White
    Write-Host "  5. Connect API containers to overlay: docker network connect ${overlayNet} <api-container>" -ForegroundColor White
    Write-Host "  6. Set .env: SANDBOX_SCHEDULER_MODE=swarm + SANDBOX_SWARM_NETWORK=${overlayNet}, then redeploy" -ForegroundColor White
    Write-Host "     (Rollback anytime: SANDBOX_SCHEDULER_MODE=standalone)" -ForegroundColor Gray
    Write-Host ""
}

# 2.5 Clean up old containers FIRST (stop API before cleaning sandboxes)
# 顺序修复: 原顺序先清沙箱后停API,API仍会通过预热池创建新沙箱导致清理无效。
# 正确顺序: 先docker compose down停止API(阻止新沙箱创建),再清理残留沙箱。
Write-Host ""
Write-Host "[2.5/11] Stopping services and cleaning up old containers..." -ForegroundColor Yellow
docker compose @ComposeArgs down --remove-orphans 2>&1 | Out-Null
Write-Host "[OK] Old containers cleaned up" -ForegroundColor Green

# 3. Clean up ALL sandbox containers (API已停止,清理预热池+崩溃残留)
# 预热池创建的sandbox-*是running状态,API停止后成为孤儿,必须全量清理避免堆积
Write-Host ""
Write-Host "[3/11] Cleaning up ALL sandbox containers (post-shutdown)..." -ForegroundColor Yellow
# 限域: 仅清理带本项目沙箱归属标签的容器,避免共享Docker主机误删其他项目同名容器
$SandboxLabelPrefix = "web-app"
$SandboxNamePrefix = "sandbox"
$labelLine = Select-String -Path ".env" -Pattern '^\s*SANDBOX_LABEL_PREFIX\s*=\s*(.+?)\s*$' -ErrorAction SilentlyContinue | Select-Object -Last 1
if ($labelLine) { $SandboxLabelPrefix = $labelLine.Matches[0].Groups[1].Value.Trim().Trim('"') }
$nameLine = Select-String -Path ".env" -Pattern '^\s*SANDBOX_NAME_PREFIX\s*=\s*(.+?)\s*$' -ErrorAction SilentlyContinue | Select-Object -Last 1
if ($nameLine) { $SandboxNamePrefix = $nameLine.Matches[0].Groups[1].Value.Trim().Trim('"') }
$allSandboxes = docker ps -a --filter "label=$SandboxLabelPrefix.sandbox.managed=true" --format "{{.Names}}" 2>$null
if ($allSandboxes) {
    # 严格正则过滤: 仅匹配 {SANDBOX_NAME_PREFIX}-{8位hex},避免误删沙箱镜像构建容器
    $sandboxList = $allSandboxes -split "`n" | Where-Object { $_ -match "^$([regex]::Escape($SandboxNamePrefix))-[0-9a-f]{8}$" } | ForEach-Object { $_.Trim() } | Where-Object { $_ }
    if ($sandboxList) {
        $runningCount = ($sandboxList | Where-Object {
            (docker inspect --format "{{.State.Status}}" $_ 2>$null) -eq "running"
        }).Count
        Write-Host "  Found $($sandboxList.Count) sandbox containers (running: $runningCount)" -ForegroundColor Gray
        $sandboxList | ForEach-Object {
            docker rm -f $_ 2>&1 | Out-Null
        }
        Write-Host "[OK] $($sandboxList.Count) sandbox containers removed (including running pre-warmed)" -ForegroundColor Green
    } else {
        Write-Host "[OK] No sandbox containers matched strict name pattern" -ForegroundColor Green
    }
} else {
    Write-Host "[OK] No sandbox containers found" -ForegroundColor Green
}

# 4. Build Sandbox image (S3.3 三层镜像: base(月级)/runtime(周级)/app(日级,秒级构建))
Write-Host ""
Write-Host "[4/11] Building Sandbox image (layered: base -> runtime -> app)..." -ForegroundColor Yellow
Write-Host "Layers: base(OS+Chrome+fonts, rare rebuild) / runtime(Python deps) / app(code, seconds)" -ForegroundColor Gray

Push-Location docker/sandbox

# 4.1 基础层: Ubuntu+系统工具+Python3.10+Node+Chromium+中文字体+LibreOffice (缓存命中时秒级跳过)
docker build -f Dockerfile.base -t sandbox-base:latest .
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Sandbox base layer build failed, please check logs" -ForegroundColor Red
    Pop-Location
    exit 1
}

# 4.2 运行时层: Python科学栈+文档处理依赖 (仅requirements.txt变更时重建)
docker build -f Dockerfile.runtime -t sandbox-runtime:latest .
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Sandbox runtime layer build failed, please check logs" -ForegroundColor Red
    Pop-Location
    exit 1
}

# 4.3 应用层: 本仓库FastAPI代码+supervisord配置 (代码变更秒级重建)
docker build -t $SandboxImage .
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Sandbox app layer build failed, please check logs" -ForegroundColor Red
    Pop-Location
    exit 1
}
Pop-Location

Write-Host "[OK] Sandbox image built successfully (layered)" -ForegroundColor Green

# 5. Build API image (普通构建,Docker自动检测文件变化重建变更层,既保证代码一致又避免网络问题)
Write-Host ""
Write-Host "[5/11] Building API image..." -ForegroundColor Yellow

Push-Location api
docker build -t api:latest .
Pop-Location

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] API image build failed, please check logs" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] API image built successfully" -ForegroundColor Green

# 6. Build PgBouncer image (连接池代理,基于postgres:15-alpine构建)
Write-Host ""
Write-Host "[6/11] Building PgBouncer image..." -ForegroundColor Yellow
Write-Host "This includes: PgBouncer + envsubst config template + non-root execution" -ForegroundColor Gray

Push-Location docker/pgbouncer
docker build -t pgbouncer:latest .
Pop-Location

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] PgBouncer image build failed, please check logs" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] PgBouncer image built successfully" -ForegroundColor Green

# 7.5 Build UI image (生产环境专用: 前端Next.js容器化)
if ($IsProduction) {
    Write-Host ""
    Write-Host "[6.5/11] Building UI image (Production frontend)..." -ForegroundColor Yellow
    Write-Host "This includes: Next.js standalone build, NEXT_PUBLIC_API_BASE_URL=/api" -ForegroundColor Gray

    Push-Location ui
    docker build -t ui:latest --build-arg NEXT_PUBLIC_API_BASE_URL=/api .
    Pop-Location

    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] UI image build failed, please check logs" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] UI image built successfully" -ForegroundColor Green
}

# 8. Start services (--scale api=N 实现多副本水平扩展; 生产叠加prod.yml)
Write-Host ""
Write-Host "[7/11] Starting all services (${ApiReplicas} API replicas)..." -ForegroundColor Yellow

docker compose @ComposeArgs up -d --scale api=$ApiReplicas

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Service startup failed, please check logs" -ForegroundColor Red
    exit 1
}

if ($IsProduction) {
    Write-Host "[OK] Service startup command executed (${ApiReplicas} API replicas + Nginx(HTTPS) + PgBouncer + UI)" -ForegroundColor Green
} else {
    Write-Host "[OK] Service startup command executed (${ApiReplicas} API replicas + Nginx + PgBouncer)" -ForegroundColor Green
}

# 8.5 nginx配置自检与自愈(根治: nginx容器不重建时绑定旧inode,驻留缺少WebSocket
#     转发头的旧配置,导致VNC远程桌面握手404。
#     根因机制: 单文件bind mount在git pull/reset替换宿主机文件(新inode)后,
#     运行中容器仍挂载旧inode;nginx -s reload重读的仍是旧内容,
#     必须force-recreate容器才能重新绑定宿主机当前文件)
Write-Host ""
Write-Host "[8.5/11] Verifying nginx config (WebSocket forwarding)..." -ForegroundColor Yellow
$NginxWsCheck = "nginx -T 2>/dev/null | grep -c 'proxy_set_header Upgrade'"

$wsHeaderCount = docker compose @ComposeArgs exec -T nginx sh -c $NginxWsCheck 2>$null
if ($wsHeaderCount -gt 0) {
    Write-Host "[OK] nginx WebSocket(Upgrade) forwarding active" -ForegroundColor Green
    # 配置文件可能原地更新(同inode)而容器尚未reload,补一次reload确保运行态一致
    docker compose @ComposeArgs exec -T nginx nginx -s reload 2>$null | Out-Null
} else {
    # 自愈: 强制重建nginx容器重新绑定宿主机当前配置(reload对旧inode无效)
    Write-Host "[WARN] nginx running config LACKS WebSocket forwarding - VNC远程桌面将无法连接!" -ForegroundColor Yellow
    Write-Host "[FIX] Force-recreating nginx container to rebind current config files..." -ForegroundColor Yellow
    docker compose @ComposeArgs up -d --force-recreate nginx 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] nginx force-recreate failed, please check docker compose output" -ForegroundColor Red
    } else {
        Start-Sleep -Seconds 3
        $wsHeaderCount = docker compose @ComposeArgs exec -T nginx sh -c $NginxWsCheck 2>$null
        if ($wsHeaderCount -gt 0) {
            Write-Host "[OK] nginx recreated, WebSocket(Upgrade) forwarding active" -ForegroundColor Green
        } else {
            Write-Host "[ERROR] nginx still lacks WebSocket forwarding after recreate!" -ForegroundColor Red
            Write-Host "        Check .env NGINX_PROD_CONF target and docker/nginx/conf.d/ content:" -ForegroundColor Red
            Write-Host "        docker compose --env-file .env -f docker/docker-compose.yml exec nginx nginx -T | grep -A2 'location /api/'" -ForegroundColor Red
        }
    }
}

# 9. Wait and check service status (增加等待时间,多服务+多副本需要更长启动时间)
Write-Host ""
Write-Host "[8/11] Waiting for services to be ready (approx 60-90 seconds)..." -ForegroundColor Yellow
Start-Sleep -Seconds 60

Write-Host ""
Write-Host "Checking service status..." -ForegroundColor Yellow
docker compose @ComposeArgs ps

# 10. Verify PgBouncer health
Write-Host ""
Write-Host "[9/11] Verifying PgBouncer connection pool..." -ForegroundColor Yellow

try {
    $pgbouncerHealth = docker compose @ComposeArgs exec -T pgbouncer pg_isready -h 127.0.0.1 -p 5432 -U postgres -q 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] PgBouncer is healthy (transaction pool mode, 80 backend connections)" -ForegroundColor Green
    } else {
        Write-Host "[WARN] PgBouncer health check failed: $pgbouncerHealth" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[WARN] PgBouncer health check unavailable" -ForegroundColor Yellow
}

# 11. Verify Nginx + API health (通过Nginx访问API验证负载均衡)
# 生产环境: HTTPS(443) + HTTP→301跳转; 开发环境: HTTP(8000)
Write-Host ""
Write-Host "[10/11] Verifying Nginx gateway and API health..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

if ($IsProduction) {
    # 解析nginx生产模式: prod-http.conf(纯内网80直服) vs prod-ssl.conf(HTTPS,默认)
    $prodEnvRaw = Get-Content ".env" -Raw -ErrorAction SilentlyContinue
    $IsHttpMode = $prodEnvRaw -match "NGINX_PROD_CONF\s*=\s*prod-http\.conf"
    if ($IsHttpMode) {
        $apiHealthUrl = "http://localhost/api/status/live"
        $uiHealthUrl = "http://localhost/"
    } else {
        # 生产环境: 临时跳过SSL证书验证(支持自签名证书或域名未生效场景)
        [System.Net.ServicePointManager]::ServerCertificateValidationCallback = {$true}
        $apiHealthUrl = "https://localhost/api/status/live"
        $uiHealthUrl = "https://localhost/"
    }
} else {
    # 免认证存活探针(详情端点/api/status已要求JWT,部署机无令牌)
    $apiHealthUrl = "http://localhost:8000/api/status/live"
    $uiHealthUrl = $null
}

try {
    $apiResp = Invoke-WebRequest -Uri $apiHealthUrl -TimeoutSec 10 -ErrorAction Stop 2>$null
    if ($apiResp.StatusCode -eq 200) {
        Write-Host "[OK] Nginx gateway is healthy, API is responding through load balancer" -ForegroundColor Green
    } else {
        Write-Host "[WARN] API returned status: $($apiResp.StatusCode)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[WARN] Nginx/API health check via ${apiHealthUrl} unavailable, waiting 15s more..." -ForegroundColor Yellow
    Start-Sleep -Seconds 15
    try {
        $apiResp = Invoke-WebRequest -Uri $apiHealthUrl -TimeoutSec 10 -ErrorAction Stop 2>$null
        if ($apiResp.StatusCode -eq 200) {
            Write-Host "[OK] Nginx gateway is healthy, API is responding through load balancer" -ForegroundColor Green
        } else {
            Write-Host "[WARN] API returned status: $($apiResp.StatusCode)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[WARN] API still unavailable, check logs: docker compose --env-file .env -f docker/docker-compose.yml logs api" -ForegroundColor Yellow
    }
}

# 生产环境: 额外验证前端UI通过HTTPS可访问
if ($IsProduction -and $uiHealthUrl) {
    try {
        $uiResp = Invoke-WebRequest -Uri $uiHealthUrl -TimeoutSec 10 -ErrorAction Stop 2>$null
        if ($uiResp.StatusCode -eq 200) {
            Write-Host "[OK] Frontend UI is healthy and accessible via ${uiHealthUrl}" -ForegroundColor Green
        } else {
            Write-Host "[WARN] Frontend UI returned status: $($uiResp.StatusCode)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[WARN] Frontend UI health check via ${uiHealthUrl} unavailable" -ForegroundColor Yellow
        Write-Host "      Check: docker compose --env-file .env -f docker/docker-compose.yml logs ui" -ForegroundColor Gray
    }
}

# 11. Verify SearXNG health
Write-Host ""
Write-Host "[11/11] Verifying auxiliary services..." -ForegroundColor Yellow

# SearXNG健康检查(仅COMPOSE_PROFILES启用searxng时执行:
# profile未激活的服务不会启动,对其exec会直接失败;未启用时搜索自动降级Bing兜底)
$composeProfiles = ""
if (Test-Path ".env") {
    $composeProfiles = (Get-Content ".env" | Where-Object { $_ -match '^COMPOSE_PROFILES=' }) -join ""
}
if ($composeProfiles -match 'searxng') {
    try {
        $searxResp = docker compose @ComposeArgs exec -T searxng wget -qO- http://127.0.0.1:8080/healthz 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] SearXNG search engine is healthy" -ForegroundColor Green
        } else {
            Write-Host "[WARN] SearXNG health check failed" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[WARN] SearXNG health check unavailable" -ForegroundColor Yellow
        Write-Host "      Service is accessible within Docker network at searxng:8080" -ForegroundColor Gray
    }
} else {
    Write-Host "[INFO] SearXNG disabled (COMPOSE_PROFILES without searxng), search falls back to Bing" -ForegroundColor Gray
}

# Verify Docker image code consistency with local source (保障docker代码与项目代码一致)
Write-Host ""
Write-Host "Verifying Docker image code consistency..." -ForegroundColor Yellow

# 比对关键文件: agent_service.py (本次优化的核心文件)
$localFile = "api\app\application\services\agent_service.py"
$containerFile = "/app/app/application/services/agent_service.py"

if (Test-Path $localFile) {
    $localHash = (Get-FileHash $localFile -Algorithm MD5).Hash
    try {
        $containerHash = docker compose @ComposeArgs exec -T api md5sum $containerFile 2>$null | ForEach-Object { ($_ -split "\s+")[0] }
        if ($containerHash) {
            # Docker内md5sum输出小写,Get-FileHash输出大写,统一比较
            $localHashLower = $localHash.ToLower()
            $containerHashLower = $containerHash.ToLower()
            if ($localHashLower -eq $containerHashLower) {
                Write-Host "[OK] Code consistency verified: agent_service.py matches (MD5: $containerHashLower)" -ForegroundColor Green
            } else {
                Write-Host "[ERROR] Code mismatch! Local=$localHashLower Container=$containerHashLower" -ForegroundColor Red
                Write-Host "        Run: docker compose --env-file .env -f docker/docker-compose.yml build --no-cache api" -ForegroundColor Yellow
            }
        } else {
            Write-Host "[WARN] Could not read container file (API may still be starting)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[WARN] Code consistency check unavailable (docker exec failed)" -ForegroundColor Yellow
    }
} else {
    Write-Host "[WARN] Local file not found: $localFile" -ForegroundColor Yellow
}

# 12. Display deployment summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  ${EnvLabel} Deployment Complete! (Horizontal Scaling)" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
if ($IsProduction) {
    if ($IsHttpMode) {
        Write-Host "Architecture:  User -> Nginx(HTTP 80, Intranet) -> ${ApiReplicas}x API -> PgBouncer -> PostgreSQL" -ForegroundColor Cyan
        Write-Host "                                     -> UI (Next.js)" -ForegroundColor Cyan
        Write-Host "                                     -> Redis" -ForegroundColor Cyan
        Write-Host "                                     -> Docker Socket (sandbox management)" -ForegroundColor Cyan
        Write-Host ""
        Write-Host "Frontend UI:   http://YOUR_DOMAIN (via Nginx HTTP, intranet mode, replace with actual domain)" -ForegroundColor White
        Write-Host "Backend API:   http://YOUR_DOMAIN/api (via Nginx load balancer)" -ForegroundColor White
        Write-Host "API Docs:      http://YOUR_DOMAIN/docs" -ForegroundColor White
        Write-Host ""
        Write-Host "Dual-Domain:   Intranet http://xx.a.com + Public https://xx.b.com (edge nginx)" -ForegroundColor White
        Write-Host "               (.env: OIDC_REDIRECT_URIS dual whitelist + OIDC_PUBLIC_ORIGINS, see deploy guide 7.3/8.4)" -ForegroundColor Gray
        Write-Host "Intranet Mode: NGINX_PROD_CONF=prod-http.conf + ALLOW_INSECURE_SSO=true (allow intranet http callback)" -ForegroundColor White
        Write-Host "               (Single-domain HTTPS: set NGINX_PROD_CONF=prod-ssl.conf, prepare docker/nginx/ssl/*.pem," -ForegroundColor Gray
        Write-Host "                change CORS/SSO callbacks to https://, and set ALLOW_INSECURE_SSO=false)" -ForegroundColor Gray
    } else {
        Write-Host "Architecture:  User -> Nginx(HTTPS 443) -> ${ApiReplicas}x API -> PgBouncer -> PostgreSQL" -ForegroundColor Cyan
        Write-Host "                                 -> UI (Next.js)" -ForegroundColor Cyan
        Write-Host "                                 -> Redis" -ForegroundColor Cyan
        Write-Host "                                 -> Docker Socket (sandbox management)" -ForegroundColor Cyan
        Write-Host ""
        Write-Host "Frontend UI:   https://YOUR_DOMAIN (via Nginx HTTPS, replace with actual domain)" -ForegroundColor White
        Write-Host "Backend API:   https://YOUR_DOMAIN/api (via Nginx load balancer)" -ForegroundColor White
        Write-Host "API Docs:      https://YOUR_DOMAIN/docs" -ForegroundColor White
        Write-Host ""
        Write-Host "SSL Certs:     docker/nginx/ssl/fullchain.pem + docker/nginx/ssl/privkey.pem" -ForegroundColor White
        Write-Host "HTTP->HTTPS:   Enabled (port 80 redirects to 443)" -ForegroundColor White
    }
} else {
    Write-Host "Architecture:  User -> Nginx(LB) -> ${ApiReplicas}x API -> PgBouncer -> PostgreSQL" -ForegroundColor Cyan
    Write-Host "                                     -> Redis" -ForegroundColor Cyan
    Write-Host "                                     -> Docker Socket (sandbox management)" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Backend API:  http://localhost:8000 (via Nginx load balancer)" -ForegroundColor White
    Write-Host "API Docs:     http://localhost:8000/docs" -ForegroundColor White
}
Write-Host ""
Write-Host "Components:" -ForegroundColor Magenta
Write-Host "  Nginx:       Load balancer (token+IP consistent hash, SSE/WebSocket support)" -ForegroundColor White
Write-Host "  PgBouncer:   Connection pool (transaction mode, 80 backend connections)" -ForegroundColor White
Write-Host "  API Replicas: ${ApiReplicas} instances (4 workers each = ${ApiReplicas}x4 = $(${ApiReplicas} * 4) total workers)" -ForegroundColor White
Write-Host "  api-migrate:  Pre-migration service (runs Alembic before API startup)" -ForegroundColor White
Write-Host "  config.yaml:  Bind-mounted (single source of truth, hot-reload on UI config save)" -ForegroundColor White
if ($IsProduction) {
    Write-Host "  UI:          Next.js standalone container (port 3000, /api reverse proxy)" -ForegroundColor White
}
Write-Host ""
Write-Host "Optional - Observability stack (Prometheus + Grafana + node-exporter):" -ForegroundColor Yellow
Write-Host "  docker compose --env-file .env -f docker/monitoring/docker-compose.monitoring.yml up -d prometheus grafana" -ForegroundColor Gray
Write-Host "  Grafana: http://localhost:3001 (admin password in .env GRAFANA_ADMIN_PASSWORD)" -ForegroundColor Gray
Write-Host "  Metrics: http://localhost:8000/api/metrics (intranet only via Nginx ACL)" -ForegroundColor Gray
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Pre-installed Sandbox Dependencies" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Browser:       Chromium" -ForegroundColor White
Write-Host "Python:        3.10 (pandas, numpy, openpyxl, matplotlib, opencv, rembg, etc.)" -ForegroundColor White
Write-Host "Node.js:       24.x LTS" -ForegroundColor White
Write-Host "VNC:           Xvfb + x11vnc + websockify (port 5900)" -ForegroundColor White
Write-Host "CDP:           Chrome DevTools Protocol (port 9222)" -ForegroundColor White
Write-Host "Chinese:       fonts-noto-cjk, zh_CN.UTF-8 locale" -ForegroundColor White
Write-Host ""
Write-Host "========================================" -ForegroundColor Yellow
Write-Host "  SearXNG Search Engine" -ForegroundColor Yellow
Write-Host "========================================" -ForegroundColor Yellow
Write-Host "Strategy:      SearXNG(primary) -> Bing(fallback)" -ForegroundColor White
Write-Host "Engines:       Google, Bing, DuckDuckGo, Wikipedia, Brave" -ForegroundColor White
Write-Host "Language:      zh-CN (default)" -ForegroundColor White
Write-Host ""
if (-Not $IsProduction) {
    Write-Host "Frontend UI:  Start manually in ui/ folder:" -ForegroundColor White
    Write-Host "  cd ui && pnpm install && pnpm dev" -ForegroundColor Gray
    Write-Host ""
    Write-Host "MCP Multimodal: Deploy independently:" -ForegroundColor White
    Write-Host "  cd mcp-multimodal && .\deploy.ps1" -ForegroundColor Gray
    Write-Host ""
}
if ($IsProduction) {
    Write-Host "View logs:   docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml logs -f" -ForegroundColor Gray
    Write-Host "Stop:        docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml down" -ForegroundColor Gray
    Write-Host "Restart:     docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml restart" -ForegroundColor Gray
    Write-Host "Scale API:   docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --scale api=N" -ForegroundColor Gray
} else {
    Write-Host "View logs:   docker compose --env-file .env -f docker/docker-compose.yml logs -f" -ForegroundColor Gray
    Write-Host "Stop:        docker compose --env-file .env -f docker/docker-compose.yml down" -ForegroundColor Gray
    Write-Host "Restart:     docker compose --env-file .env -f docker/docker-compose.yml restart" -ForegroundColor Gray
    Write-Host "Scale API:   docker compose --env-file .env -f docker/docker-compose.yml up -d --scale api=N" -ForegroundColor Gray
}
Write-Host ""
