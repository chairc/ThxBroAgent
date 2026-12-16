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
# Linux 桌面端一键打包 (build-exe.ps1 的 Linux 原生等效实现)
#
# 用法:
#   ./build-linux.sh --server http://<api-host>:8000 --web-url http://<web-host>:3000  # 打包 AppImage
#   ./build-linux.sh -v 0.3.23 --server ... --web-url ...  # 打包并更新版本号
#   ./build-linux.sh --deb --server ... --web-url ...      # 额外产出 .deb
#   ./build-linux.sh --skip-sidecar --server ... --web-url ...
#
# 注意: --server/--web-url(或同名环境变量)必须显式提供,避免产物误连开发机地址。
#
# 流程(六步):
#   前置检查 → 内嵌运行时(跳过) → sidecar(PyInstaller) → 版本号
#   → 桌面壳(electron-builder) → 产物验证
#
# 产物: desktop/app/release-linux/ThxBro助手-<版本>.AppImage
#       desktop/app/release-linux/linux-unpacked/   (免安装目录)
#
# 与 Windows 版的三处硬差异:
#   1. PyInstaller 不能交叉编译: 本脚本只在 Linux 上产出 Linux ELF sidecar
#      (Windows 的 app_node.exe 仍须在 Windows 上打)
#   2. 内嵌 Python 运行时是 Windows embeddable 专属(app_node 的 manifest
#      校验与 build_subprocess_env 都按 python.exe/python312._pth 判定),
#      Linux 侧跳过, sidecar 回退系统 python3
#   3. 仓库内没有 app_node.spec, 这里直接用 PyInstaller CLI; Linux 无需
#      --add-binary 打包 OpenSSL DLL(系统 libssl 由 PyInstaller 自动收集)
# ============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONNECTOR_DIR="$ROOT/desktop/connector"
APP_DIR="$ROOT/desktop/app"
PKG_JSON="$APP_DIR/package.json"
OUT_DIR="$APP_DIR/release-linux"

VERSION=""
SKIP_SIDECAR=false
WITH_DEB=false
TOTAL=6
I=0

step()  { I=$((I + 1)); echo "[${I}/${TOTAL}] $*"; }
die()   { echo "[ERROR] $*" >&2; exit 1; }
info()  { echo "[INFO] $*"; }
ok()    { echo "[OK] $*"; }

while [ $# -gt 0 ]; do
    case "$1" in
        -v|--version)    VERSION="${2:-}"; shift 2 ;;
        --server)        SERVER_URL="${2:-}"; shift 2 ;;   # BH: 构建期服务地址注入
        --web-url)       WEB_URL="${2:-}"; shift 2 ;;
        --skip-sidecar)  SKIP_SIDECAR=true; shift ;;
        --skip-runtime)  shift ;;  # 兼容Windows参数: Linux本就跳过运行时
        --deb)           WITH_DEB=true; shift ;;
        -h|--help)       sed -n '2,20p' "$0"; exit 0 ;;
        *)               die "未知参数: $1 (用 --help 查看用法)" ;;
    esac
done

echo "========================================"
echo "  Linux 桌面端打包"
echo "========================================"

# ── [1/6] 前置检查 ─────────────────────────────────────────────
step "Checking prerequisites..."
PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || die "未找到 $PYTHON"

# sidecar 需要 PyInstaller + websockets(与Windows版同一能力面)
if ! "$PYTHON" -c "import PyInstaller, websockets" 2>/dev/null; then
    die "缺少 PyInstaller/websockets, 先执行:
        $PYTHON -m pip install pyinstaller websockets -i https://pypi.tuna.tsinghua.edu.cn/simple"
fi
PY_VER="$("$PYTHON" -m PyInstaller --version)"
ok "Build python: $("$PYTHON" -c 'import sys; print(sys.executable)') (PyInstaller $PY_VER)"

command -v node >/dev/null 2>&1 || die "未找到 node (electron-builder 需要 Node.js >= 18)"

