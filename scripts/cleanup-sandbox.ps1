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
  沙箱孤儿容器周期清理脚本(供 Windows Task Scheduler 调用)
.DESCRIPTION
  清理 exited/dead/removing 状态的 sandbox-* 容器,防止容器堆积导致 Docker daemon 不稳定。
  严格正则 ^sandbox-[0-9a-f]{8}$ 匹配,不误删 sandbox 镜像构建容器。

  使用方式:
    手动执行: .\cleanup-sandbox.ps1 -MaxAgeSeconds 3600
    预演模式: .\cleanup-sandbox.ps1 -DryRun
    安装计划任务: .\install-cleanup-task.ps1
.PARAMETER MaxAgeSeconds
  仅清理创建时间早于 N 秒的容器(默认 3600=1小时,0=不过滤)
.PARAMETER DryRun
  仅列举不删除(预演模式,验证清理范围)
#>
param(
    [int]$MaxAgeSeconds = 3600,
    [switch]$DryRun
)

$ErrorActionPreference = "Continue"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Sandbox Orphan Container Cleanup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  MaxAge: $MaxAgeSeconds seconds"
Write-Host "  DryRun: $DryRun"
Write-Host "  Time:   $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
Write-Host ""

# 1.检查 Docker 是否运行
try {
    docker info > $null 2>&1
} catch {
    Write-Host "[ERROR] Docker is not running" -ForegroundColor Red
    exit 1
}

# 2.列举所有 sandbox-* 容器(包括已停止的)
$allContainers = docker ps -a --filter "name=sandbox-" --format "{{.Names}}|{{.Status}}|{{.CreatedAt}}" 2>$null

if (-not $allContainers) {
    Write-Host "[OK] No sandbox-* containers found" -ForegroundColor Green
    exit 0
}

# 3.解析并过滤
$cleanableStatuses = @("exited", "dead", "removing")
$orphans = @()
$skipped = @()

foreach ($line in $allContainers) {
    if (-not $line) { continue }
    $parts = $line -split "\|"
    if ($parts.Count -lt 3) { continue }

    $name = $parts[0].Trim()
    $status = $parts[1].Trim().ToLower()
    $createdAt = $parts[2].Trim()

    # 严格正则: 仅匹配 sandbox-{8位hex}
    if ($name -notmatch "^sandbox-[0-9a-f]{8}$") {
        $skipped += "$name (non-matching name pattern)"
        continue
    }

    # 状态白名单: 不清理 running/paused
    $isCleanable = $false
    foreach ($s in $cleanableStatuses) {
        if ($status.StartsWith($s)) {
            $isCleanable = $true
            break
        }
    }
    if (-not $isCleanable) {
        $skipped += "$name (status: $status)"
        continue
    }

    # 年龄过滤(可选)
    if ($MaxAgeSeconds -gt 0) {
        try {
            $created = [datetime]::Parse($createdAt)
            $age = (Get-Date) - $created
            if ($age.TotalSeconds -lt $MaxAgeSeconds) {
                $skipped += "$name (age: $([math]::Round($age.TotalMinutes))min < $([math]::Round($MaxAgeSeconds / 60))min)"
                continue
            }
        } catch {
            # 解析失败时不跳过(宁可多清理也不漏清理)
        }
    }

    $orphans += $name
}

# 4.输出扫描结果
Write-Host "Scan Results:" -ForegroundColor Yellow
Write-Host "  Orphaned (will clean): $($orphans.Count)" -ForegroundColor Gray
Write-Host "  Skipped:               $($skipped.Count)" -ForegroundColor Gray
if ($skipped.Count -gt 0) {
    $skipped | ForEach-Object { Write-Host "    - $_" -ForegroundColor DarkGray }
}

# 5.执行清理
if ($orphans.Count -eq 0) {
    Write-Host ""
    Write-Host "[OK] No orphaned containers to clean" -ForegroundColor Green
    exit 0
}

if ($DryRun) {
    Write-Host ""
    Write-Host "[DRY RUN] Would remove $($orphans.Count) containers:" -ForegroundColor Yellow
    $orphans | ForEach-Object { Write-Host "  - $_" -ForegroundColor Gray }
    exit 0
}

Write-Host ""
Write-Host "Cleaning $($orphans.Count) orphaned containers..." -ForegroundColor Yellow

$cleaned = 0
$failed = 0
foreach ($name in $orphans) {
    try {
        docker rm -f $name 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  [OK] Removed: $name" -ForegroundColor Green
            $cleaned++
        } else {
            Write-Host "  [FAIL] $name" -ForegroundColor Red
            $failed++
        }
    } catch {
        Write-Host "  [FAIL] $name : $_" -ForegroundColor Red
        $failed++
    }
}

# 6.输出汇总
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Cleanup Summary" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Cleaned: $cleaned" -ForegroundColor Green
Write-Host "  Failed:  $failed" -ForegroundColor $(if ($failed -gt 0) { "Red" } else { "Green" })
Write-Host "  Time:    $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor Gray
Write-Host ""
