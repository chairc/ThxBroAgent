# 沙箱服务

基于 Ubuntu 22.04 构建的沙箱环境，提供隔离的代码执行、浏览器自动化和远程桌面访问能力。

## 技术栈

- Ubuntu 22.04
- Python 3.10 + FastAPI
- Node.js 24 (LTS)
- Chromium (浏览器自动化)
- Xvfb + x11vnc + websockify (虚拟显示 + VNC)
- Supervisor (进程管理)

## 目录结构

```text
sandbox/
├── Dockerfile / Dockerfile.base / Dockerfile.runtime  # 三层镜像构建
├── build.sh  # 镜像构建脚本
├── supervisord.conf  # 进程编排（FastAPI / Chrome / Xvfb / VNC / callback_agent）
├── callback_agent.py  # 后台任务完成状态轮询与 API 异步回调代理
├── app/
│   ├── main.py  # FastAPI 入口
│   ├── core/  # 配置、中间件、Token 鉴权、指标与字体初始化
│   ├── services/  # 文件、Shell、Python 内核与 Supervisor 管理（见 app/services/README.md）
│   ├── interfaces/  # 路由端点、响应模型与统一异常
│   └── models/  # 文件、Shell 与 Supervisor 领域模型
├── scripts/  # 契约导出脚本 export_openapi.py
├── openapi.json  # 端点契约快照（api 侧契约测试基准）
├── pyproject.toml / requirements.txt / uv.lock  # 依赖声明与锁定
├── .devops/  # 本地开发容器
└── test_supervisor_timeout.py  # Supervisor 超时销毁测试
```

## 架构

沙箱通过 Supervisor 管理多个进程：

| 进程 | 端口 | 说明 |
|------|------|------|
| FastAPI | 8080 | REST API（文件操作、Shell 执行） |
| Chrome | 8222 (内部) | 浏览器实例 |
| socat | 9222 | Chrome DevTools Protocol 代理 |
| Xvfb | - | 虚拟显示器 (:1) |
| x11vnc | 5900 | VNC 服务 |
| websockify | 5901 | WebSocket VNC 代理 |

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/file/read-file` | 读取文件 |
| POST | `/api/file/write-file` | 写入文件 |
| POST | `/api/file/replace-in-file` | 替换文件内容 |
| POST | `/api/file/search-in-file` | 文件内搜索 |
| POST | `/api/file/find-files` | 查找文件 |
| POST | `/api/file/upload-file` | 上传文件 |
| GET | `/api/file/download-file` | 下载文件 |
| POST | `/api/file/check-file-exists` | 检查文件是否存在 |
| POST | `/api/file/delete-file` | 删除文件 |
| POST | `/api/shell/exec-command` | 执行命令 |
| POST | `/api/shell/read-shell-output` | 读取 Shell 输出 |
| POST | `/api/shell/wait-process` | 等待进程结束 |
| POST | `/api/shell/write-shell-input` | 写入交互式 Shell 输入 |
| POST | `/api/shell/kill-process` | 终止进程 |
| POST | `/api/python/exec-script` | 执行 Python 脚本（内核预热，超时隔离） |
| GET | `/api/supervisor/status` | 获取进程状态 |
| POST | `/api/supervisor/stop-all-processes` / `shutdown` / `restart` | 进程控制 |
| POST | `/api/supervisor/activate-timeout` / `extend-timeout` / `cancel-timeout` | 空闲销毁超时计时器控制 |
| GET | `/api/supervisor/timeout-status` | 查询超时计时器状态 |

## 本地开发

### 使用开发容器

```bash
cd .devops
docker compose up -d

# SSH 连接到开发容器
ssh root@localhost -p 2222
# 密码: root
```

### 启动服务

在容器内或本地：

```bash
# 安装依赖
pip3 install -r requirements.txt

# 启动 API 服务
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

## Docker 部署

沙箱服务镜像通过 `docker/docker-compose.yml` 的 `sandbox` 服务（`build.context = ./sandbox`）构建为 `${SANDBOX_IMAGE:-sandbox:latest}`。运行时默认由 API 通过 Docker Socket **按需创建会话级沙箱容器**（预热池 + 空闲休眠 + 销毁；支持 `standalone` / `swarm` 调度）；如配置 `SANDBOX_ADDRESS=sandbox`，API 则复用 Compose 中的固定沙箱容器（`<project>-sandbox-1`）。API 容器需挂载 `/var/run/docker.sock`。

> 首次部署或修改沙箱代码后需重新构建镜像（`./docker/build.sh sandbox` 或 `./deploy.sh`；沙箱分为 `Dockerfile.base → Dockerfile.runtime → Dockerfile` 三层）。

### 端口说明

沙箱容器端口仅在容器网络内部可访问，不对外暴露：

- `8080` - FastAPI REST API
- `9222` - Chrome DevTools Protocol
- `5900` - VNC RFB
- `5901` - WebSocket VNC（API 服务通过此端口代理 VNC 到前端）

契约变更后运行 `python scripts/export_openapi.py` 刷新 `openapi.json`；`test_supervisor_timeout.py` 隔离 RPC 和定时线程，验证激活、续时及重复取消。
