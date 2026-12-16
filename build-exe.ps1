#!/usr/bin/env powershell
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
# 桌面端 exe 一键打包脚本 (deploy.sh 的打包侧等效实现)
# 用法:
#   .\build-exe.ps1 -ServerUrl http://<api-host>:8000 -WebUrl http://<web-host>:3000
#                                       # 地址必填(也可用 TB_SERVER/TB_WEB_URL 环境变量)
#   .\build-exe.ps1 -Version 0.3.5 -ServerUrl ... -WebUrl ...
#   .\build-exe.ps1 -ServerUrl ... -WebUrl ... -SkipSidecar
#   .\build-exe.ps1 -ServerUrl ... -WebUrl ... -SkipRuntime
#
# 流程(六步):
#   前置检查 → 内嵌运行时 → sidecar(PyInstaller) → 版本号 → 壳(electron-builder) → 产物验证
#
# 产物: desktop\app\release\ThxBro助手 Setup <版本>.exe  (+ win-unpacked 免安装目录)
# ============================================================================
param(
    [string]$Version = "",
    # BH: 构建期服务地址注入(正式环境发版必填; 也可用 TB_SERVER / TB_WEB_URL 环境变量)
    # WebUrl 需指向前端可达入口(含端口), 否则可能打开空白/错误页
    [string]$ServerUrl = "",
    [string]$WebUrl = "",
    [switch]$SkipSidecar,
    [switch]$SkipRuntime
)
# 错误策略: 编排脚本靠各步exit code显式判错(原生命令stderr不应终止流程)
$ErrorActionPreference = "Continue"
$ROOT = $PSScriptRoot
$ConnectorDir = Join-Path $ROOT "desktop\connector"
$AppDir = Join-Path $ROOT "desktop\app"

function Step($msg) { $script:i++; Write-Host "[$($script:i)/$($script:total)] $msg" -ForegroundColor Cyan }

[int]$script:total = 6; [int]$script:i = 0

Write-Host "========================================"
Write-Host "  桌面端 exe 一键打包"
Write-Host "========================================"

# ── [1/6] 前置检查 ─────────────────────────────────────────────
Step "Checking prerequisites..."
# 1a.探测可用的构建Python(需PyInstaller+websockets):
#    多候选遍历(py launcher → PATH全部python → 常见安装路径),
#    避免PATH默认python为无PyInstaller的解释器(如conda base)
function Find-BuildPython {
    $candidates = @()
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        $candidates += (& py -0p 2>$null | ForEach-Object { $_.Trim() })
    }
    $candidates += (Get-Command python -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $candidates += @(
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    )
    foreach ($candidate in $candidates) {
        if (-not $candidate -or -not (Test-Path $candidate)) { continue }
        & $candidate -c "import PyInstaller, websockets" 2>$null
        if ($LASTEXITCODE -eq 0) { return $candidate }
    }
    return $null
}
$Python = Find-BuildPython
if (-not $Python) {
    Write-Host "[ERROR] 未找到带PyInstaller+websockets的Python, 先对任一Python执行:" -ForegroundColor Red
    Write-Host "        python -m pip install pyinstaller websockets -i https://pypi.tuna.tsinghua.edu.cn/simple"
    exit 1
}
$pyOk = & $Python -m PyInstaller --version
Write-Host "[OK] Build python: $Python (PyInstaller $pyOk)"
# 1b.spec引用的openssl DLL(websockets TLS依赖; 缺失需先改app_node.spec路径)
foreach ($dll in @("D:\ProgramData\miniforge3\Library\bin\libcrypto-3-x64.dll",
                   "D:\ProgramData\miniforge3\Library\bin\libssl-3-x64.dll")) {
    if (-not (Test-Path $dll)) {
        Write-Host "[WARN] openssl DLL不存在: $dll" -ForegroundColor Yellow
        Write-Host "       PyInstaller可能报错, 请确认 app_node.spec 的binaries路径后重试"
    }
}
# 1c.壳侧依赖(缺失自动安装, pnpm幂等)
$BuilderCmd = Join-Path $AppDir "node_modules\.bin\electron-builder.cmd"
if (-not (Test-Path $BuilderCmd)) {
    Write-Host "[INFO] node_modules缺失, 执行 pnpm install ..."
    Push-Location $AppDir
    pnpm install
    if ($LASTEXITCODE -ne 0) { Write-Host "[ERROR] pnpm install失败" -ForegroundColor Red; Pop-Location; exit 1 }
    Pop-Location
}

