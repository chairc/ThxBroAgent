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
mcp-multimodal Independent Deployment Script
.DESCRIPTION
Build and start the multimodal MCP service independently from the main api stack.
Prerequisite: The main project (deploy.ps1 in repo root) must have been run at least
once so that the external Docker network "web-app-network" exists.
.EXAMPLE
  .\deploy.ps1              # Build and start
  .\deploy.ps1 -Action down # Stop and remove
  .\deploy.ps1 -Action logs # Follow logs
#>
param(
    [ValidateSet("up", "down", "restart", "logs", "build")]
    [string]$Action = "up"
)

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  mcp-multimodal Independent Deployment" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check Docker is running
Write-Host "[1/5] Checking Docker environment..." -ForegroundColor Yellow
docker info > $null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Docker is not running, please start Docker Desktop first" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Docker is running" -ForegroundColor Green

# 2. Check .env file
Write-Host ""
Write-Host "[2/5] Checking .env configuration..." -ForegroundColor Yellow
if (-Not (Test-Path ".env")) {
    if (Test-Path ".env.example") {
        Write-Host "[WARN] .env not found, creating from .env.example..." -ForegroundColor Yellow
        Copy-Item ".env.example" ".env"
        Write-Host "[ACTION REQUIRED] Edit .env and fill in MULTIMODAL_API_KEY before continuing!" -ForegroundColor Red
        Write-Host "                 Get your API key from: https://open.bigmodel.cn/" -ForegroundColor Gray
        exit 1
    } else {
        Write-Host "[ERROR] Neither .env nor .env.example found" -ForegroundColor Red
        exit 1
    }
} else {
    $envContent = Get-Content ".env" -Raw
    if ($envContent -match "your_bigmodel_api_key_here") {
        Write-Host "[ERROR] .env still contains placeholder! Edit .env and fill in real MULTIMODAL_API_KEY." -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] .env file exists and validated" -ForegroundColor Green
}

# 3. Check external network exists (created by main project deploy.ps1)
Write-Host ""
Write-Host "[3/5] Checking Docker network..." -ForegroundColor Yellow
$networkExists = docker network ls --format "{{.Name}}" 2>$null | Where-Object { $_ -eq "web-app-network" }
if (-Not $networkExists) {
    Write-Host "[WARN] Network 'web-app-network' not found!" -ForegroundColor Yellow
    Write-Host "       Creating it now (main project should be running for api<->mcp-multimodal communication)..." -ForegroundColor Gray
    docker network create web-app-network 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] Network 'web-app-network' created" -ForegroundColor Green
    } else {
        Write-Host "[ERROR] Failed to create network" -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "[OK] Network 'web-app-network' exists" -ForegroundColor Green
}

# Handle non-up actions (down/restart/logs) before building
if ($Action -eq "down") {
    Write-Host ""
    Write-Host "Stopping mcp-multimodal service..." -ForegroundColor Yellow
    docker compose down --remove-orphans
    Write-Host "[OK] mcp-multimodal stopped" -ForegroundColor Green
    exit 0
}
if ($Action -eq "logs") {
    Write-Host ""
    Write-Host "Following mcp-multimodal logs (Ctrl+C to exit)..." -ForegroundColor Yellow
    docker compose logs -f
    exit 0
}
if ($Action -eq "restart") {
    Write-Host ""
    Write-Host "Restarting mcp-multimodal service..." -ForegroundColor Yellow
    docker compose restart
    Write-Host "[OK] mcp-multimodal restarted" -ForegroundColor Green
    exit 0
}

# 4. Build image (skip if Action=build only, or always for up)
Write-Host ""
Write-Host "[4/5] Building mcp-multimodal image..." -ForegroundColor Yellow
Write-Host "This includes: Python 3.12, Playwright Chromium, MCP streamable-http server" -ForegroundColor Gray

docker compose build

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Image build failed, please check logs" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] mcp-multimodal image built successfully" -ForegroundColor Green

if ($Action -eq "build") {
    Write-Host ""
    Write-Host "Build-only mode, skipping startup." -ForegroundColor Gray
    exit 0
}

# 5. Start service and health check
Write-Host ""
Write-Host "[5/5] Starting mcp-multimodal service..." -ForegroundColor Yellow

docker compose up -d

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Service startup failed, please check logs" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Service started, waiting for health check..." -ForegroundColor Green

Start-Sleep -Seconds 10

Write-Host ""
Write-Host "Checking service status..." -ForegroundColor Yellow
docker compose ps

Write-Host ""
Write-Host "Verifying health endpoint..." -ForegroundColor Yellow
Start-Sleep -Seconds 5

try {
    $healthResp = Invoke-WebRequest -Uri "http://localhost:9100/health" -TimeoutSec 10 -ErrorAction Stop 2>$null
    if ($healthResp.StatusCode -eq 200) {
        Write-Host "[OK] mcp-multimodal is healthy" -ForegroundColor Green
    } else {
        Write-Host "[WARN] Health check returned status: $($healthResp.StatusCode)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[WARN] Health check via localhost:9100 unavailable, waiting 15s..." -ForegroundColor Yellow
    Start-Sleep -Seconds 15
    try {
        $healthResp = Invoke-WebRequest -Uri "http://localhost:9100/health" -TimeoutSec 10 -ErrorAction Stop 2>$null
        if ($healthResp.StatusCode -eq 200) {
            Write-Host "[OK] mcp-multimodal is healthy" -ForegroundColor Green
        } else {
            Write-Host "[WARN] Health check returned status: $($healthResp.StatusCode)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[WARN] Health check still unavailable, check logs: docker compose logs" -ForegroundColor Yellow
    }
}

# Deployment summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  mcp-multimodal Deployment Complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Transport:     streamable_http (/mcp)" -ForegroundColor White
Write-Host "Tools:         vl_image_understand, webpage_visual_analyse, ocr_extract," -ForegroundColor White
Write-Host "               asr_speech2text, video_analyse, pdf_multimodal_parse," -ForegroundColor White
Write-Host "               ppt_multimodal_parse, image_create" -ForegroundColor White
Write-Host ""
Write-Host "Endpoints:" -ForegroundColor Magenta
Write-Host "  Health:      http://localhost:9100/health" -ForegroundColor White
Write-Host "  MCP:         http://localhost:9100/mcp" -ForegroundColor White
Write-Host "  (in Docker): http://mcp-multimodal:9100/mcp" -ForegroundColor Gray
Write-Host ""
Write-Host "Management:" -ForegroundColor Magenta
Write-Host "  Stop:        .\deploy.ps1 -Action down" -ForegroundColor Gray
Write-Host "  Restart:     .\deploy.ps1 -Action restart" -ForegroundColor Gray
Write-Host "  Logs:        .\deploy.ps1 -Action logs" -ForegroundColor Gray
Write-Host "  Rebuild:     .\deploy.ps1 -Action build" -ForegroundColor Gray
Write-Host ""
Write-Host "MCP Management Binding (in api admin panel):" -ForegroundColor Magenta
Write-Host "  Note: mcp-multimodal is NOT behind SSO. API Key passed via X-MCP-Api-Key header (recommended)"
Write-Host "        or URL query param ?api_key=XXX (backward compatible)."
Write-Host "  URL:         http://mcp-multimodal:9100/mcp" -ForegroundColor White
Write-Host "  Transport:   streamable_http"
Write-Host '  headers:     {"X-MCP-Api-Key": "YOUR_ZHIPU_API_KEY"}' -ForegroundColor White
Write-Host "  Replace YOUR_ZHIPU_API_KEY with the same MULTIMODAL_API_KEY in .env"
Write-Host ""
