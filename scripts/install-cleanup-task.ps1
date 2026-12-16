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
  安装沙箱容器清理 Windows 计划任务(每小时自动执行)
.DESCRIPTION
  创建名为 "SandboxCleanup" 的 Windows 计划任务,每小时调用 cleanup-sandbox.ps1
  清理 exited/dead 状态的孤儿沙箱容器。

  使用方式:
    安装: .\install-cleanup-task.ps1
    卸载: schtasks /delete /tn "SandboxCleanup" /f
    查询: schtasks /query /tn "SandboxCleanup"
.PARAMETER IntervalMinutes
  执行间隔(分钟,默认 60=每小时)
.PARAMETER MaxAgeSeconds
  仅清理创建时间早于 N 秒的容器(默认 3600=1小时)
#>
param(
    [int]$IntervalMinutes = 60,
    [int]$MaxAgeSeconds = 3600
)

$ErrorActionPreference = "Stop"

$taskName = "SandboxCleanup"
$scriptPath = Join-Path $PSScriptRoot "cleanup-sandbox.ps1"

if (-not (Test-Path $scriptPath)) {
    Write-Host "[ERROR] cleanup-sandbox.ps1 not found at: $scriptPath" -ForegroundColor Red
    exit 1
}

# 1.检查是否已存在同名任务
$existing = schtasks /query /tn $taskName 2>$null
if ($existing) {
    Write-Host "[INFO] Task '$taskName' already exists, removing..." -ForegroundColor Yellow
    schtasks /delete /tn $taskName /f 2>&1 | Out-Null
}

# 2.构建命令
$command = "powershell.exe -ExecutionPolicy Bypass -NoProfile -File `"$scriptPath`" -MaxAgeSeconds $MaxAgeSeconds"

# 3.创建计划任务(每小时执行,使用 SYSTEM 账户避免权限问题)
Write-Host "[INFO] Creating scheduled task '$taskName'..." -ForegroundColor Yellow
Write-Host "  Script:  $scriptPath" -ForegroundColor Gray
Write-Host "  Interval: every $IntervalMinutes minutes" -ForegroundColor Gray
Write-Host "  MaxAge:   $MaxAgeSeconds seconds" -ForegroundColor Gray

$result = schtasks /create /tn $taskName /tr $command /sc minute /mo $IntervalMinutes /ru SYSTEM /rl HIGHEST /f 2>&1

if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Scheduled task '$taskName' created successfully" -ForegroundColor Green
    Write-Host ""
    Write-Host "Management commands:" -ForegroundColor Cyan
    Write-Host "  Query:  schtasks /query /tn $taskName" -ForegroundColor Gray
    Write-Host "  Run:    schtasks /run /tn $taskName" -ForegroundColor Gray
    Write-Host "  Delete: schtasks /delete /tn $taskName /f" -ForegroundColor Gray
} else {
    Write-Host "[ERROR] Failed to create scheduled task: $result" -ForegroundColor Red
    Write-Host "  Try running as Administrator" -ForegroundColor Yellow
    exit 1
}