# ── [2/6] 内嵌Python运行时(办公数据栈, manifest哈希锁定) ────────
Step "Checking embedded runtime..."
$RuntimePy = Join-Path $ConnectorDir "runtime\python\python.exe"
if ($SkipRuntime) {
    Write-Host "[SKIP] -SkipRuntime指定, 跳过运行时检查"
} elseif (Test-Path $RuntimePy) {
    Write-Host "[OK] Embedded runtime ready"
} else {
    # build_runtime.py自身幂等: embeddable+wheels按需下载(首次约数分钟, 华为/清华镜像)
    Write-Host "[INFO] 内嵌运行时缺失, 自动构建(首次较慢)..."
    Push-Location $ConnectorDir
    & $Python build_runtime.py
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $RuntimePy)) {
        Write-Host "[ERROR] 内嵌运行时构建失败, 检查网络(华为/清华镜像可达性)" -ForegroundColor Red
        Pop-Location; exit 1
    }
    Pop-Location
    Write-Host "[OK] Embedded runtime built"
}

# ── [3/6] sidecar打包(PyInstaller) ─────────────────────────────
Step "Building sidecar (PyInstaller)..."
$SidecarExe = Join-Path $ConnectorDir "dist\app_node.exe"
if ($SkipSidecar) {
    if (-not (Test-Path $SidecarExe)) {
        Write-Host "[ERROR] -SkipSidecar但既有产物不存在, 请去掉该参数全量打包" -ForegroundColor Red; exit 1
    }
    Write-Host "[SKIP] -SkipSidecar指定, 沿用既有 dist\app_node.exe"
} else {
    Push-Location $ConnectorDir
    & $Python -m PyInstaller --noconfirm app_node.spec
    Pop-Location
    if (-not (Test-Path $SidecarExe)) {
        Write-Host "[ERROR] sidecar产物未生成, 检查上方PyInstaller日志" -ForegroundColor Red; exit 1
    }
    Write-Host "[OK] Sidecar built: $SidecarExe"
}

