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
构建指定服务的镜像，并在镜像变更时重建容器（Windows PowerShell 版本）

.DESCRIPTION
对应 build.sh 的 Windows PowerShell 实现：
- 仅重建指定服务，不触碰 postgres/redis 等依赖（--no-deps）
- config.yaml 为 bind mount，修改该文件无需执行本脚本，重启容器即可生效
- 构建前后镜像 ID 一致时跳过容器重建（内容未变化）

.PARAMETER Service
服务名称，如 api / nginx / pgbouncer 等。不指定则构建全部。

.PARAMETER Logs
构建并重建后跟随输出日志（对应 --logs）

.EXAMPLE
  .\docker\build.ps1             # 构建全部服务
  .\docker\build.ps1 api         # 仅构建并重建 api
  .\docker\build.ps1 api -Logs   # 构建并重建后跟随输出日志
#>
param(
    [Parameter(Position=0)]
    [string]$Service = "",
    [switch]$Logs
)

$ErrorActionPreference = "Stop"

# 健壮路径解析：无论从何处执行，始终以项目根目录为工作目录
$ScriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = $null
foreach ($i in 1..3) {
    $candidate = Split-Path -Parent $ScriptPath
    for ($j = 1; $j -lt $i; $j++) { $candidate = Split-Path -Parent $candidate }
    if (Test-Path (Join-Path $candidate ".git")) {
        $RepoRoot = $candidate
        break
    }
}
if (-not $RepoRoot) {
    Write-Host "Error: cannot locate project root (.git not found)" -ForegroundColor Red
    exit 1
}
Set-Location $RepoRoot
Write-Host "==> Project root: ${RepoRoot}"

