# 桌面端助手

桌面端采用「云端大脑 + 本地双手」的双窗形态：

- **Web 主窗**：直接加载云端 Web 应用，登录、会话、知识库与浏览器一致；
- **连接器面板窗**：本地 Electron 页面，展示节点状态、命令审批、目录授权与配置；
- **app_node sidecar**：Python 本地节点进程，经出站 WSS 连接云端 API，在用户本机受控执行 Agent 下发的命令。

```
desktop/
├── app/                      # Electron 壳
│   ├── main.js               # 主进程：窗口/托盘/菜单/登录态捕获/sidecar 生命周期/版本检查
│   ├── auth_flow.js          # 认证纯决策层（JWT 预检、刷新节流、失效分类、登录接管）
│   ├── mode_state.js         # 权限模式 auto/confirm/readonly 校验与规范化
│   ├── menus.js              # 应用菜单/标题条弹层/托盘菜单模板
│   ├── frame_codec.js        # sidecar stdin 帧编码（非 ASCII → \uXXXX）
│   ├── version_cache.js      # 升级后前端资源缓存清理判定
│   ├── app-info.js           # 应用名称单一事实源
│   ├── preload.js            # 连接器面板桥接
│   ├── web-preload.js        # Web 主窗桥接（标题条/菜单）
│   ├── renderer/             # 连接器面板与自绘标题条页面
│   ├── build-config.json     # 构建期注入的服务地址（随 asar 打包）
│   ├── tests/                # node:test 单元测试
│   └── package.json          # Electron / electron-builder 配置
└── connector/                # Python 本地节点（职责与安全边界见 connector/README.md）
    ├── app_node.py           # WSS 客户端 + 安全三检 + 命令执行 + JSON-lines 控制协议
    ├── app_index.py          # 本地文件索引（@app-index build/search/status）
    ├── build_runtime.py      # 组装 Windows 内嵌 Python 运行时（办公数据栈）
    ├── app_node.spec         # PyInstaller Windows 打包配置
    ├── dist/                 # 打包产物 app_node(.exe)
    └── runtime/              # 内嵌 Python 与 manifest（Windows）
```

## 运行链路

1. Web 主窗加载 `webUrl`，用户在页面内完成 SSO 登录；
2. 主进程轮询主窗 `localStorage` 的 `auth_token` / `auth_refresh_token` 捕获登录态，refresh token 经 `safeStorage` 加密后持久化到 `userData/config.json`；
3. access token 到期前自动调用 `/api/auth/refresh`，并通过 `set_token` 帧热推送给 sidecar；
4. 主进程以 `--control` 模式拉起 `app_node`，参数包含服务地址、token、授权目录与审批模式；
5. sidecar 连接 `${server}/api/connector/ws`（WSS，8MB 帧上限），上报节点信息并接收 Agent 命令；
6. 命令执行结果经 stdout JSON-lines 回传面板，同时上行给云端；审批请求由面板弹窗完成。

### sidecar 控制协议

- **stdout 事件**：`status`（starting/online/offline/shutdown）、`pending_command`、`pending_dirs`、`command_result`
- **stdin 决策**：`approve`（allow/always/deny）、`set_mode`、`set_dirs`、`set_token`、`shutdown`
- 非 ASCII 内容统一经 `frame_codec.toFrame` 转义，避免 PyInstaller 子进程按 GBK 解码导致中文目录失效。

### 安全防线（均在本地节点侧）

- **授权目录白名单**：命令工作目录必须位于 `--dirs` 授权目录内，否则拒绝；
- **命令审批**：`auto` 自动放行 / `confirm` 逐条审批（默认）/ `readonly` 只读拒绝；只读命令白名单免审批，`Always-Allow` 按程序名跨会话持久化；
- **高危命令拦截**：格式化、递归强删、关机/重启等内置黑名单直接拒绝；
- **内建只读能力**：`@app-fs list/read/write/upload`（读取 32KB、写入 512KB、上传 6MB 上限，路径防逃逸）、`@app-index`、`@main-app open <alias>`（白名单应用启动器，零 shell 拼接）；
- 审批等待超时默认拒绝（fail-safe）。

## 本地开发

### 1. 安装依赖

```bash
# Electron 壳
cd desktop/app
npm install            # 或 pnpm install

# 本地节点（Python 3.10+）
cd ../connector
pip install websockets
```

### 2. 开发模式启动

```bash
cd desktop/app
npm start              # electron .
```

开发态默认值：

- `server`：`http://localhost:8000`
- `webUrl`：`http://localhost:3000`
- 可通过环境变量 `TB_SERVER` / `TB_WEB_URL` 覆盖；
- 打包态优先读取 `build-config.json`，其次使用内置正式地址。

