# ThxBro 通用 AI Agent 系统

> 可私有化部署的"AI 员工"：自然语言下达任务，Agent 自主规划、调用工具、在隔离沙箱中执行，并通过 SSE 实时返回结果。
>
> A2A + MCP 协议 | 沙箱隔离执行 | 多模态能力 | SSO 单点登录 | 知识库 · 长期记忆 · Bot 平台 · 定时任务

---

## 目录

- [这是什么](#这是什么)
- [核心能力](#核心能力)
- [架构一览](#架构一览)
- [快速开始](#快速开始)
- [配置怎么改](#配置怎么改)
- [项目结构](#项目结构)
- [技术栈](#技术栈)
- [文档导航](#文档导航)
- [上线前安全须知](#上线前安全须知)
- [常见问题](#常见问题)
- [许可证](#许可证)

---

## 这是什么

ThxBro 是一套完整的通用 AI 智能体系统。用户用自然语言描述目标，系统负责拆解任务、选择工具、执行并交付结果；所有数据与服务运行在自有服务器上。

- **自主执行**：Planner 规划 + ReAct 工具循环，必要时拆分子任务并行推进
- **操作电脑**：在隔离沙箱中执行 Shell、Python、浏览器自动化，支持 VNC 远程桌面
- **连接外部**：MCP 接入外部工具，A2A 接入其他 Agent，Bot 平台承载群聊与自动化
- **企业就绪**：OIDC 单点登录、用户/角色/权限、审计与内容治理、可观测性
- **双端交付**：Web 控制台 + 桌面端（Electron），桌面连接器可在用户本机受控执行命令

---

## 核心能力

| 模块 | 能力 | 入口 |
| --- | --- | --- |
| 会话与 Agent | Planner + ReAct、轻量直答、SSE 流式、断连补发、Redis Stream 任务队列 | `/api/sessions` |
| 项目管理 | 项目空间与会话归属 | `/api/projects` |
| 任务账本 | 跨会话聚合进行中任务与工作产物 | `/api/tasks/ledger` |
| 知识库 | 文档导入、分块、FTS 检索；配置 Embedding 后启用向量检索 | `/api/knowledge` |
| 资料库（文件库） | 目录/文件树、正文编辑、共享/外链、配额与 Agent 授权（功能开关） | `/api/drive` |
| 用户记忆 | 长期记忆读写、自动抽取与压缩 | `/api/memories` |
| 技能中心 | 技能目录、版本、安装、收藏、上传、对话提炼 | `/api/skills` |
| 定时任务 | APScheduler 调度、模板任务、Webhook/MCP 事件触发 | `/api/scheduled-tasks` |
| Bot 平台 | Bot 注册表、运行时、群聊编排、Token 预算（功能开关） | `/api/bots` |
| A2A 入站 | Agent Card、消息接收、任务收口（功能开关） | `/api/a2a` |
| 文件与对象存储 | 上传/下载、预签名、MinIO / 腾讯 COS / 阿里 OSS | `/api/files` |
| 桌面端 | Electron 双窗 + 本地节点连接器 | `/api/connector/ws` |
| 管理端 | 用户/角色/权限、内容治理、MCP/A2A、用量、系统设置 | `/api/admin` |
| 权限与组织 | RBAC 双作用域（平台/组织）、路由策略与授权审计、组织控制台（功能开关） | `/api/admin`、`/api/organization` |
| 账号与注册 | 手机号/邮箱登录、第三方登录、自助注销与恢复期 | `/api/auth` |
| 多模态 MCP | 视觉/OCR/语音/视频/绘图（独立服务，经 MCP 管理界面接入） | `mcp-multimodal/` |

> Bot、A2A 入站等能力由代码内置功能开关控制，默认关闭；关闭态与会话/工具旧链路行为一致。开关位置见 [api/app/core/features.py](api/app/core/features.py)。

---

## 架构一览

**开发环境**：后端全容器化，前端本地 `pnpm dev`（HMR）。

```text
浏览器
  ├── 前端  pnpm dev :3000  ──►  http://<后端IP>:8000/api
  └── 后端  Docker
        └── Nginx :8000（token + IP 一致性哈希）
              ├── 3 × API :8000（每副本 2 workers）
              │     ├── PgBouncer :5432 ──► PostgreSQL :5432
              │     ├── Redis :6379
              │     ├── MinIO :9000
              │     ├── Sandbox（按需创建，预热池 + 空闲休眠）
              │     └── SearXNG :8080（profile 启用）
              └── api-migrate（一次性 Alembic 迁移）
```

**生产环境**：前后端全容器化，Nginx 统一入口；支持内网 HTTP 与公网 HTTPS 两种形态。

```text
浏览器  http://<内网域名> 或 https://<公网域名>
  └── Nginx :80 / :443（或边缘 Nginx 终止 TLS 后转发）
        ├── /api/ ──► 3 × API :8000 ──► PgBouncer ──► PostgreSQL
        │                     ├── Redis（--requirepass）
        │                     ├── MinIO
        │                     └── Sandbox
        └── /     ──► UI 容器 :3000（Next.js standalone）
```

生产端口对外为 `80` / `443`，并额外映射 `8000`（桌面连接器固定入口）与 `3000`（文档/SSO 回调常用入口），二者均由 Nginx 统一代理。

---

## 快速开始

### 前置要求

| 项 | 开发机 | 生产服务器 |
| --- | --- | --- |
| 操作系统 | Windows 10+ / macOS 12+ / Ubuntu 20.04+ | Ubuntu 22.04+ |
| Docker | Docker Desktop 27+（含 Compose v2） | Docker Engine 27+ + Compose v2 |
| Node.js | 20 LTS+ | 不要求（前端已容器化） |
| pnpm | 9+ | 不要求 |
| 资源 | 8 GB 内存 / 20 GB 磁盘 | 8 核 CPU / 32 GB 内存 / 100 GB SSD |

沙箱镜像较大（3 GB 以上），首次构建需要较多内存与时间。完整要求见 [部署配置指南](部署配置指南.md#3-环境要求)。

### 方式一：本地开发（后端容器 + 前端本地）

```bash
# 1. 拉取代码
git clone <your-repo-url> && cd ThxBro

# 2. 准备开发环境变量（仓库只提供模板，.env 不入库）
cp .env.development.example .env
#    按需修改 OIDC 测试 IdP、端口等（模型在管理端「模型供应商」录入）

# 3. 启动后端（Linux / macOS）
chmod +x deploy.sh
./deploy.sh development
#    Windows：
#    .\deploy.ps1

# 4. 启动前端（新终端）
cd ui
cp .env.local.example .env.local
#    将 NEXT_PUBLIC_API_BASE_URL 改为 http://<后端IP>:8000/api
#    将 NEXT_DEV_ORIGIN 改为开发机 IP（局域网访问 HMR 需要）
pnpm install
pnpm dev          # 默认 http://localhost:3000（端口见 ui/package.json）

# 5. 验证
curl http://localhost:8000/api/status/live   # 返回 200
```

- API 文档：<http://localhost:8000/docs>
- 前端入口：<http://localhost:3000>
- 开发 SSO 回调：`http://<开发机IP>:3000/callback`（需在测试 IdP 后台注册）

> `deploy.sh development` 只启动后端基础设施与 API 副本；前端始终本地运行。未配置 OIDC 时，可先初始化管理员再用手机号/密码登录，命令见 [部署配置指南 5.5](部署配置指南.md#55-初始化管理员)。

### 方式二：生产部署（全栈容器化）

```bash
# 1. 拉取代码（默认部署目录 /opt/app，可用 APP_DIR 覆盖）
git clone <your-repo-url> /opt/app && cd /opt/app

# 2. 创建生产配置，逐项替换敏感值
cp .env.production.example .env
vi .env
#   至少确认：ENV=production、POSTGRES_PASSWORD、REDIS_PASSWORD、SECRET_KEY、
#   CORS_ALLOWED_ORIGINS、OIDC_*、OSS_*、SEARXNG_SECRET

# 3. 一键部署（默认 production）
sed -i 's/\r$//' deploy.sh && chmod +x deploy.sh
./deploy.sh
#    Windows：.\deploy.ps1 -Environment production

# 4. 首次部署初始化管理员（可选，OIDC 未就绪时先用密码登录）
docker compose --env-file .env \
  -f docker/docker-compose.yml -f docker/docker-compose.prod.yml \
  exec -e BOOTSTRAP_ADMIN_PASSWORD='<强密码>' api \
  python scripts/bootstrap_admin.py --username admin

# 5. 验证
curl http://localhost/api/status/live        # 返回 200
#    浏览器访问 http://<域名> 或 https://<域名>
```

部署脚本会完成：校验 `.env` → 清理残留沙箱 → 构建镜像 → 启动全栈（`api-migrate` 先迁移）→ 健康检查 → SSO 双域名与对象存储冒烟验证。脚本**只校验、不覆盖**已有 `.env`。

### 开发 vs 生产

| 维度 | 开发 | 生产 |
| --- | --- | --- |
| 启动命令 | `./deploy.sh development` / `.\deploy.ps1` | `./deploy.sh` / `.\deploy.ps1 -Environment production` |
| 前端 | 本地 `pnpm dev` :3000 | UI 容器，经 Nginx 代理 |
| 入口 | Nginx :8000 | Nginx :80 / :443（另映射 8000、3000） |
| 环境模板 | `.env.development.example` | `.env.production.example` |
| 数据库密码 | 默认 `postgres` | 必须替换 |
| Redis | 无密码 | `--requirepass` |
| 配置校验 | 宽松 | `_assert_production_secrets()` 拒绝默认密钥与 `CORS=*` |
| SSO | 测试 IdP | 正式 IdP，支持内外网双域名 |

---

## 配置怎么改

配置优先级从高到低：

```text
环境变量（.env） > 管理端系统设置（DB 覆盖） > 应用配置（api/config.yaml） > 代码默认值（api/app/core/config.py）
```

| 改动 | 生效方式 |
| --- | --- |
| `api/config.yaml`（Agent/搜索/记忆/自动化） | bind mount + 配置签名热重建，下一次请求生效，无需重启 |
| 管理端系统设置（DB 覆盖） | 保存后递增版本号并热加载，下一次请求生效 |
| `.env` | 需重建容器（`docker compose ... up -d --force-recreate --scale api=3`） |
| Nginx 配置 | `nginx -s reload`；文件被替换为新 inode 时需 `--force-recreate nginx` |
| 后端/前端代码 | 重新执行 `./deploy.sh` |

- 模型配置在管理端「系统管理 → 模型供应商」录入，密钥加密落库，不再写入 `.env` 或 `config.yaml`。
- 完整变量清单、默认值与校验规则见 [部署配置指南 第 6 章](部署配置指南.md#6-环境变量参考)。
- `config.yaml` 各段落说明见 [部署配置指南 第 7 章](部署配置指南.md#7-应用配置apiconfigyaml)。

### SSO 单点登录

系统使用标准 OIDC 授权码 + PKCE。最少需要四个变量：

```env
OIDC_ISSUER=https://<idp>/realms/<realm>
OIDC_CLIENT_ID=<client-id>
OIDC_CLIENT_SECRET=<client-secret>
OIDC_REDIRECT_URI=https://<your-domain>/callback
```

内外网双域名、issuer 选择、登出与排错见 [部署配置指南 第 8 章](部署配置指南.md#8-sso-单点登录)。

---

## 项目结构

```text
ThxBro/
├── api/                    # 后端：Python 3.12 + FastAPI，分层架构
│   ├── app/
│   │   ├── bootstrap/      #   组合根：依赖装配 + 生命周期
│   │   ├── core/           #   配置、安全、功能开关、指标
│   │   ├── interfaces/     #   HTTP/SSE/WS 路由、Schema、中间件
│   │   ├── application/    #   业务用例编排（sessions/agents/bots/…）
│   │   ├── domain/         #   领域模型、Agent/Flow/Tool、端口
│   │   └── infrastructure/ #   持久化、外部客户端、存储、观测
│   ├── alembic/            #   数据库迁移
│   ├── config.yaml         #   应用配置（Agent/搜索/记忆/自动化；模型配置在 DB）
│   └── scripts/            #   管理员引导、技能入库、凭证加密
├── ui/                     # 前端：Next.js 16 + React 19 + TypeScript
│   ├── src/app/            #   路由：对话/登录/知识库/技能/Bot/自动化/管理端
│   ├── src/components/     #   按业务域分组的组件（含权限门控）
│   └── src/lib/            #   API 客户端、SSE、会话状态、访问控制、文件预览
├── desktop/                # 桌面端：Electron 壳 + Python 本地节点
├── mcp-multimodal/         # 多模态 MCP 服务（独立 compose）
├── docker/                 # 编排、Nginx、PgBouncer、MinIO、SearXNG、监控、沙箱
├── docs/                   # 角色化文档（架构/后端/前端/部署/调试/结构/权限）
├── scripts/                # 沙箱清理、dc 快捷命令、Swarm 初始化
├── .specs/                 # Spec Coding 规约与工作流
├── deploy.sh / deploy.ps1  # Linux / Windows 一键部署
├── build-linux.sh / build-exe.ps1  # 桌面端打包
├── .env.development.example
├── .env.production.example
├── 部署配置指南.md
└── README.md
```

各子目录的职责与约束见 [docs/06-project-structure.md](docs/06-project-structure.md)。

---

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.12、FastAPI、SQLAlchemy 2.0 (async)、Alembic、Pydantic v2 |
| 前端 | Next.js 16、React 19、TypeScript、Tailwind CSS 4、Radix UI |
| 桌面端 | Electron 33 + Python sidecar（PyInstaller / NSIS / AppImage） |
| 数据库 | PostgreSQL 15（pgvector）+ PgBouncer |
| 缓存/队列 | Redis 7.2（缓存、Stream、Pub/Sub、锁、分布式信号量） |
| 对象存储 | MinIO（默认）/ 腾讯 COS / 阿里 OSS |
| 网关 | Nginx（一致性哈希、SSE、WebSocket、限流、SSL） |
| 沙箱 | Ubuntu 22.04 + Chromium + LibreOffice + VNC + Python/Node |
| LLM | 多厂商（OpenAI 兼容 / Anthropic / Gemini），数据库模型目录（问答主模型 + 分类/规划/视觉角色） |
| 协议 | MCP（streamable-http）+ A2A |
| 可观测性 | Prometheus + Grafana + node-exporter |
| 编排 | Docker Compose（可选 Swarm 多宿主沙箱） |

---

## 文档导航

| 文档 | 读者 | 内容 |
| --- | --- | --- |
| [部署配置指南](部署配置指南.md) | 运维 / 部署 | 部署、环境变量、config.yaml、SSO、Nginx、监控、备份、FAQ |
| [docs/README.md](docs/README.md) | 所有人 | 文档总入口与阅读路径 |
| [docs/01-architecture-overview.md](docs/01-architecture-overview.md) | 架构师 | 分层、业务域、Agent 执行模型、工具系统、安全设计 |
| [docs/02-backend-development.md](docs/02-backend-development.md) | 后端 | 分层规范、Agent/工具、API/SSE、迁移、测试 |
| [docs/03-frontend-development.md](docs/03-frontend-development.md) | 前端 | 页面/组件、API 与认证、SSE、状态管理、测试 |
| [docs/04-deployment-operations.md](docs/04-deployment-operations.md) | 运维 | 部署架构、镜像、日常运维、备份恢复、故障排查 |
| [docs/05-local-debugging.md](docs/05-local-debugging.md) | 全角色 | 本地环境、单测、断点、集成调试、性能调试 |
| [docs/06-project-structure.md](docs/06-project-structure.md) | 全角色 | 目录结构、命名约定、README 同步约定 |
| [docs/07-permission-framework.md](docs/07-permission-framework.md) | 全角色 | RBAC 双作用域、路由策略、授权审计、前端门控与资产权限 |
| [docker/README.md](docker/README.md) | 运维 | 容器编排、镜像构建、Nginx 模式、监控、Swarm |
| [desktop/README.md](desktop/README.md) | 桌面端 | 运行链路、安全防线、打包与发版 |
| [api/README.md](api/README.md) | 后端 | 接口、配置、分层结构、本地开发 |
| [ui/README.md](ui/README.md) | 前端 | 页面结构、API 地址、SSO、测试与构建 |
| [mcp-multimodal/readme.md](mcp-multimodal/readme.md) | 多模态 | 多模态 MCP 服务部署与工具说明 |
| [.specs/README.md](.specs/README.md) | 贡献者 | Spec Coding 工作流与变更分级 |

---

## 上线前安全须知

1. **替换所有默认密钥**：`SECRET_KEY`、`POSTGRES_PASSWORD`、`REDIS_PASSWORD`、`SEARXNG_SECRET`、`MINIO_ROOT_*`、`OSS_ACCESS_KEY/SECRET_KEY`、`GRAFANA_ADMIN_PASSWORD`。
2. **保护 `.env`**：`.env` 已被 `.gitignore` 排除，禁止提交真实值；只提交 `*.example` 模板。
3. **模型密钥加密落库**：模型密钥只在管理端录入并由 `CREDENTIAL_ENCRYPTION_KEY` 加密存储，接口不回传明文。
4. **CORS 不可为 `*`**：生产必须显式列出前端域名，否则启动校验会拒绝。
5. **凭证加密密钥独立备份**：`CREDENTIAL_ENCRYPTION_KEY` 丢失将导致已加密凭证不可恢复。
6. **最小化端口暴露**：仅开放 `22`、`80`、`443`；数据库、Redis、MinIO 只绑定 `127.0.0.1`。

> 生产环境启动时会执行 `_assert_production_secrets()`（[config.py](api/app/core/config.py)）拦截明显不安全的配置，但覆盖并不完整，仍需按 [生产上线检查清单](部署配置指南.md#58-生产上线检查清单) 人工确认。

---

## 常见问题

| 现象 | 优先排查 |
| --- | --- |
| API 容器反复重启 | `.env` 是否仍有 `CHANGE_ME_*`、`SECRET_KEY` 是否仍为默认值；`docker compose logs api` |
| 沙箱创建失败 | Docker Socket 是否挂载、`sandbox:latest` 镜像是否存在、网络是否可用 |
| 搜索不工作 | `COMPOSE_PROFILES=searxng` 是否启用；搜索链路为 DeepSeek Search → SearXNG（Bing 兜底已移除） |
| 前端连不上后端 | `ui/.env.local` 的 `NEXT_PUBLIC_API_BASE_URL` 是否正确、后端是否健康 |
| SSO 回调 302 / 令牌交换失败 | 回调地址是否与 IdP 注册完全一致；分流域名是否解析到内网地址 |

更多问题与命令见 [部署配置指南 第 12 章](部署配置指南.md#12-故障排查)。

---

## 许可证

见 [LICENSE](LICENSE)。