# 壳侧依赖(缺失自动安装, pnpm优先/npm兜底)
BUILDER="$APP_DIR/node_modules/.bin/electron-builder"
if [ ! -x "$BUILDER" ]; then
    info "node_modules 缺失, 安装依赖 ..."
    if command -v pnpm >/dev/null 2>&1; then
        (cd "$APP_DIR" && pnpm install) || die "pnpm install 失败"
    else
        (cd "$APP_DIR" && npm install) || die "npm install 失败"
    fi
fi
[ -x "$BUILDER" ] || die "electron-builder 不可用: $BUILDER"

# ── [2/6] 内嵌Python运行时(Windows专属) ────────────────────────
step "Checking embedded runtime..."
info "Linux 跳过内嵌运行时: 官方 embeddable 为 Windows 产物, 且 sidecar 的"
info "manifest 校验按 python.exe/python312._pth 判定; 连接器将回退系统 python3"
info "(需要办公数据栈时, 在目标机 pip install pandas openpyxl python-docx python-pptx pypdf requests)"

# ── [3/6] sidecar打包(PyInstaller) ─────────────────────────────
step "Building sidecar (PyInstaller)..."
SIDECAR_BIN="$CONNECTOR_DIR/dist/app_node"
if $SKIP_SIDECAR; then
    [ -f "$SIDECAR_BIN" ] || die "--skip-sidecar 但既有产物不存在: $SIDECAR_BIN, 请去掉该参数全量打包"
    info "--skip-sidecar 指定, 沿用既有 dist/app_node"
else
    mkdir -p "$CONNECTOR_DIR/build"
    (
        cd "$CONNECTOR_DIR"
        "$PYTHON" -m PyInstaller --noconfirm --onefile \
            --name app_node \
            --distpath dist --workpath build --specpath build \
            app_node.py
    ) || die "PyInstaller 失败, 检查上方日志"
    [ -f "$SIDECAR_BIN" ] || die "sidecar 产物未生成: $SIDECAR_BIN"
    chmod +x "$SIDECAR_BIN"
fi
ok "Sidecar built: $SIDECAR_BIN"

# ── [4/6] 版本号(可选更新) ─────────────────────────────────────
step "Resolving version..."
[ -f "$PKG_JSON" ] || die "未找到桌面壳package.json: $PKG_JSON"
grep -q '"productName"[[:space:]]*:[[:space:]]*"ThxBro助手"' "$PKG_JSON" \
    || die "package.json 无 productName=ThxBro助手, 确认文件正确"

if [ -n "$VERSION" ]; then
    [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] \
        || die "版本号格式应为 x.y.z, 实际: $VERSION"
    # 只替换 version 字段, 保持package.json其余格式原样(不用JSON反序列化)
    "$PYTHON" - "$PKG_JSON" "$VERSION" <<'PY'
import re
import sys

path, version = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    text = f.read()
new_text, count = re.subn(r'"version":\s*"\d+\.\d+\.\d+"',
                          f'"version": "{version}"', text, count=1)
if count != 1:
    sys.exit("未找到 version 字段")
with open(path, "w", encoding="utf-8") as f:
    f.write(new_text)
PY
    ok "Version set to $VERSION"
else
    VERSION="$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["version"])' "$PKG_JSON")"
    ok "Using current version $VERSION"
fi

# ── [4.5/6] 构建期服务地址注入(BH轮, 对齐build-exe.ps1) ─────────
# build-config.json随asar打包, main.js运行时读取; 地址必须显式提供,
# 避免省略参数时产物固化为开发机地址导致部署环境无法连接。
step "Writing build-config.json (server endpoints)..."
[ -n "${SERVER_URL:-}" ] || die "缺少服务地址: 请传 --server http://<api-host>:8000 或设置 SERVER_URL"
[ -n "${WEB_URL:-}" ] || die "缺少前端地址: 请传 --web-url http://<web-host> 或设置 WEB_URL"
printf '{"server":"%s","webUrl":"%s"}\n' "$SERVER_URL" "$WEB_URL" \
    > "$APP_DIR/build-config.json" || die "build-config.json 写入失败"
ok "build-config.json: server=$SERVER_URL webUrl=$WEB_URL"