# ── [4/6] 版本号(可选更新) ─────────────────────────────────────
Step "Resolving version..."
$PkgJson = Join-Path $AppDir "package.json"
if (-not (Select-String -Path $PkgJson -Pattern '"productName":\s*"ThxBro助手"' -Quiet)) {
    Write-Host "[ERROR] 未找到桌面壳package.json: $PkgJson" -ForegroundColor Red; exit 1
}
if ($Version) {
    # 语义化版本预校验
    if ($Version -notmatch '^\d+\.\d+\.\d+$') {
        Write-Host "[ERROR] 版本号格式应为 x.y.z, 实际: $Version" -ForegroundColor Red; exit 1
    }
    $content = Get-Content $PkgJson -Raw -Encoding UTF8
    $content = $content -replace '"version":\s*"\d+\.\d+\.\d+"', "`"version`": `"$Version`""
    [System.IO.File]::WriteAllText($PkgJson, $content, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "[OK] Version set to $Version"
} else {
    $Version = (Select-String -Path $PkgJson -Pattern '"version":\s*"([\d.]+)"').Matches[0].Groups[1].Value
    Write-Host "[OK] Using current version $Version"
}

# ── [4.5/6] 构建期服务地址注入(BH轮) ──────────────────────────
# build-config.json随asar打包, main.js运行时读取(优先级: env > 本文件 > 本机兜底);
# 每次打包确定性重写, 地址必须显式提供, 避免产物固化为某台开发机地址
Step "Writing build-config.json (server endpoints)..."
if (-not $ServerUrl -and $env:TB_SERVER) { $ServerUrl = $env:TB_SERVER }
if (-not $WebUrl -and $env:TB_WEB_URL)   { $WebUrl = $env:TB_WEB_URL }
if (-not $ServerUrl) {
    Write-Host "[ERROR] 缺少服务地址: 请传 -ServerUrl http://<api-host>:8000 或设置 TB_SERVER" -ForegroundColor Red
    exit 1
}
if (-not $WebUrl) {
    Write-Host "[ERROR] 缺少前端地址: 请传 -WebUrl http://<web-host>:3000 或设置 TB_WEB_URL" -ForegroundColor Red
    exit 1
}
$BuildCfg = Join-Path $AppDir "build-config.json"
[System.IO.File]::WriteAllText($BuildCfg, (
    ConvertTo-Json @{ server = $ServerUrl; webUrl = $WebUrl } -Compress
), (New-Object System.Text.UTF8Encoding($false)))
Write-Host "[OK] build-config.json: server=$ServerUrl webUrl=$WebUrl"

# ── [5/6] 桌面壳打包(electron-builder, 国内镜像+直调绕pnpm钩子) ──
Step "Building installer (electron-builder)..."
$env:ELECTRON_MIRROR = "https://npmmirror.com/mirrors/electron/"
# 工具链镜像(rcedit/winCodeSign等): 未设时走GitHub, 下载内容被链路改写→
# checksum每轮漂移→缓存永不命中→每轮重新解压, 且其中darwin符号链接在
# 非特权环境创建失败(2026-10-24启用signAndEditExecutable后实锤)。钉死
# 镜像后checksum稳定, 第二轮起缓存命中即不再解压
$env:ELECTRON_BUILDER_BINARIES_MIRROR = "https://npmmirror.com/mirrors/electron-builder-binaries/"
Push-Location $AppDir
& $BuilderCmd --win nsis
$buildExit = $LASTEXITCODE
Pop-Location
if ($buildExit -ne 0) {
    Write-Host "[ERROR] electron-builder失败(exit=$buildExit), 常见原因:" -ForegroundColor Red
    Write-Host "        - electron zip下载超时 → 确认已设ELECTRON_MIRROR(脚本已设), 重试即可续传"
    Write-Host "        - pnpm供应链拦截 → 确认pnpm-workspace.yaml含allowBuilds(v11语法, v10的onlyBuiltDependencies已不读取)"
    exit 1
}

# ── [6/6] 产物验证 ─────────────────────────────────────────────
Step "Verifying artifacts..."
$Installer = Join-Path $AppDir "release\ThxBro助手 Setup $Version.exe"
if (-not (Test-Path $Installer)) {
    Write-Host "[ERROR] 未找到安装包: $Installer" -ForegroundColor Red; exit 1
}
# 6a.asar必需文件门禁(两次出货教训固化为构建期拦截: 0.3.14 build.files
#    清单遗漏 / 0.3.16 打包前源码被误删——electron-builder对不存在的
#    文件均静默跳过, 必须显式校验; 清单须与package.json build.files同步)
$Asar = Join-Path $AppDir "release\win-unpacked\resources\app.asar"
if (-not (Test-Path $Asar)) {
    Write-Host "[ERROR] 未找到asar: $Asar" -ForegroundColor Red; exit 1
}
$RequiredAsarFiles = @(
    "\main.js", "\app-info.js", "\auth_flow.js", "\menus.js", "\mode_state.js", "\frame_codec.js", "\version_cache.js", "\preload.js", "\web-preload.js", "\package.json",
    "\build-config.json",
    "\renderer\index.html", "\renderer\renderer.js", "\renderer\style.css",
    "\renderer\titlebar.html", "\renderer\titlebar-preload.js"
)
Push-Location $AppDir
# 优先用本地@electron/asar(electron-builder的传递依赖, pnpm布局下按目录探测),
# 避免npx在部分Windows环境(npm cache重定向/代理)下退出码异常且输出被吞;
# 本地找不到时兜底npx, 门禁统一以清单内容为准
$AsarBin = Get-ChildItem "node_modules\.pnpm" -Directory -Filter "@electron+asar@*" -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName "node_modules\@electron\asar\bin\asar.js" } |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($AsarBin) {
    $AsarText = (node $AsarBin list $Asar 2>$null) -join "`n"
} else {
    Write-Host "[WARN] 未找到本地@electron/asar, 回退npx asar" -ForegroundColor Yellow
    $AsarText = (npx asar list $Asar 2>$null) -join "`n"
}
$asarExit = $LASTEXITCODE
Pop-Location
# 清单为空视为执行失败, 缺失文件由下方逐项断言兜底
if ([string]::IsNullOrWhiteSpace($AsarText)) {
    Write-Host "[ERROR] asar list失败(exit=$asarExit), 门禁无法执行" -ForegroundColor Red; exit 1
}
$Missing = @($RequiredAsarFiles | Where-Object { $AsarText -notmatch [regex]::Escape($_) })
if ($Missing.Count -gt 0) {
    Write-Host "[ERROR] asar缺失必需文件: $($Missing -join ', ')" -ForegroundColor Red
    Write-Host "       排查: build.files清单遗漏 或 源码文件缺失(打包前勿误删)" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] asar必需文件门禁通过($($RequiredAsarFiles.Count)项)"
$sizeMb = [math]::Round((Get-Item $Installer).Length / 1MB, 1)
Write-Host ""
Write-Host "========================================"
Write-Host "  打包完成 (v$Version)"
Write-Host "========================================"
Write-Host "安装包:  $Installer ($sizeMb MB)"
Write-Host "免安装:  $AppDir\release\win-unpacked\ThxBro助手.exe"
Write-Host "提示:    desktop侧代码变更后务必去掉-SkipSidecar全量重打"