# .env 中的 COMPOSE_PROJECT_NAME 只对 compose 插值生效, 脚本自身需显式读取,
# 否则 -p 会回落到默认值并与 .env 不一致(容器被建成 web-app-api-1 的根因)
$EnvProjectName = ""
$envLine = Select-String -Path (Join-Path $RepoRoot ".env") `
    -Pattern '^\s*COMPOSE_PROJECT_NAME\s*=\s*(.+?)\s*$' -ErrorAction SilentlyContinue |
    Select-Object -Last 1
if ($envLine) { $EnvProjectName = $envLine.Matches[0].Groups[1].Value.Trim().Trim('"') }
$ProjectName = if ($env:COMPOSE_PROJECT_NAME) { $env:COMPOSE_PROJECT_NAME }
    elseif ($EnvProjectName) { $EnvProjectName }
    else { "web-app" }

# 编排文件已迁移至 docker/ 子目录:
# - 必须显式 -f,否则在仓库根执行会报 "no configuration file provided"
# - 必须显式 --env-file .env(compose v2 只从编排文件所在目录读 .env,根 .env 不参与插值)
$ComposeArgs = @("--env-file", ".env", "-f", "docker/docker-compose.yml", "-p", $ProjectName)

# Docker 连接检查
Write-Host "==> Checking Docker connection..." -ForegroundColor Yellow
try {
    $null = docker info 2>&1
    Write-Host "[OK] Docker is running" -ForegroundColor Green
} catch {
    Write-Host "Error: cannot connect to Docker daemon, please ensure Docker Desktop is running" -ForegroundColor Red
    exit 1
}

# 无服务名时构建全部
if (-not $Service) {
    Write-Host "==> Building all services" -ForegroundColor Yellow
    docker compose @ComposeArgs build
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Error: build failed" -ForegroundColor Red
        exit 1
    }
    Write-Host "==> Recreating all containers" -ForegroundColor Yellow
    docker compose @ComposeArgs up -d --no-deps
    Write-Host "==> Done" -ForegroundColor Green
    exit 0
}

$ContainerName = "${ProjectName}-${Service}-1"

# 获取构建前镜像 ID
$beforeId = ""
try {
    $beforeId = docker images -q "${Service}:latest" 2>$null | Select-Object -First 1
} catch {}
Write-Host "==> Image ID before build: $(if ($beforeId) { $beforeId } else { '<none>' })"

# 构建指定服务镜像
Write-Host "==> Building ${Service} image" -ForegroundColor Yellow
docker compose @ComposeArgs build $Service
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: image build failed" -ForegroundColor Red
    exit 1
}

# 获取构建后镜像 ID
$afterId = ""
try {
    $afterId = docker images -q "${Service}:latest" 2>$null | Select-Object -First 1
} catch {}
Write-Host "==> Image ID after build: $(if ($afterId) { $afterId } else { '<none>' })"

# 检查容器是否在运行
$containerRunning = $false
try {
    $state = docker inspect $ContainerName --format '{{.State.Running}}' 2>$null
    if ($state -eq "true") { $containerRunning = $true }
} catch {}

# 镜像未变化且容器运行中时跳过重建
if ($beforeId -and $beforeId -eq $afterId -and $containerRunning) {
    Write-Host "==> Image unchanged and container running, skipping rebuild" -ForegroundColor Green
} else {
    Write-Host "==> Recreating ${Service} container" -ForegroundColor Yellow
    docker compose @ComposeArgs up -d --no-deps $Service
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Error: container recreate failed" -ForegroundColor Red
        exit 1
    }
}

# 一次性任务(api-migrate): 成功后容器正常退出(exit 0),不能按 running/healthy 判定
$SkipHealthCheck = $false
if ($Service -eq "api-migrate") {
    $SkipHealthCheck = $true
    Write-Host "==> Waiting for one-shot migration to finish" -ForegroundColor Yellow
    $ContainerStatus = "unknown"
    $ContainerExitCode = $null
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $ContainerStatus = docker inspect $ContainerName --format '{{.State.Status}}' 2>$null
        } catch {
            $ContainerStatus = "missing"
        }
        if ($ContainerStatus -eq "exited") {
            try {
                $ContainerExitCode = docker inspect $ContainerName --format '{{.State.ExitCode}}' 2>$null
            } catch {
                $ContainerExitCode = 1
            }
            break
        } elseif ($ContainerStatus -in @("running", "created", "restarting")) {
            Start-Sleep -Seconds 2
        } else {
            break
        }
    }
    docker compose @ComposeArgs ps $Service 2>$null | Out-Host
    if ($ContainerStatus -ne "exited" -or "$ContainerExitCode" -ne "0") {
        Write-Host "==> Failed: ${ContainerName} status ${ContainerStatus} exit ${ContainerExitCode}, check logs:" -ForegroundColor Red
        Write-Host "    docker logs --tail=100 ${ContainerName}" -ForegroundColor Red
        exit 1
    }
    Write-Host "==> Done: ${ContainerName} migration completed (exit 0)" -ForegroundColor Green
}

if (-not $SkipHealthCheck) {
    # 等待容器健康检查
    Write-Host "==> Waiting for container health check..." -ForegroundColor Yellow
    $health = "unknown"
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $health = docker inspect $ContainerName --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' 2>$null
        } catch {
            $health = "missing"
        }
        if ($health -in @("healthy", "running", "unhealthy", "exited", "dead", "missing")) {
            break
        }
        Start-Sleep -Seconds 2
    }

    docker compose @ComposeArgs ps $Service 2>$null | Out-Host

    switch ($health) {
        "healthy" { Write-Host "==> Done: ${ContainerName} status healthy" -ForegroundColor Green }
        "running" { Write-Host "==> Done: ${ContainerName} status running" -ForegroundColor Green }
        default {
            Write-Host "==> Failed: ${ContainerName} status ${health}, check logs:" -ForegroundColor Red
            Write-Host "    docker logs --tail=100 ${ContainerName}" -ForegroundColor Red
            exit 1
        }
    }
}

# 清理悬空镜像
Write-Host "==> Cleaning dangling images..." -ForegroundColor Yellow
$dangling = docker images -f dangling=true -q 2>$null
if ($dangling) {
    docker rmi $dangling 2>$null
    Write-Host "==> Dangling images cleaned" -ForegroundColor Green
} else {
    Write-Host "==> No dangling images found" -ForegroundColor Green
}

if ($Logs) {
    Write-Host "==> Following logs (Ctrl+C to exit)" -ForegroundColor Yellow
    docker logs -f --tail=50 $ContainerName
}