# ── [5/6] 桌面壳打包(electron-builder) ─────────────────────────
step "Building AppImage (electron-builder)..."
TARGETS=(AppImage)
if $WITH_DEB; then TARGETS+=(deb); fi
# 国内镜像: electron 二进制下载走 npmmirror
(
    cd "$APP_DIR"
    ELECTRON_MIRROR="https://npmmirror.com/mirrors/electron/" \
        "$BUILDER" --linux "${TARGETS[@]}" \
        -c.directories.output=release-linux
) || die "electron-builder 失败, 常见原因:
        - electron/AppImage工具链下载超时 → 重试(已设ELECTRON_MIRROR)
        - 缺少系统依赖 → 按提示安装(libfuse2 等)
        - Linux图标缺失 → 当前回退Electron默认图标, 如需品牌图标放 assets/icon.png(512x512)"

# ── [6/6] 产物验证 ─────────────────────────────────────────────
step "Verifying artifacts..."
UNPACKED="$OUT_DIR/linux-unpacked"
ASAR="$UNPACKED/resources/app.asar"
SIDECAR_PACKED="$UNPACKED/resources/sidecar/app_node"
APPIMAGE="$(find "$OUT_DIR" -maxdepth 1 -name '*.AppImage' -print -quit 2>/dev/null || true)"

[ -n "$APPIMAGE" ] && [ -f "$APPIMAGE" ] || die "未找到AppImage产物, 检查 electron-builder 日志"
[ -f "$ASAR" ] || die "未找到asar: $ASAR"

# 6a.asar必需文件门禁(对齐 build-exe.ps1; Linux下 asar list 用'/'分隔)
REQUIRED_ASAR_FILES=(
    "/main.js" "/app-info.js" "/auth_flow.js" "/menus.js" "/mode_state.js" "/frame_codec.js"
    "/version_cache.js" "/preload.js" "/web-preload.js" "/package.json" "/build-config.json"
    "/renderer/index.html" "/renderer/renderer.js" "/renderer/style.css"
)
ASAR_LIST_BIN="$APP_DIR/node_modules/.bin/asar"
if [ ! -x "$ASAR_LIST_BIN" ]; then
    ASAR_LIST_BIN="npx --yes asar"
fi
# shellcheck disable=SC2086
ASAR_TEXT="$(cd "$APP_DIR" && $ASAR_LIST_BIN list "$ASAR" 2>/dev/null)" \
    || die "asar list 失败, 门禁无法执行"
MISSING=()
for f in "${REQUIRED_ASAR_FILES[@]}"; do
    grep -Fxq "$f" <<<"$ASAR_TEXT" || MISSING+=("$f")
done
if [ ${#MISSING[@]} -gt 0 ]; then
    die "asar缺失必需文件: ${MISSING[*]}
       排查: build.files清单遗漏 或 源码文件缺失(打包前勿误删)"
fi
ok "asar必需文件门禁通过(${#REQUIRED_ASAR_FILES[@]}项)"

# 6b.sidecar必须打进resources(否则装完启动即'连接器不存在')
[ -f "$SIDECAR_PACKED" ] || die "resources/sidecar/app_node 缺失: 检查 package.json build.linux.extraResources"
MAGIC="$(head -c 4 "$SIDECAR_PACKED" | od -An -tx1 | tr -d ' \n')"
[ "$MAGIC" = "7f454c46" ] || die "打包进resources的sidecar不是Linux ELF(魔数=$MAGIC)"
chmod +x "$SIDECAR_PACKED"
ok "sidecar已打包(ELF, $(du -h "$SIDECAR_PACKED" | cut -f1))"

SIZE_MB="$(du -m "$APPIMAGE" | cut -f1)"
echo ""
echo "========================================"
echo "  打包完成 (v$VERSION)"
echo "========================================"
echo "AppImage: $APPIMAGE (${SIZE_MB} MB)"
echo "免安装:   $UNPACKED/app-desktop"
echo "提示:     desktop侧代码变更后务必去掉 --skip-sidecar 全量重打"
