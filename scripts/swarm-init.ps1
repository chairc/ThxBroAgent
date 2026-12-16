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
Docker Swarm 集群初始化脚本
.DESCRIPTION
初始化 Docker Swarm 集群并创建 overlay 网络,为多宿主沙箱调度做准备。
沙箱宿主节点通过 docker swarm join 加入集群后,SwarmScheduler 会自动将
沙箱服务调度到最空闲的节点。
.PARAMETER AdvertiseAddr
Manager 节点对外通信地址(如本机IP 192.168.1.100)
.PARAMETER OverlayNetwork
overlay 网络名(默认 web-app-overlay,需与 .env SANDBOX_SWARM_NETWORK 一致)
.EXAMPLE
# 单机初始化(开发环境,Manager 兼 Worker)
.\swarm-init.ps1 -AdvertiseAddr 127.0.0.1
.EXAMPLE
# 生产环境(指定 Manager IP)
.\swarm-init.ps1 -AdvertiseAddr 192.168.1.100 -OverlayNetwork web-app-overlay
#>

param(
    [Parameter(Mandatory=$true)]
    [string]$AdvertiseAddr,

    [string]$OverlayNetwork = "web-app-overlay"
)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Docker Swarm 集群初始化" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Manager 通信地址: $AdvertiseAddr" -ForegroundColor White
Write-Host "Overlay 网络: $OverlayNetwork" -ForegroundColor White
Write-Host ""

# 1.检查 Docker 运行状态
Write-Host "[1/4] 检查 Docker 环境..." -ForegroundColor Yellow
try {
    docker info > $null 2>&1
    Write-Host "[OK] Docker 正在运行" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Docker 未运行,请先启动 Docker Desktop" -ForegroundColor Red
    exit 1
}

# 2.检查是否已初始化 Swarm
Write-Host ""
Write-Host "[2/4] 检查 Swarm 状态..." -ForegroundColor Yellow
$swarmStatus = docker info --format "{{.Swarm.LocalNodeState}}" 2>$null
if ($swarmStatus -eq "active") {
    Write-Host "[WARN] Swarm 已激活,跳过初始化" -ForegroundColor Yellow
    $nodeId = docker info --format "{{.Swarm.NodeID}}" 2>$null
    Write-Host "  当前节点ID: $nodeId" -ForegroundColor Gray
} else {
    Write-Host "  初始化 Swarm(Manager 模式)..." -ForegroundColor Gray
    docker swarm init --advertise-addr $AdvertiseAddr
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Swarm 初始化失败" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Swarm 已初始化(当前节点为 Manager)" -ForegroundColor Green
}

# 3.创建 overlay 网络(支持 sandbox 服务名 DNS 解析)
Write-Host ""
Write-Host "[3/4] 创建 overlay 网络..." -ForegroundColor Yellow
$existingNetwork = docker network ls --filter "name=$OverlayNetwork" --format "{{.Name}}" 2>$null
if ($existingNetwork -eq $OverlayNetwork) {
    Write-Host "[WARN] overlay 网络[$OverlayNetwork]已存在,跳过创建" -ForegroundColor Yellow
} else {
    docker network create -d overlay --attachable $OverlayNetwork
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] overlay 网络创建失败" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] overlay 网络[$OverlayNetwork]已创建" -ForegroundColor Green
}

# 4.输出 Worker 加入命令
Write-Host ""
Write-Host "[4/4] 获取 Worker 加入令牌..." -ForegroundColor Yellow
$workerToken = docker swarm join-token worker -q 2>$null
$managerIp = $AdvertiseAddr

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Swarm 初始化完成" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "集群信息:" -ForegroundColor Cyan
docker node ls
Write-Host ""
Write-Host "Worker 节点加入命令(在其他沙箱宿主执行):" -ForegroundColor Yellow
Write-Host "  docker swarm join --token $workerToken ${managerIp}:2377" -ForegroundColor White
Write-Host ""
Write-Host "后续步骤:" -ForegroundColor Cyan
Write-Host "  1. 在 .env 中配置:" -ForegroundColor White
Write-Host "     SANDBOX_SCHEDULER_MODE=swarm" -ForegroundColor Gray
Write-Host "     SANDBOX_SWARM_NETWORK=$OverlayNetwork" -ForegroundColor Gray
Write-Host "  2. 在所有 Worker 节点构建 sandbox 镜像:" -ForegroundColor White
Write-Host "     cd docker/sandbox && docker build -t sandbox:latest ." -ForegroundColor Gray
Write-Host "  3. 使用 Swarm 模式部署:" -ForegroundColor White
Write-Host "     docker stack deploy -c docker/docker-stack.yml web-app" -ForegroundColor Gray
Write-Host ""
Write-Host "查看节点: docker node ls" -ForegroundColor Gray
Write-Host "查看服务: docker service ls" -ForegroundColor Gray
Write-Host "移除集群: docker stack rm web-app" -ForegroundColor Gray
Write-Host ""