> 开发态直接 `npm start` 时，若 `desktop/connector/dist/app_node(.exe)` 不存在，连接器会提示 offline。可先单独运行 `python app_node.py --server http://localhost:8000 --token <JWT> --dirs <目录>` 验证节点能力（控制台模式，y/n 审批）。

### 3. 单元测试

```bash
cd desktop/app
npm test               # node --test tests/*.test.js
```

当前覆盖 `frame_codec.js` 的帧编码与双流逐字节解码（中文/表情与输入协议），测试说明见 [desktop/app/tests/README.md](app/tests/README.md)。

## 打包 Windows 安装包

前置：

- Python（需 `PyInstaller` + `websockets`）
- Node.js + pnpm
- `app_node.spec` 中引用的 OpenSSL DLL 路径可按本机 conda 安装位置调整

```powershell
# 仓库根目录执行；-ServerUrl/-WebUrl 必填（也可用 TB_SERVER/TB_WEB_URL 环境变量）
.\build-exe.ps1 -ServerUrl http://<api-host>:8000 -WebUrl http://<web-host>:3000
.\build-exe.ps1 -Version 0.5.10 -ServerUrl http://<api-host>:8000 -WebUrl http://<web-host>:3000
.\build-exe.ps1 -ServerUrl http://<api-host>:8000 -WebUrl http://<web-host>:3000 -SkipSidecar
.\build-exe.ps1 -ServerUrl http://<api-host>:8000 -WebUrl http://<web-host>:3000 -SkipRuntime -SkipSidecar
```

流程：前置检查 → 内嵌 Python 运行时（Python 3.12 embeddable + pandas/openpyxl/python-docx/python-pptx/pypdf/requests，manifest 哈希锁定）→ PyInstaller 打包 sidecar → 写入版本号与 `build-config.json` → electron-builder（NSIS）→ 产物验证。

产物：

- `desktop/app/release/XXXX助手 Setup <版本>.exe`
- `desktop/app/release/win-unpacked/`（免安装目录）

构建脚本会对 `app.asar` 做必需文件门禁，缺少 `main.js`、`build-config.json` 等文件时直接失败。

## 打包 Linux AppImage

```bash
./build-linux.sh --server http://<api-host>:8000 --web-url http://<web-host>:3000
./build-linux.sh -v 0.5.10 --server ... --web-url ...
./build-linux.sh --deb --server ... --web-url ...     # 额外产出 .deb
```

产物：`desktop/app/release-linux/XXXX助手-<版本>.AppImage` 与 `linux-unpacked/`。

与 Windows 的差异：

- PyInstaller 不支持交叉编译，Linux 包必须在 Linux 上构建；
- 内嵌 Python 运行时为 Windows embeddable 专属，Linux 侧跳过，sidecar 回退系统 `python3`；
- `--server` / `--web-url` 必须显式提供，避免产物误连开发机。

## 升级与发版

- 桌面端启动时匿名请求 `GET /api/desktop/latest-release`，发现更高版本后弹窗引导下载；
- 管理端通过 `/api/admin/desktop-releases` 发布版本、说明与下载地址；
- 正式发版必须显式传入生产域名：`-ServerUrl` / `-WebUrl`（Windows）或 `--server` / `--web-url`（Linux）；
- 桌面侧代码变更后不要使用 `-SkipSidecar`，需全量重打。

## 常见问题

| 现象 | 排查方向 |
| --- | --- |
| 连接器一直离线 | `dist/app_node` 是否存在；主窗是否已登录；授权目录是否为空；面板错误日志 |
| 握手 403 | token 过期或被吊销；主进程会自动刷新，仍失败需重新登录 |
| 中文授权目录不生效 | 确认使用最新版本；stdin 帧必须经 `frame_codec` 转义 |
| 升级后仍显示旧页面 | `version_cache` 按应用版本清理 HTTP 缓存，确认版本号已变更 |
| 开发包升级后仍连开发机 | 打包态会自动迁移指向 `localhost`/开发机的历史 `config.json` 地址 |
| 页面白屏（虚拟机/远程桌面） | 已默认禁用 GPU 硬件加速；检查 `TB_WEB_URL` 是否可达 |

## 相关文档

- [根 README](../README.md)：系统整体架构与部署
- [部署配置指南](../部署配置指南.md)：服务端部署、连接器入口与 SSO
- [api/README.md](../api/README.md)：`/api/connector/ws` 与桌面版本接口
- [ui/README.md](../ui/README.md)：Web 主窗加载的前端应用
