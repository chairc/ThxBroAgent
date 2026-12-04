# ThxBro 通用 AI Agent 系统

<p align="center">
  <strong>私有化部署 | A2A + MCP 协议 | 沙箱隔离执行 | 多模态能力 | SSO 单点登录 | 知识库 · 长期记忆 · Bot 平台 · 定时任务</strong>
</p>

<p align="center">
  <strong>横向扩展：Nginx 负载均衡 + PgBouncer 连接池 + 多 API 副本 + 沙箱预热池</strong>
</p>

***

## 目录

- [安全提醒：部署前必改的密码与密钥](#安全提醒部署前必改的密码与密钥)
- [这是什么？](#这是什么)
- [核心能力模块](#核心能力模块)
- [系统架构](#系统架构)
- [项目结构](#项目结构)
- [一、项目完整配置清单](#一项目完整配置清单)
- [二、开发环境部署](#二开发环境部署)
- [三、生产环境部署](#三生产环境部署)
- [四、SSO 单点登录配置详解](#四sso-单点登录配置详解)
- [附加：1000 人并发就绪与优化成果](#附加1000-人并发就绪与优化成果)
- [常用运维命令](#常用运维命令)
- [常见问题](#常见问题)
- [技术栈总览](#技术栈总览)
- [相关文档](#相关文档)
- [服务端一键部署](#服务端一键部署)

***

## 安全提醒：部署前必改的密码与密钥

> **仓库中的默认密码 / API Key / 密钥只用于本地开发，任何对外部署前必须逐项替换。** 未修改即上线等同于把数据库、对象存储、登录令牌与搜索服务直接暴露给攻击者。
>
> - `.env` 已被 `.gitignore` 排除，**严禁**把真实值提交到仓库；只提交 `.env.production.example` 模板。
> - `api/config.yaml` 的 `llm_config.api_key` 保持为空，改用 `.env` 的 `LLM_API_KEY` 注入（保存配置不落盘）。
> - 生产环境启动时会执行 `_assert_production_secrets()` 校验（[config.py](api/app/core/config.py)），沿用默认值会被拒绝启动——但校验覆盖不全，仍需按下表人工确认。
> - 若真实密钥曾误提交到 git 历史，删除文件并不等于删除记录，必须立即在服务商侧作废并轮换新密钥。

| 类别       | 配置项                                                                                                              | 默认值 / 占位                                                                                                                                           | 必须改为                                                                 |
| -------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| JWT 签名   | `SECRET_KEY`                                                                                                     | `web-app-secret-key-change-in-production`（[config.py](api/app/core/config.py)）                                                                     | `openssl rand -hex 32` 生成的 64 位 hex                                  |
| 凭证加密     | `CREDENTIAL_ENCRYPTION_KEY`                                                                                      | 留空时由 `SECRET_KEY` 派生                                                                                                                               | 独立 Fernet 密钥（见下方生成命令），与数据库分开备份；丢失将导致已加密凭证不可恢复                        |
| 数据库      | `POSTGRES_PASSWORD` / `SQLALCHEMY_DATABASE_URI`                                                                  | `postgres`（[docker-compose.yml](docker/docker-compose.yml) 兜底）                                                                                     | 强密码，两处保持一致                                                           |
| 缓存       | `REDIS_PASSWORD`                                                                                                 | 空（生产编排才追加 `--requirepass`）                                                                                                                         | 强密码；沙箱与 Redis 同网络，无密码可被清库 / 投毒                                       |
| 搜索引擎     | `SEARXNG_SECRET`                                                                                                 | `dev-searxng-secret-change-in-production`；`docker-stack.yml` 兜底 `changeme`；[settings.yml](docker/searxng/settings.yml) 内置 `searxng-web-app-secret` | `openssl rand -hex 32`                                               |
| 对象存储     | `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` / `OSS_ACCESS_KEY` / `OSS_SECRET_KEY`                                  | `minioadmin`（[config.py](api/app/core/config.py)）                                                                                                  | 强用户名 + 强密码；`OSS_ACCESS_KEY` / `OSS_SECRET_KEY` 与 `MINIO_ROOT_*` 保持一致 |
| LLM 密钥   | `LLM_API_KEY` / `FAST_LLM_API_KEY` / `PLANNER_LLM_API_KEY` / `MULTIMODAL_LLM_API_KEY`                            | 空（回落 `api/config.yaml`，当前为空）                                                                                                                       | 真实 API Key，仅经 `.env` 注入                                              |
| 地图 MCP   | `AMAP_MCP_KEY`                                                                                                   | 空                                                                                                                                                  | 按需配置真实 Key                                                           |
| SSO 单点登录 | `OIDC_CLIENT_SECRET`                                                                                             | 空 / `<IdP应用ClientSecret>`                                                                                                                          | IdP 管理员线下分发的真实值，严禁入库                                                 |
| 超级管理员    | `SUPER_ADMIN_PHONE`                                                                                              | `<手机号>`                                                                                                                                            | 真实管理员手机号（SSO 登录自动授予 `SUPER_ADMIN`）                                   |
| 监控面板     | `GRAFANA_ADMIN_PASSWORD`                                                                                         | 无默认值，缺失则监控栈启动失败                                                                                                                                    | 强密码                                                                  |
| 初始管理员    | `BOOTSTRAP_ADMIN_PASSWORD`                                                                                       | 部署脚本参数                                                                                                                                             | 至少 8 位强密码，首次登录后立即修改                                                  |
| 云存储（可选）  | `TENCENT_COS_SECRET_ID` / `TENCENT_COS_SECRET_KEY` / `ALIYUN_OSS_ACCESS_KEY_ID` / `ALIYUN_OSS_ACCESS_KEY_SECRET` | 空                                                                                                                                                  | 切换对应 provider 时填真实凭据                                                 |

密钥生成命令：

```bash
# JWT / SearXNG 等 64 位 hex 密钥
openssl rand -hex 32

# 凭证加密 Fernet 密钥
python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
```

> 完整部署步骤见 [三、生产环境部署](#三生产环境部署)，逐项确认见 [3.4 生产环境部署检查清单](#34-生产环境部署检查清单)。

***

## 这是什么？

**本项目**是一个通用 AI 智能体（Agent）系统，定位为"AI 员工"：

- **理解需求**：用自然语言描述任务目标
- **自主规划与执行**：自动拆解任务、调用工具、逐步完成
- **操作电脑**：在隔离沙箱中执行代码、操作浏览器、处理文件
- **连接外部服务**：通过 MCP 协议接入外部工具，通过 A2A 协议调用其他 Agent
- **完全私有化**：所有数据和服务运行在自有服务器上
- **SSO 单点登录**：对接企业 OIDC 统一身份认证，一次登录访问所有信任系统

> 核心能力：信息搜集、数据分析、文档撰写、浏览器自动化、代码执行，全程 SSE 流式输出。

***

## 核心能力模块

后端按业务域分层拆分，前端提供对应控制台入口（接口前缀统一挂在 `/api` 下）：

| 模块           | 能力                                                         | 主要入口                                              |
| ------------ | ---------------------------------------------------------- | ------------------------------------------------- |
| 会话与 Agent 执行 | Planner 规划 + ReAct 工具循环、轻量直答、SSE 流式与断连补发、Redis Stream 任务队列 | `/api/sessions`、`/api/sessions/{id}/chat`         |
| 项目管理         | 项目空间管理与会话归属调整                                              | `/api/projects`                                   |
| 任务账本         | 跨会话聚合进行中任务、最近完成与工作产物（只读）                                   | `/api/tasks/ledger`                               |
| 知识库          | 文档导入、分块、FTS 检索；配置 Embedding 后启用向量检索                        | `/api/knowledge`                                  |
| 用户记忆         | 长期记忆读写、自动抽取与压缩                                             | `/api/memories`                                   |
| 技能中心         | 统一技能目录、版本、安装、收藏、上传、对话提炼                                    | `/api/skills`                                     |
| 定时任务与自动化     | APScheduler 调度、模板任务、Webhook/MCP 事件触发、例程与执行历史               | `/api/scheduled-tasks`、`/api/automation/webhook`  |
| Bot 平台       | Bot 注册表、运行时、群聊编排、Token 预算与入站配置（功能开关）                       | `/api/bots`                                       |
| A2A 入站       | Agent Card、消息接收、任务收口（功能开关）                                 | `/api/a2a`                                        |
| 文件与对象存储      | 上传/下载、预签名、MinIO/腾讯 COS/阿里 OSS 适配、会话文件交付                    | `/api/files`                                      |
| 桌面端          | Electron 双窗 + 本地节点连接器，在用户本机受控执行命令                          | `/api/connector/ws`、`/api/desktop/latest-release` |
| 管理端          | 用户/角色/权限、内容治理、MCP/A2A、用量、系统设置、桌面版本发布                       | `/api/admin`                                      |
| 账号与注册        | 邮箱注册/登录、第三方登录与首次补验证、自助注销与 30 天恢复期、到期清理                    | `/api/auth`                                       |
| 多模态 MCP      | 视觉/OCR/语音/视频/绘图（独立服务，经 MCP 管理界面接入）                         | `mcp-multimodal/`                                 |

> Bot / A2A 入站等新能力由代码内置功能开关控制，默认关闭（见 [1.1 环境变量](#11-环境变量根目录-env-文件)），关闭态与会话/工具旧链路行为一致。

***

## 系统架构

### 开发环境架构（后端 Docker + 前端本地 pnpm dev）

```
开发者浏览器
    │
    ├── 前端 (本地 pnpm dev, 端口 3000)
    │       └── ui/.env.local → NEXT_PUBLIC_API_BASE_URL=http://xx.xx.xx.xx:8000/api
    │
    └── 后端 (Docker, deploy.sh / deploy.ps1 一键部署)
            │
            └── Nginx (:8000 HTTP, token+IP一致性哈希)
                    │
                    ├── 3× API (:8000 容器内, 每个 2 workers)
                    │       ├── PgBouncer (:5432, transaction 模式, 80 后端连接) → PostgreSQL (:5432)
                    │       ├── Redis (:6379, maxmemory 2gb, PubSub多路复用+LLM分布式信号量)
                    │       ├── MinIO (:9000, 私有桶 + 预签名下载)
                    │       ├── Sandbox (预热池+空闲休眠, 按需创建; 可切Swarm跨宿主)
                    │       ├── SearXNG (:8080, profile按需启用)
                    │       └── /api/metrics (Prometheus抓取, 内网ACL)
                    │
                    └── api-migrate (一次性, Alembic 迁移先于 API 启动)
```

**特点**：前端本地运行享受 HMR 热更新，后端全容器化，SSO 对接**测试 OIDC IdP**（`OIDC_ISSUER` 指向测试环境 issuer）；`config.yaml` bind mount 单一事实源（UI 改配置即全副本热重建生效）。

### 生产环境架构（全栈容器化 + 内外网双域名）

当前生产为**内外网双域名模式**：内网 `http://xx.a.com`（HTTP 直服）+ 公网 `https://xx.b.com`（经边缘 Nginx 终止 TLS 后转发到部署服务器。

```
用户浏览器 (内网 http://xx.a.com / 公网 https://xx.b.com)
    │
    └── 边缘 Nginx (公网 443 终止 TLS, 80 直转) ──→ 部署服务器
            │
            └── Nginx (:80, prod-http.conf)
                    ├── /api/ ──token+IP一致性哈希──→ 3× API (:8000 容器内, 每 2 workers, restart: always)
                    │                        ├── PgBouncer (:5432, 80后端连接) → PostgreSQL (:5432)
                    │                        ├── Redis (:6379, --requirepass 认证)
                    │                        ├── MinIO (:9000, 私有桶 + 预签名下载)
                    │                        ├── Sandbox (预热池+休眠; 可选 Swarm 跨宿主调度)
                    │                        └── SearXNG (:8080, profile按需启用)
                    │
                    └── / ──→ UI 容器 (Next.js standalone, :3000)
                                 └── NEXT_PUBLIC_API_BASE_URL=/api (同源经 Nginx 反代)
```

**特点**：前后端全容器化，SSO 对接**OIDC IdP**（内网/公网来源可分别配置 `OIDC_ISSUER` / `OIDC_PUBLIC_ISSUER`），日志轮转（50MB×5 份），资源限制（防 OOM），`restart: always` 高可用；容器 DNS 直指公网 + 分流域名静态绑定（规避公司 DNS 污染与分流域名错解析，见 [部署配置指南](部署配置指南.md) 1.4）。

> **部署模式切换**：项目侧通过 `.env` 的 `NGINX_PROD_CONF` 选择 `prod-http.conf`（内网 80 直服，当前使用）或 `prod-ssl.conf`（项目 Nginx 直接终止 HTTPS，配套 `docker/nginx/ssl/*.pem`）。HTTPS 模式为单域名公网部署形态。

### 数据流

1. 用户在浏览器输入需求 → Nginx 转发至后端 API
2. **PlannerAgent**（规划者）分析需求，生成分步执行计划
3. **ReActAgent**（执行者）按计划逐步调用工具完成任务
4. 工具执行发生在隔离的 **沙箱容器**（代码运行、浏览器操作），预热池降低冷启动延迟
5. 结果通过 SSE（Server-Sent Events）实时流式返回前端
6. 任务输入/输出走 Redis Stream，支持多 Worker、跨副本恢复与取消；知识库、记忆与技能在 Agent 装配阶段注入上下文

### 本机文件交付（web/桌面双形态分流）

用户桌面连接器（EXE）在线时，会话注入 `local_shell` 工具组；交付方式按**会话客户端来源**路由（chat 路由层按 UA 标记 `App-Desktop` 识别）：

| 会话来源         | 交付原语                | 链路                                                                                |
| ------------ | ------------------- | --------------------------------------------------------------------------------- |
| web（浏览器）     | `local_upload_file` | 节点 `@app-fs upload` 回传 base64 → 云端组装 → **对象存储上传 + session.files 登记**（用户在会话文件列表下载） |
| desktop（桌面壳） | `local_open_file`   | 节点以系统默认程序打开文件（在用户桌面直接展示，**不经对象存储**）                                               |

实现契约（开发者注意）：

- 节点回传的结构化 JSON 负载（含 base64）**必须从 `result.data.output` 全量解析**；`LocalNodeSandbox.exec_command` 的 `message` 为上下文治理截尾（末 4000 字符），仅作展示。2026-10-23 会话 062a4d39 实证：从 `message` 解析大文件（>2.9KB）负载必然失败，交付静默丢失且 base64 噪声漏入 LLM 上下文。
- 交付回调解码后校验声明字节数（`size`）与实得一致，不符即失败重试，防半截文件入对象存储。
- 交付失败一律返回结构化短文案（剥离原始输出），防 Agent 误读为成功（幻觉"已上传"）。
- `local_read_file` 分页：正文按 `offset/max_chars` 开窗（默认 4000 字符/上限 16000）返回并附续读游标 `next_offset`；节点单文件上限 32KB 不变，协议零变更。
- 会话事件持久化瘦身：工具事件 `function_result.data` 序列化超 32KB 时以 `{"_persist_truncated": true}` 存根替换（`db_session_repository.add_event` 持久化边界），SSE 投影与 LLM 上下文链路不受影响。
- web 会话交付成功后：对话流渲染 `uploaded_files` 附件卡片（按 filepath 从会话文件真相源解析，点击预览/下载），并即时补拉文件列表，无需等待会话结束。

### 服务清单（开发 vs 生产）

| 服务                 | 开发环境                         | 生产环境                                         | 说明                                                              |
| ------------------ | ---------------------------- | -------------------------------------------- | --------------------------------------------------------------- |
| nginx              | Docker (:8000 HTTP)          | Docker (:80 + :8000/:3000；SSL 模式另加 :443)     | 负载均衡网关，token+IP 一致性哈希                                           |
| api                | Docker (3 副本, 每个 2 workers)  | Docker (3 副本, 每个 2 workers, restart: always) | 后端 FastAPI                                                      |
| api-migrate        | Docker (一次性)                 | Docker (一次性)                                 | Alembic 数据库迁移，先于 API 启动                                         |
| pgbouncer          | Docker                       | Docker                                       | PostgreSQL 连接池（transaction 模式）                                  |
| postgres           | Docker                       | Docker                                       | 主数据库（PostgreSQL 15）                                             |
| minio              | Docker (127.0.0.1:9000/9001) | Docker (127.0.0.1:9000/9001)                 | 对象存储（私有桶 + 预签名下载，默认 `OSS_PROVIDER=minio`）                       |
| redis              | Docker (maxmemory 2gb)       | Docker (maxmemory 2gb, --requirepass)        | 缓存/会话/锁/SSE 事件流/PubSub/LLM信号量                                   |
| sandbox            | Docker (按需, 预热+休眠)           | Docker (按需, 预热+休眠)                           | Agent 代码执行沙箱（可选 Swarm 跨宿主）                                      |
| searxng            | Docker (profile, 默认不启动)      | Docker (profile, `COMPOSE_PROFILES=searxng`) | 元搜索引擎（未启用时降级 Bing 兜底）                                           |
| **ui**             | **本地 pnpm dev (:3000)**      | **Docker (:3000, restart: always)**          | **前端 Next.js**                                                  |
| desktop            | 本地运行（非容器）                    | 用户本机安装                                       | 桌面端（Web 主窗 + 本地节点连接器），见 [desktop/README.md](desktop/README.md)  |
| mcp-multimodal     | 可选（独立 compose）               | 可选（独立 compose）                               | 多模态 MCP 服务（视觉/OCR/语音/视频/绘图），见 [mcp-multimodal](mcp-multimodal/) |
| prometheus/grafana | 可选（monitoring 栈）             | 可选（推荐）                                       | 可观测性（见 [部署配置指南](部署配置指南.md) 第 11 章）                              |

***

## 项目结构

```
ThxBro/                        # 仓库根目录(默认部署于 /opt/app, 可自定义项目名称)
├── api/                        # 后端 API 服务（Python 3.12 + FastAPI，分层架构）
│   ├── app/
│   │   ├── bootstrap/          #   组合根：wiring 依赖装配 + lifecycle 生命周期
│   │   ├── core/               #   进程配置、安全、功能开关、指标、时间
│   │   ├── interfaces/         #   接口层：HTTP 路由（16 个业务域）、Schema、中间件、错误映射
│   │   ├── application/        #   应用层：15 个业务域用例编排（sessions/agents/bots/a2a/skills/knowledge/memory/automation/...）
│   │   ├── domain/             #   领域层：领域模型、Agent/Flow/Tool、端口与仓储接口
│   │   └── infrastructure/     #   基础设施层：persistence/external/storage/connector/observability/logging/security
│   ├── alembic/                #   数据库迁移脚本
│   ├── config/                 #   运行时实验开关（experiments.yaml）
│   ├── scripts/                #   运维脚本（管理员引导、技能入库、凭证加密）
│   ├── skills/                 #   技能源文件（仅迁移/回退；生产事实源为数据库）
│   ├── tests/                  #   单元测试（按分层组织）
│   ├── config.yaml             #   应用配置（LLM / Agent / 搜索 / 自动化 / 记忆 / 工具加载）
│   ├── pyproject.toml / requirements.txt / uv.lock
│   ├── Dockerfile / run.sh / dev.sh
│   └── .env.dev.example        #   开发环境变量模板
│
├── ui/                         # 前端 Web 控制台（Next.js 16 + React 19 + pnpm）
│   ├── src/
│   │   ├── app/                #   路由：对话首页、登录/回调、任务账本、知识库、记忆、技能、Bot、自动化、服务配置、管理端
│   │   ├── components/         #   按业务域分组（chat/sessions/projects/tasks/knowledge/memory/skills/bots/automation/services/admin/preview/vnc/ui）
│   │   ├── lib/api/            #   API 客户端封装（fetch + SSE + Token 自动刷新）
│   │   ├── lib/                #   会话事件、任务状态、文件预览、VNC 等纯逻辑
│   │   ├── hooks/              #   数据订阅 Hooks（会话/详情/任务账本等）
│   │   ├── providers/          #   Context Providers（认证、会话、项目、主题、应用设置）
│   │   ├── config/             #   推荐问题、SSO 路由等静态配置
│   │   └── types/              #   类型声明
│   ├── next.config.ts          #   output: "standalone"（生产精简产物）
│   ├── Dockerfile              #   生产镜像（corepack + pnpm + standalone 三阶段）
│   ├── vitest.config.ts        #   单元测试配置
│   ├── ecosystem.config.cjs    #   PM2 启动模板（非容器部署）
│   └── pnpm-workspace.yaml     #   pnpm 工作区配置
│
├── desktop/                    # 桌面端（Electron 壳 + Python 本地节点，详见 desktop/README.md）
│   ├── app/                    #   Electron 主进程/渲染进程/打包配置（Windows NSIS + Linux AppImage）
│   └── connector/              #   本地节点 sidecar（出站 WSS，目录白名单 + 命令审批 + 只读模式）
│
├── mcp-multimodal/             # 多模态 MCP 服务（视觉/OCR/语音/视频/绘图，独立 compose 部署）
│   ├── mcp_multimodal/         #   MCP 工具实现
│   └── docker-compose.yml
│
├── docker/                     # 容器编排与运行期配置（镜像构建上下文 + 网关/存储/监控配置）
│   ├── docker-compose.yml      #   基础服务编排（dev/prod 共用：Postgres/Redis/PgBouncer/MinIO/Sandbox/SearXNG/Nginx/多 API 副本）
│   ├── docker-compose.prod.yml #   生产覆盖编排（新增 UI + HTTPS + 资源限制 + 日志轮转）
│   ├── docker-stack.yml        #   Docker Swarm 多宿主编排（docker stack deploy）
│   ├── build.sh / build.ps1    #   镜像构建脚本
│   ├── sandbox/                #   沙箱服务（Ubuntu 22.04 + Chromium + VNC）
│   │   ├── app/                #     FastAPI 服务（文件操作、Shell 执行）
│   │   ├── supervisord.conf    #     进程管理（Chrome、VNC、API）
│   │   ├── requirements.txt    #     预装 Python 库（pandas/numpy/openpyxl/matplotlib/opencv/rembg...）
│   │   └── Dockerfile          #     含 LibreOffice + poppler + qpdf + pandoc
│   ├── searxng/                #   SearXNG 元搜索引擎配置
│   │   └── settings.yml        #     引擎：Google/Bing/DDG/Wikipedia/Brave，语言 zh-CN
│   ├── pgbouncer/              #   PgBouncer 连接池（基于 postgres:15-alpine）
│   │   ├── Dockerfile          #     非 root 运行 + envsubst 配置模板
│   │   └── pgbouncer.ini.tmpl  #     transaction 模式，80 后端连接
│   ├── nginx/                  #   Nginx 网关配置
│   │   ├── nginx.conf          #     主配置（gzip / WebSocket map / 限流 / 真实IP还原 / 500m 上传限制）
│   │   ├── conf.d/
│   │   │   ├── default.conf    #       开发环境站点配置（HTTP, API 代理 + 前端代理 + SSE/WebSocket）
│   │   │   ├── prod-http.conf  #       生产内网 HTTP 站点配置（80 直服，当前使用）
│   │   │   └── prod-ssl.conf   #       生产 HTTPS 站点配置（HTTP→301 + HTTPS + SSL 终止）
│   │   └── ssl/                #     SSL 证书目录（HTTPS 模式）
│   │       ├── fullchain.pem   #       证书链
│   │       └── privkey.pem     #       私钥
│   ├── minio/                  #   MinIO 对象存储（私有桶初始化、可选 TLS 证书）
│   ├── monitoring/             #   可观测性监控栈（独立启用：Prometheus + Grafana + node-exporter）
│   │   ├── docker-compose.monitoring.yml
│   │   ├── prometheus.yml      #     抓取配置（dns_sd 自动发现 API 副本）
│   │   ├── alerts.yml          #     9 条告警规则
│   │   └── grafana/            #     数据源与五大盘 provisioning
│   └── README.md               #   容器编排与安装部署说明（docker/README.md）
├── scripts/                    # 运维脚本（沙箱清理、dc 快捷命令、Swarm 初始化）
├── .specs/                     # Spec Coding 规格驱动开发（CONSTITUTION / 工作流 / features）
├── docs/                       # 项目文档（01 架构总览 / 02 后端 / 03 前端 / 04 部署运维 / 05 本地调试 / 06 项目结构）
├── build-exe.ps1               # Windows 桌面端打包（内嵌 Python 运行时 + PyInstaller sidecar + NSIS）
├── build-linux.sh              # Linux 桌面端打包（AppImage / 可选 deb）
├── deploy.ps1                  # Windows 一键部署脚本（-Environment development|production，-Swarm 多宿主引导）
├── deploy.sh                   # Linux 一键部署脚本（服务器生产部署，只校验不覆盖 .env）
├── .env.production.example     # 生产环境变量模板
├── .env                        # 运行配置（gitignored，从模板复制）
├── AGENTS.md                   # AI 助手协作约束（Spec Coding 入口，改动前必读）
├── 部署配置指南.md              # 工业级部署与配置详细指南（本仓库部署配置的单一事实源文档）
└── README.md
```

***

## 一、项目完整配置清单

项目配置分三层：**环境变量（.env）**、**应用配置（api/config.yaml）**、**代码内置默认值（app/core/config.py）**。优先级：环境变量 > .env 文件 > 代码默认值。

> **环境区分原则**：开发环境使用 `api/.env.dev.example` 模板，生产环境使用 `.env.production.example` 模板。两者关键差异见 [四、SSO 单点登录配置详解](#四sso-单点登录配置详解) 与 [开发 vs 生产 配置对照表](#41-开发-vs-生产-配置对照表)。
>
> 一键脚本（`deploy.sh` / `deploy.ps1`）默认从 `api/.env.example` 复制模板；仓库当前只提供 `api/.env.dev.example`，首次部署前先执行 `cp api/.env.dev.example api/.env.example`。

### 1.1 环境变量（根目录 .env 文件）

> Docker Compose 启动时通过 `env_file: .env` 注入到 `api` 容器；`postgres` / `pgbouncer` 容器通过 `${VAR}` 插值读取。

| 变量名                                                                                                                                                              | 开发默认                                                               | 生产必改                                                            | 说明                                                                                                                                         |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| **项目基础**                                                                                                                                                         |                                                                    |                                                                 |                                                                                                                                            |
| `ENV`                                                                                                                                                            | `development`                                                      | `production`                                                    | 运行环境（决定日志、https 校验等默认行为）                                                                                                                   |
| `LOG_LEVEL`                                                                                                                                                      | `DEBUG`                                                            | `INFO`                                                          | 日志级别：`DEBUG` / `INFO` / `WARNING` / `ERROR`                                                                                                |
| `APP_CONFIG_FILEPATH`                                                                                                                                            | `config.yaml`                                                      | `config.yaml`                                                   | 应用配置文件路径（api 容器内）                                                                                                                          |
| `APP_NAME` / `APP_NICKNAME` / `APP_CREATOR`                                                                                                                      | `ThxBro` / `ThxBro` / `ICtrlCV`                                    | 按品牌修改                                                           | 应用名 / 智能体昵称 / 创建方（API 文档标题、系统提示词、前端与桌面端）                                                                                                   |
| `RUN_DB_MIGRATION_ON_STARTUP`                                                                                                                                    | `false`                                                            | `false`                                                         | 仅本地直接运行 API 时开启启动迁移；Compose 由 `api-migrate` 统一执行                                                                                           |
| `COMPOSE_PROJECT_NAME`                                                                                                                                           | `web-app`                                                          | 生产模板为 `thxbro`                                                  | Docker Compose 项目名，决定容器名与数据卷前缀；**改名会使用新的空数据卷**，同时需同步 `SANDBOX_NETWORK=<项目名>-network`                                                       |
| `LLM_API_KEY`                                                                                                                                                    | (空)                                                                | **LLM 密钥**                                                      | LLM 密钥外置注入项：非空时优先于 `config.yaml` 的 `llm_config.api_key`，且保存配置时不落盘（密钥不入 git 跟踪文件）；留空则回落 config.yaml 内置 key                                  |
| `PLANNER_LLM_API_KEY` / `MULTIMODAL_LLM_API_KEY` / `FAST_LLM_API_KEY`                                                                                            | (空)                                                                | (按需)                                                            | 规划模型 / 多模态模型 / 快档模型专用密钥注入项（共用主 LLM key 时留空）                                                                                                |
| `AMAP_MCP_KEY`                                                                                                                                                   | (空)                                                                | (按需)                                                            | 高德地图 MCP 服务 Key；全新部署首次启动时用于种子化 amap MCP 服务                                                                                                 |
| **数据库（PostgreSQL 15）**                                                                                                                                           |                                                                    |                                                                 |                                                                                                                                            |
| `POSTGRES_USER`                                                                                                                                                  | `postgres`                                                         | `postgres`                                                      | 数据库用户名（postgres 容器与 API 共用）                                                                                                                |
| `POSTGRES_PASSWORD`                                                                                                                                              | `postgres`                                                         | **强密码**                                                         | 数据库密码（postgres 容器与 API 共用，生产必须修改）                                                                                                          |
| `POSTGRES_DB`                                                                                                                                                    | `tbdatabase`                                                       | `tbdatabase`                                                    | 数据库名称（postgres 容器与 API 共用）                                                                                                                 |
| `POSTGRES_PORT`                                                                                                                                                  | `5432`                                                             | `5432`（仅绑定 `127.0.0.1`）                                         | 宿主机调试端口（不对外网暴露）                                                                                                                            |
| `SQLALCHEMY_DATABASE_URI`                                                                                                                                        | `postgresql+asyncpg://postgres:postgres@pgbouncer:5432/tbdatabase` | `postgresql+asyncpg://postgres:<强密码>@pgbouncer:5432/tbdatabase` | 数据库连接串，**必须经 PgBouncer**（勿直连 `postgres`，会绕过池化打爆 max\_connections）；`api/.env.dev.example` 模板为 `localhost`（仅本地非 Docker 场景）                   |
| **缓存（Redis 7.2.4）**                                                                                                                                              |                                                                    |                                                                 |                                                                                                                                            |
| `REDIS_HOST`                                                                                                                                                     | `localhost`                                                        | `redis`                                                         | Redis 服务地址（容器内用服务名 `redis`）                                                                                                                |
| `REDIS_PORT`                                                                                                                                                     | `6379`                                                             | `6379`                                                          | Redis 端口                                                                                                                                   |
| `REDIS_DB`                                                                                                                                                       | `0`                                                                | `0`                                                             | Redis 数据库编号                                                                                                                                |
| `REDIS_PASSWORD`                                                                                                                                                 | (空)                                                                | (按需)                                                            | Redis 密码（生产建议设置）                                                                                                                           |
| **JWT 认证**                                                                                                                                                       |                                                                    |                                                                 |                                                                                                                                            |
| `SECRET_KEY`                                                                                                                                                     | `web-app-secret-key-change-in-production`                          | **`openssl rand -hex 32`**                                      | JWT 签名密钥（生产必须修改）                                                                                                                           |
| `CORS_ALLOWED_ORIGINS`                                                                                                                                           | `*`                                                                | **全部正式前端域名**（双域名：`http://xx.a.com,https://xx.b.com`）            | 允许跨域的前端域名（逗号分隔，生产必须显式指定，留 `*` 会启动校验失败）                                                                                                     |
| `ALGORITHM`                                                                                                                                                      | `HS256`                                                            | `HS256`                                                         | JWT 签名算法                                                                                                                                   |
| `ACCESS_TOKEN_EXPIRE_MINUTES`                                                                                                                                    | `10080`（7 天）                                                       | `10080`                                                         | Access Token 有效期（分钟）                                                                                                                       |
| `REFRESH_TOKEN_EXPIRE_HOURS`                                                                                                                                     | `168`（7 天）                                                         | `168`                                                           | Refresh Token 有效期（小时）                                                                                                                      |
| **SSO 单点登录（OIDC）**                                                                                                                                               |                                                                    |                                                                 |                                                                                                                                            |
| `OIDC_ISSUER`                                                                                                                                                    | (空，禁用 OIDC)                                                        | **IdP issuer**（如 `https://idp.example.com/realms/main`）         | OIDC issuer，用于发现文档与 token 校验                                                                                                               |
| `OIDC_CLIENT_ID`                                                                                                                                                 | (空)                                                                | **IdP 应用 Client ID**                                            | OIDC 应用客户端 ID                                                                                                                              |
| `OIDC_CLIENT_SECRET`                                                                                                                                             | (空)                                                                | **IdP 应用 Client Secret**                                        | OIDC 应用客户端密钥                                                                                                                               |
| `OIDC_SCOPES`                                                                                                                                                    | `openid profile email phone`                                       | 同左                                                              | 请求的 scope（空格分隔）                                                                                                                            |
| `OIDC_REDIRECT_URI`                                                                                                                                              | (空)                                                                | `http://xx.a.com/callback`                                      | 默认回调地址（白名单首项/兜底），必须与 IdP 注册一致                                                                                                              |
| `OIDC_REDIRECT_URIS`                                                                                                                                             | (空)                                                                | `http://xx.a.com/callback,https://xx.b.com/callback`            | 双域名回调白名单（逗号分隔），按请求来源自动匹配                                                                                                                   |
| `OIDC_PUBLIC_ORIGINS`                                                                                                                                            | (空)                                                                | `https://xx.b.com`                                              | 公网前端 Origin，命中时授权/登出使用公网 issuer                                                                                                            |
| `OIDC_PUBLIC_ISSUER`                                                                                                                                             | (空)                                                                | (按需)                                                            | 公网浏览器可访问的 issuer，与内网 issuer 同源时留空                                                                                                          |
| `ALLOW_INSECURE_SSO`                                                                                                                                             | `false`                                                            | `true`（放行内网 http 回调）                                            | 豁免 OIDC 回调 https 启动校验（双域名部署需开启）                                                                                                            |
| `SUPER_ADMIN_PHONE`                                                                                                                                              | `18765895089`                                                      | `18765895089`                                                   | 超级管理员手机号（SSO 登录匹配此号码自动赋 SUPER\_ADMIN 角色）                                                                                                   |
| `MCP_SERVICE_TOKEN_REFRESH_MARGIN_SECONDS` / `MCP_SERVICE_TOKEN_CACHE_MAX_TTL`                                                                                   | `600` / `7200`                                                     | 同左                                                              | MCP service\_account 令牌临期刷新阈值与缓存上限                                                                                                         |
| **第三方账号登录（微信 / GitHub）**                                                                                                                                      |                                                                    |                                                                 |                                                                                                                                            |
| `THIRD_PARTY_LOGIN_ENABLED`                                                                                                                                      | `false`                                                            | 按需                                                              | 部署级最终开关：关闭时登录页无第三方入口，用户侧 authorize/callback/bindings 一律 404；平台凭据由超管在后台「第三方登录」录入，不写入 `.env`                                |
| **用户凭证加密**                                                                                                                                                       |                                                                    |                                                                 |                                                                                                                                            |
| `CREDENTIAL_ENCRYPTION_PROVIDER` / `CREDENTIAL_ENCRYPTION_KEY`                                                                                                   | `local` / (空)                                                      | 按需                                                              | 用户自建凭证（MCP headers / A2A auth\_config / 平台 MCP 个人 Key）加密：`local`=本地 Fernet，`kms`=外部 KMS；密钥留空时从 `SECRET_KEY` 派生（更换 `SECRET_KEY` 会导致旧密文不可解密） |
| **对象存储（MinIO / 腾讯COS / 阿里OSS）**                                                                                                                                  |                                                                    |                                                                 |                                                                                                                                            |
| `OSS_PROVIDER`                                                                                                                                                   | `minio`                                                            | `minio`                                                         | 后端类型：`minio` / `tencent_cos` / `aliyun_oss`                                                                                                |
| `OSS_BUCKET`                                                                                                                                                     | `thxbro`                                                           | `thxbro`                                                        | 存储桶名称（腾讯 COS 需带 appid）                                                                                                                     |
| `OSS_KEY_PREFIX`                                                                                                                                                 | `files`                                                            | `files`                                                         | 对象键前缀                                                                                                                                      |
| `OSS_PRESIGN_EXPIRES_SECONDS`                                                                                                                                    | `3600`                                                             | `3600`                                                          | 预签名下载 URL 有效期（秒）                                                                                                                           |
| `OSS_UPLOAD_TIMEOUT_SECONDS`                                                                                                                                     | `120`                                                              | `120`                                                           | 单次上传/下载超时（秒）                                                                                                                               |
| `OSS_REGION` / `OSS_ADDRESSING_STYLE` / `OSS_AUTO_CREATE_BUCKET`                                                                                                 | `us-east-1` / `path` / `true`                                      | 按 provider                                                      | 地域、寻址风格（MinIO 用 `path`）与桶自动创建                                                                                                              |
| `OSS_ENDPOINT`                                                                                                                                                   | `http://minio:9000`                                                | `http://minio:9000`                                             | MinIO 服务端端点                                                                                                                                |
| `OSS_PUBLIC_ENDPOINT`                                                                                                                                            | `http://localhost:9000`                                            | **浏览器可达地址**                                                     | 预签名 URL 使用的 MinIO 公开端点                                                                                                                     |
| `OSS_ACCESS_KEY` / `OSS_SECRET_KEY`                                                                                                                              | `minioadmin` 示例                                                    | **强凭据**                                                         | MinIO 凭据，生产禁止默认值                                                                                                                           |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`                                                                                                                        | `minioadmin`                                                       | **强凭据**                                                         | MinIO 容器管理员凭据                                                                                                                              |
| `MINIO_API_PORT` / `MINIO_CONSOLE_PORT`                                                                                                                          | `9000` / `9001`                                                    | 同左                                                              | MinIO API / 控制台端口                                                                                                                          |
| `MINIO_BIND_IP` / `MINIO_IMAGE`                                                                                                                                  | `127.0.0.1` / (内置镜像)                                               | 跨主机时改 `0.0.0.0`                                                 | MinIO 端口绑定地址与镜像地址（跨主机预签名访问需改为 `0.0.0.0`）                                                                                                   |
| `TENCENT_COS_SECRET_ID` / `TENCENT_COS_SECRET_KEY` / `TENCENT_COS_REGION`                                                                                        | (空)                                                                | 按需                                                              | 腾讯 COS 凭据与地域                                                                                                                               |
| `ALIYUN_OSS_ACCESS_KEY_ID` / `ALIYUN_OSS_ACCESS_KEY_SECRET` / `ALIYUN_OSS_ENDPOINT`                                                                              | (空)                                                                | 按需                                                              | 阿里云 OSS 凭据与端点                                                                                                                              |
| **沙箱（Sandbox）**                                                                                                                                                  |                                                                    |                                                                 |                                                                                                                                            |
| `SANDBOX_ADDRESS`                                                                                                                                                | (空)                                                                | (空)                                                             | 固定沙箱地址，留空则由 API 通过 Docker SDK 动态创建                                                                                                         |
| `SANDBOX_IMAGE`                                                                                                                                                  | `sandbox:latest`                                                   | `sandbox:latest`                                                | 沙箱 Docker 镜像名                                                                                                                              |
| `SANDBOX_NAME_PREFIX`                                                                                                                                            | `sandbox`                                                          | `sandbox`                                                       | 沙箱容器名前缀（实际名：`sandbox-<8位UUID>`）                                                                                                            |
| `SANDBOX_LABEL_PREFIX`                                                                                                                                           | `app`                                                              | `app`                                                           | 沙箱容器/服务标签前缀；沿用旧沙箱资源时设为旧前缀，否则旧资源无法被识别清理                                                                                                     |
| `SANDBOX_TTL_MINUTES`                                                                                                                                            | `60`                                                               | `60`                                                            | 容器内 supervisord 服务超时（分钟）                                                                                                                   |
| `SANDBOX_IDLE_TTL_SECONDS`                                                                                                                                       | `7200`                                                             | `7200`                                                          | 沙箱空闲销毁 TTL（秒），会话结束后保留时长                                                                                                                    |
| `SANDBOX_NETWORK`                                                                                                                                                | `web-app-network`                                                  | `web-app-network`                                               | 沙箱所在 Docker 网络（须与 API 同网络）                                                                                                                 |
| `SANDBOX_POOL_ENABLED`                                                                                                                                           | `false`                                                            | `true`                                                          | 沙箱预热池开关（生产开启降低冷启动延迟）                                                                                                                       |
| `SANDBOX_POOL_MIN_SIZE`                                                                                                                                          | `5`                                                                | `1`                                                             | 预热池**每 worker** 最小数量（常驻总量 = `副本数 × workers(2) × MIN_SIZE`，见下方提示）                                                                           |
| `SANDBOX_POOL_MAX_SIZE`                                                                                                                                          | `20`                                                               | `20`                                                            | 预热池最大数量                                                                                                                                    |
| `SANDBOX_CREATE_MAX_CONCURRENCY`                                                                                                                                 | `3`                                                                | `3`                                                             | 沙箱创建并发上限（防惊群效应）                                                                                                                            |
| `SANDBOX_POOL_MAX_IDLE_SECONDS` / `SANDBOX_POOL_ORPHAN_MIN_AGE_SECONDS`                                                                                          | (内置)                                                               | 同左                                                              | 预热池最大空闲时长与孤儿容器最小存活时长（清理保护）                                                                                                                 |
| `SANDBOX_STATUS_MAX_RETRIES` / `SANDBOX_STATUS_BASE_INTERVAL` / `SANDBOX_STATUS_MAX_INTERVAL` / `SANDBOX_STATUS_READ_TIMEOUT` / `SANDBOX_STATUS_CONNECT_TIMEOUT` | (内置)                                                               | 同左                                                              | 沙箱状态探测的重试次数、退避区间与读写/连接超时                                                                                                                   |
| `SANDBOX_HIBERNATE_ENABLED`                                                                                                                                      | `false`                                                            | `true`                                                          | 空闲沙箱休眠（冻结释放 CPU，超时再销毁释放内存）                                                                                                                 |
| `SANDBOX_CHROME_ARGS` / `SANDBOX_HTTPS_PROXY` / `SANDBOX_HTTP_PROXY` / `SANDBOX_NO_PROXY`                                                                        | (空)                                                                | (按需)                                                            | Chrome 启动参数与代理配置                                                                                                                           |
| **向量检索（Embedding）**                                                                                                                                              |                                                                    |                                                                 |                                                                                                                                            |
| `EMBEDDING_PROVIDER`                                                                                                                                             | (空，禁用)                                                             | `ollama`（可选）                                                    | 向量检索后端；留空则知识库仅使用 FTS 关键词模式                                                                                                                 |
| `EMBEDDING_OLLAMA_BASE_URL` / `EMBEDDING_OLLAMA_MODEL` / `EMBEDDING_DIM`                                                                                         | - / - / `768`                                                      | 按部署                                                             | Ollama 服务地址、模型（默认 `bge-m3`）与向量维度                                                                                                           |
| **功能开关与实验项（代码默认关闭，按需开启）**                                                                                                                                        |                                                                    |                                                                 |                                                                                                                                            |
| `MCP_POOL_ENABLED`                                                                                                                                               | `false`                                                            | `true`                                                          | MCP streamable\_http 连接池复用；开启后管理端健康检查才有真实调用/延迟/工具数                                                                                         |
| `BOT_REGISTRY_MODE` / `BOT_RUNTIME_MODE`                                                                                                                         | `off`                                                              | `on`                                                            | Bot 注册表 / 运行时开关（`off` 时相关接口 404，行为与未接入一致）                                                                                                  |
| `A2A_INBOUND_MODE`                                                                                                                                               | `off`                                                              | `on`                                                            | A2A 入站协议开关（Agent Card、消息接收、任务收口）                                                                                                           |
| `BOT_BUDGET_ENABLED` / `BOT_BUDGET_MODE` / `BOT_BUDGET_ENFORCE_RATIO` / `BOT_BUDGET_SOFT_RATIO` / `BOT_BUDGET_TURN_TOKENS` / `BOT_BUDGET_SESSION_TOKENS`         | `false` / `observe`                                                | 按需                                                              | Bot 单轮/会话 Token 预算：观察或强制模式、阈值与软提醒比例                                                                                                        |
| `A2A_INBOUND_REDIS_BUDGET_SECONDS`                                                                                                                               | `0.8`                                                              | 同左                                                              | A2A 入站 Redis 端到端总预算，超预算降级进程内令牌桶                                                                                                            |
| `FAILURE_CARD_ENABLED` / `WAIT_REASON_ENABLED` / `COMPLETION_GATE_MODE`                                                                                          | `off` / `off` / `off`                                              | `on` / `on` / `warn`                                            | 统一失败卡片、等待原因、完成门禁                                                                                                                           |
| `CONTEXT_STATE_BLOCK_ENABLED` / `CONTEXT_STATE_BLOCK_MAX_CHARS`                                                                                                  | `false` / `8000`                                                   | 按需                                                              | 阶段切换上下文状态块与压缩（硬上限 8000 字符）                                                                                                                 |
| `TASK_NOTES_ENABLED` / `DISCOVERY_GUIDE_ENABLED` / `GROUP_COLLAB_VISIBILITY_ENABLED`                                                                             | `off`                                                              | `on`                                                            | 任务笔记、探索指南、群协作可见性                                                                                                                           |
| `TOOL_LOADING_MODE` / `TOOL_LOADING_GROUPS`                                                                                                                      | `full` / (空)                                                       | `full` 或 `group`                                                | 工具加载模式；`group` 时按 `TOOL_LOADING_GROUPS` 装载，过滤为空自动回退 `full`                                                                                 |
| **Docker Compose 编排**                                                                                                                                            |                                                                    |                                                                 |                                                                                                                                            |
| `API_PORT`                                                                                                                                                       | `8000`                                                             | `80`                                                            | Nginx HTTP 端口映射（生产另加 443）                                                                                                                  |
| `API_REPLICAS`                                                                                                                                                   | `3`                                                                | `3`                                                             | API 副本数量（`deploy.sh` / `deploy.ps1` 读取，生产建议 ≥3）                                                                                            |
| `COMPOSE_PROFILES`                                                                                                                                               | (空)                                                                | `searxng`                                                       | 可选服务 profile：启用 SearXNG 容器（dev 默认不启动）                                                                                                      |
| `SEARXNG_SECRET`                                                                                                                                                 | (随机生成)                                                             | **`openssl rand -hex 32`**                                      | SearXNG 实例密钥                                                                                                                               |

> ⚠️ **沙箱预热池常驻量核算**：`SANDBOX_POOL_MIN_SIZE` 为**每 worker** 语义，常驻沙箱数 = `API副本数 × workers × MIN_SIZE`（容器 `run.sh` 固定 `workers=2`）。2026-10-15 事故：3 副本 × 4 workers × `MIN_SIZE=5` 的理论 60 个常驻 Chromium 压垮 16G 虚拟机导致会话无响应；当前生产按 `3×2×1=6` 为安全水位，上调须按上式核算总量。

### 1.2 应用配置（api/config.yaml）

> 此文件已 bind mount 进所有 API 副本（单一事实源）：管理界面保存或直接编辑宿主文件后，全部副本经配置签名热重建在下一次请求生效，**无需重建镜像/重启**。
>
> **API Key 优先用 `.env` 的 `LLM_API_KEY` 注入**（非空时覆盖本文件 `api_key`，且保存配置时不落盘），避免真实密钥进入 git 跟踪文件。

| 配置项                                                               | 默认值              | 说明                                                                                             |
| ----------------------------------------------------------------- | ---------------- | ---------------------------------------------------------------------------------------------- |
| **llm\_config**                                                   |                  | LLM 大模型配置                                                                                      |
| `provider`                                                        | `openai`         | LLM 提供商（仅 `openai`，兼容 DeepSeek/GLM/Qwen/Kimi 等 OpenAI 兼容协议）                                    |
| `base_url`                                                        | -                | LLM API 地址（如 `https://api.deepseek.com/`）                                                      |
| `api_key`                                                         | -                | LLM API Key（建议改用 `.env` 的 `LLM_API_KEY`）                                                       |
| `model_name`                                                      | `deepseek-flash` | 模型名称                                                                                           |
| `temperature`                                                     | `0.7`            | 生成温度（0-1）                                                                                      |
| `max_tokens`                                                      | `16384`          | 单次最大生成 Token 数                                                                                 |
| `thinking_mode`                                                   | `enabled`        | 思考模式：`enabled`（深度推理）/ `disabled`（快速响应）                                                         |
| `reasoning_effort`                                                | `medium`         | 思考强度：`low` / `medium` / `high` / `max` / `xhigh`                                               |
| `context_window`                                                  | `128000`         | 上下文窗口大小（Token），超过后自动截断历史                                                                       |
| `max_retries`                                                     | `5`              | LLM 调用最大重试次数（批次 50，503 容错增强）                                                                   |
| `timeout_seconds`                                                 | `300`            | 单次请求超时（秒）                                                                                      |
| `max_concurrency`                                                 | `100`            | **全局并发预算**（T5.1 跨 worker 共享，Redis ZSet 分布式信号量；0=不限）                                            |
| `supports_image_input`                                            | `true`           | 多模态输入开关（工具结果截图以 image\_url 发送）                                                                 |
| **planner\_llm\_config**                                          | `null`           | 规划 Agent 轻量化配置（`null` 时复用 llm\_config）；PlannerAgent 专用                                         |
| **multimodal\_llm\_config**                                       | `null`           | 多模态模型独立配置（`null` 时复用 llm\_config）                                                              |
| **fast\_llm\_config**                                             | （已配置）            | 快档 LLM：意图分类/任务分类/检索重排等轻量任务，关闭思考、低推理强度与输出上限；`null` 时回退 planner/主 LLM，密钥可用 `FAST_LLM_API_KEY` 注入 |
| **agent\_config**                                                 |                  | Agent 行为配置                                                                                     |
| `max_iterations`                                                  | `300`            | Agent 最大迭代次数（防止无限循环，与 4 小时超时联动）                                                                |
| `max_retries`                                                     | `3`              | 工具调用最大重试次数                                                                                     |
| `max_search_results`                                              | `10`             | 单次搜索最大结果数                                                                                      |
| `session_timeout_seconds`                                         | `14400`          | 会话级硬超时（秒），4 小时，超时强制注入总结指令                                                                      |
| `session_warning_seconds`                                         | `12000`          | 软警告（秒），200 分钟（83%），注入收敛提示                                                                      |
| `stream_final_answer` / `stream_thinking` / `stream_shell_output` | `true`           | 最终答案 / 思考过程 / Shell 输出的流式开关                                                                    |
| `tool_filter_enabled`                                             | `false`          | 工具按需装配，基于步骤描述关键词过滤工具                                                                           |
| `special_capability_keywords`                                     | （关键词列表）          | 特殊能力关键词（图片/OCR/语音/天气/地图/翻译 等）                                                                  |
| **tool\_cache\_config**                                           |                  | 工具结果缓存（幂等工具结果缓存，白名单机制）                                                                         |
| **tool\_execution\_config**                                       |                  | 工具并行执行（ReActAgent 多工具并行化，黑名单机制）                                                                |
| **idempotent\_tool\_dedup\_config**                               |                  | 幂等工具调用去重（防止长会话中重复发起相同参数的幂等写操作）                                                                 |
| **session\_prompt\_cache\_config**                                |                  | 会话级提示词缓存                                                                                       |
| **file\_presentation\_config**                                    |                  | 文件交付优先级、中间产物/脚本识别规则、单次最大交付文件数                                                                  |
| **automation\_config**                                            |                  | 定时任务：`timezone: Asia/Shanghai`、执行超时 7200s、Webhook 每分钟限流、可选 fast 档语义过滤                          |
| **auth\_config**                                                  |                  | 登录方式开关：`sso_enabled` / `phone_login_enabled` / `email_login_enabled`（不可同时关闭）                                            |
| **memory\_config**                                                |                  | 记忆压缩策略（`profile: balanced`，`compression_strategy: auto`）、溢出滞回参数与 `context_state_block`         |
| **tool\_loading**                                                 |                  | 工具加载：`mode: full` / `group`，`groups` 指定工具包（过滤为空自动回退 full）                                      |
| **MCP/A2A**                                                       |                  | `mcp_config` / `a2a_config` 为占位；真实数据在 `mcp_servers`/`a2a_servers` 表，经管理界面在线维护                  |
| **search\_config**                                                |                  | 搜索配置                                                                                           |
| `cache_enabled`                                                   | `true`           | 是否启用搜索结果缓存（Redis）                                                                              |
| `cache_ttl_seconds`                                               | `3600`           | 缓存过期时间（秒）                                                                                      |
| `cache_key_prefix`                                                | `search`         | 缓存键前缀                                                                                          |
| `fetch_timeout`                                                   | `15`             | 网页抓取超时（秒）                                                                                      |
| `fetch_max_retries`                                               | `2`              | 网页抓取最大重试次数                                                                                     |
| `fetch_max_chars`                                                 | `10000`          | 单页抓取最大字符数                                                                                      |
| `fetch_max_concurrency`                                           | `5`              | 网页抓取最大并发数                                                                                      |
| **deep\_research\_config**                                        |                  | 深度研究配置（可选；`config.yaml` 未显式配置时使用内置默认）                                                          |
| `max_depth`                                                       | `2`              | 研究最大深度（迭代搜索层数）                                                                                 |
| `results_per_search`                                              | `5`              | 每次搜索结果数                                                                                        |
| `max_insights`                                                    | `20`             | 最大洞察数量                                                                                         |
| `time_limit_seconds`                                              | `120`            | 研究时间上限（秒）                                                                                      |

### 1.3 认证体系（SSO 单点登录 + JWT）

> **认证方式**：本项目以 **OIDC 单点登录（标准 OpenID Connect 授权码 + PKCE）** 为主要认证方式，登录后由后端签发 JWT（access + refresh）令牌。认证实现位于 [api/app/core/security.py](api/app/core/security.py) 与 [api/app/infrastructure/external/sso/](api/app/infrastructure/external/sso/)。

#### JWT 配置（代码内置，app/core/config.py）

| 配置项               | 环境变量名                         | 默认值                                       | 说明                                   |
| ----------------- | ----------------------------- | ----------------------------------------- | ------------------------------------ |
| JWT 签名密钥          | `SECRET_KEY`                  | `web-app-secret-key-change-in-production` | **生产环境务必修改**（`openssl rand -hex 32`） |
| JWT 签名算法          | `ALGORITHM`                   | `HS256`                                   | 对称加密算法                               |
| Access Token 有效期  | `ACCESS_TOKEN_EXPIRE_MINUTES` | `10080`（7 天）                               | 访问令牌过期时间（分钟）                         |
| Refresh Token 有效期 | `REFRESH_TOKEN_EXPIRE_HOURS`  | `168`（7 天）                                 | 刷新令牌过期时间（小时）                         |

#### 认证流程（OIDC 授权码 + PKCE）

```
┌──────────┐     1.访问应用           ┌──────────┐
│          │ ──────────────────────→ │  前端 UI  │
│          │ ←────────────────────── │          │
│          │  2.重定向到 IdP 授权页    └────┬─────┘
│          │                              │ 3. GET /auth/sso/config
│          │                              │    获取授权页 URL(state+PKCE)
│          │                              ▼
│          │                         ┌──────────┐
│          │  4.重定向到 IdP           │  后端 API │
│   OIDC   │ ──────────────────────→ │          │
│   IdP    │ ←────────────────────── │          │
│          │  5.用户登录(IdP 账号)     └──────────┘
│          │  6.重定向回 /callback?code=授权码&state=状态
│          │ ──────────────────────→ ┌──────────┐
│          │                         │  前端 UI  │
│          │                         │ /callback │
│          │                         └─────┬────┘
│          │                               │ 7. POST /auth/sso/callback {code,state}
│          │                               ▼
│          │  8.用 code+verifier 换令牌  ┌──────────┐
│          │ ←──────────────────────     │  后端 API │
│          │  9.返回 access/id_token     │          │
│          │ ──────────────────────→     │ 10.JWKS 验签│
│          │  11.可选 userinfo           │  取用户信息 │
│          │ ←──────────────────────     └─────┬────┘
│          │                         12.创建/更新本地用户 + 生成 JWT
└──────────┘                               │   返回 JWT 给前端
                                           ▼
                                      前端存储 JWT
```

#### SSO 相关 API 端点

| 端点                       | 方法   | 说明                                                       |
| ------------------------ | ---- | -------------------------------------------------------- |
| `/api/auth/sso/config`   | GET  | 获取 OIDC 授权页 URL（含 state/nonce/PKCE）+ 回调地址 + 登出 URL       |
| `/api/auth/sso/callback` | POST | 用授权码与 state 换取 JWT 令牌（请求体：`{code: "...", state: "..."}`） |
| `/api/auth/me`           | GET  | 获取当前登录用户信息（需 Bearer token）                               |
| `/api/auth/refresh`      | POST | 刷新访问令牌（请求体：`{refresh_token: "..."}`）                     |
| `/api/auth/logout`       | POST | 登出（token 加入 Redis 黑名单）                                   |

#### 登出流程（应用侧 + IdP 侧尽力清理）

1. **应用侧**：调用 `POST /api/auth/logout`，将 access\_token 与 refresh\_token 加入 Redis 黑名单
2. **IdP 侧**：前端获取 `logout_url`（OIDC `end_session_endpoint`），通过隐藏 iframe 尽力清除 IdP 会话；端点缺失时跳过
3. **登出标记**：前端设置 `sessionStorage.just_logged_out = true`，防止 IdP SSO 会话未清除时"登出即自动登录"

> **首次登录**：系统无内置默认账号，用户通过 OIDC 登录后由后端自动创建本地用户记录。匹配 `SUPER_ADMIN_PHONE` 的用户自动赋予 SUPER\_ADMIN 角色；其余新用户默认禁用，需管理员启用。

#### 对象存储（MinIO / 腾讯 COS / 阿里云 OSS）

- 统一适配层位于 [api/app/infrastructure/external/file\_storage/](api/app/infrastructure/external/file_storage/)，由 `OSS_PROVIDER` 选择后端。
- 默认 `minio`：docker-compose 内置 MinIO（`minio_data` 卷），桶私有；`files.key` 保存对象键，下载 URL 在读取时按需生成预签名地址（有效期 `OSS_PRESIGN_EXPIRES_SECONDS`）。
- 浏览器必须能访问 `OSS_PUBLIC_ENDPOINT`：本机开发用 `http://localhost:9000`；跨主机部署需把 `MINIO_BIND_IP` 改为 `0.0.0.0` 或通过反代暴露，并填写实际地址。
- 切换云厂商：把 `OSS_PROVIDER` 改为 `tencent_cos` / `aliyun_oss`，配置对应凭据与 `OSS_BUCKET` 即可，无需改代码。
- 部署冒烟：`deploy.sh` 会在 api 容器内上传探针对象并生成预签名地址。

### 1.4 Nginx 配置

**主配置（docker/nginx/nginx.conf）**：

| 配置项                            | 值                                                                         | 说明                                                 |
| ------------------------------ | ------------------------------------------------------------------------- | -------------------------------------------------- |
| `worker_processes`             | `auto`                                                                    | 自动匹配 CPU 核数                                        |
| `worker_connections`           | `4096`                                                                    | 单 worker 最大连接数（T0.1 提升，支撑 1000 并发 SSE）             |
| `keepalive_timeout`            | `65`                                                                      | Keep-Alive 超时（秒）                                   |
| `client_max_body_size`         | `500m`                                                                    | 全局上传大小限制                                           |
| `gzip`                         | `on`                                                                      | 压缩启用（comp\_level 6）                                |
| `server_tokens`                | `off`                                                                     | 隐藏 Nginx 版本号（安全加固）                                 |
| `limit_req_zone` (api\_limit)  | `20r/s`                                                                   | API 接口限流（每 IP 每秒 20 请求；站点内 `burst` 开发 40 / 生产 20）  |
| `limit_req_zone` (auth\_limit) | `2r/s`                                                                    | 认证接口限流（防 SSO 回调与登录爆破；`burst` 开发 5 / 生产 10）         |
| `limit_req_status`             | `429`                                                                     | 超限返回 429（而非默认 503，避免被误判为服务故障）                      |
| `set_real_ip_from`             | `xx.xx.xx.xx`（+ 废弃的 `.60`）                                                | 从 `X-Forwarded-For` 还原真实客户端 IP，根治限流共享桶与哈希粘性退化      |
| 安全响应头                          | `Content-Security-Policy: frame-ancestors *` / `X-Content-Type-Options` 等 | 允许任意站点 iframe 嵌套（平台集成）/ MIME 嗅探 / XSS / Referer 泄漏 |
| WebSocket map                  | `$http_upgrade → $connection_upgrade`                                     | WebSocket 协议升级映射                                   |

**开发环境站点配置（docker/nginx/conf.d/default.conf）**：

| 配置项                         | 说明                                                                                                       |
| --------------------------- | -------------------------------------------------------------------------------------------------------- |
| `upstream api_backend`      | 后端服务地址 `api:8000`，keepalive 32，token+IP 复合一致性哈希（token 分布均匀+匿名兜底+实例增减最小迁移）                                |
| `location /api/`            | API 反代 + 限流，`proxy_buffering off`（SSE 实时推送），`proxy_read_timeout 86400s`（长连接），`client_max_body_size 500m` |
| `location ~ ^/api/auth/...` | 认证接口单独限流（`auth_limit`），`access_log off`（避免 token 参数被记录）                                                  |
| `location /`                | 前端反代（懒解析 `ui:3000`，dev 无 ui 服务时返回 502 不影响 API），支持 Next.js HMR WebSocket                                  |

**生产环境站点配置（当前使用 `docker/nginx/conf.d/prod-http.conf`，内网 HTTP 直服）**：

| 配置项                                                      | 说明                                                                             |
| -------------------------------------------------------- | ------------------------------------------------------------------------------ |
| HTTP `:80` server                                        | 直接反代 ui(3000) 与 api(8000)，不做跳转（公网 TLS 由边缘 Nginx 终止，见上文生产架构）                    |
| `location /api/`                                         | API 反代 + 限流（`api_limit` burst 20），SSE/WebSocket 支持，`client_max_body_size 500m` |
| `location ~ ^/api/auth/(sso/callback\|refresh\|logout)$` | 认证接口单独限流（`auth_limit` burst 10），`access_log off`                               |
| `location = /api/metrics`                                | Prometheus 指标端点，仅内网网段可访问（allow/deny ACL）                                       |
| `location /`                                             | 前端 UI 反代（`ui:3000`），WebSocket 升级支持                                             |

**生产环境站点配置（可选 `docker/nginx/conf.d/prod-ssl.conf`，项目 Nginx 直接终止 HTTPS）**：

| 配置项                                       | 说明                                                       |
| ----------------------------------------- | -------------------------------------------------------- |
| HTTP `:80` server                         | `return 301 https://$host$request_uri` 强制跳转 HTTPS        |
| HTTPS `:443` server                       | SSL 终止，启用 HTTP/2                                         |
| `ssl_certificate` / `ssl_certificate_key` | 证书路径 `/etc/nginx/ssl/fullchain.pem` 与 `privkey.pem`      |
| `ssl_protocols`                           | `TLSv1.2 TLSv1.3`                                        |
| `ssl_ciphers`                             | `HIGH:!aNULL:!MD5`，`ssl_prefer_server_ciphers on`        |
| `ssl_session_cache`                       | `shared:SSL:10m`，`ssl_session_timeout 10m`（会话复用降低握手开销）   |
| `location /api/`                          | API 反代 + 限流，SSE/WebSocket 支持，`client_max_body_size 500m` |
| `location ~ ^/api/auth/...`               | 认证接口单独限流，`access_log off`（避免 token 参数被记录）                |
| `location /`                              | 前端 UI 反代（`ui:3000`），WebSocket 升级支持                       |

> **覆盖机制**：`docker/docker-compose.yml` 通过文件挂载 `./docker/nginx/conf.d/default.conf:/etc/nginx/conf.d/default.conf:ro`；`docker/docker-compose.prod.yml` 按 `.env` 的 `NGINX_PROD_CONF`（默认 `prod-ssl.conf`）挂载对应站点配置覆盖开发配置（last-wins 生效）。

### 1.5 服务端口清单

| 服务        | 容器内端口                     | 开发环境暴露                            | 生产环境暴露                    | 说明                                                |
| --------- | ------------------------- | --------------------------------- | ------------------------- | ------------------------------------------------- |
| nginx     | 80 / 443                  | 8000（HTTP，.env 的 `API_PORT`）      | 80 + 8000/3000（prod 覆盖补齐） | 统一入口，一致性哈希负载均衡                                    |
| api       | 8000                      | 内部（经 Nginx:8000）                  | 内部（经 Nginx:8000）          | FastAPI 后端（3 副本 × 2 workers）                      |
| ui        | 3000                      | 本地 pnpm dev（:3000）                | 经 Nginx（:3000）            | Next.js 前端（standalone）                            |
| postgres  | 5432                      | `127.0.0.1:5432`（`POSTGRES_PORT`） | `127.0.0.1:5432`          | 数据库（PostgreSQL 15，max\_connections=600）           |
| pgbouncer | 5432                      | 内部                                | 内部                        | 连接池（transaction 模式，80 后端连接）                       |
| minio     | 9000 / 9001               | `127.0.0.1:9000/9001`             | `127.0.0.1:9000/9001`     | 对象存储 API / 控制台（`MINIO_BIND_IP` 可改为 `0.0.0.0`）     |
| redis     | 6379                      | 内部                                | 内部                        | 缓存/消息队列（maxmemory 2gb，生产带密码）                      |
| searxng   | 8080                      | 内部                                | 内部（profile 启用）            | 元搜索引擎（`COMPOSE_PROFILES=searxng` 门控）              |
| sandbox   | 8080 / 9222 / 5900 / 5901 | 动态                                | 动态                        | 沙箱（8080=FastAPI, 9222=CDP, 5900=VNC, 5901=VNC-WS） |

> **环境端口对照**：开发 UI `3000` / API `8000` / PostgreSQL `5432`；生产 UI `3000` / API `8000` / PostgreSQL `5432`。

### 1.6 Redis 客户端配置（代码内置，api/app/infrastructure/storage/redis.py）

| 参数                       | 值      | 说明                                       |
| ------------------------ | ------ | ---------------------------------------- |
| `socket_timeout`         | `30`   | 单次读写超时（秒），适配长任务（deep\_research/browser）  |
| `socket_connect_timeout` | `10`   | 建立连接超时（秒）                                |
| `health_check_interval`  | `30`   | 健康检查间隔（秒），自动发现并重建失效连接                    |
| `max_connections`        | `100`  | 连接池上限（T0.2 提升；SSE 订阅走 Pub/Sub 多路复用不占共享池） |
| `decode_responses`       | `True` | 自动解码为字符串                                 |

> Redis 服务器配置（docker/docker-compose.yml）：`maxmemory 2gb`，`maxmemory-policy volatile-lru`（仅淘汰带 TTL 的可过期 key，保护持久化 key），`io-threads 4`，`appendonly yes`（AOF 持久化）。

### 1.7 PgBouncer 连接池配置（docker/docker-compose.yml）

| 参数                     | 值             | 说明                                            |
| ---------------------- | ------------- | --------------------------------------------- |
| `POOL_MODE`            | `transaction` | 事务级连接复用，最大化连接利用率                              |
| `MAX_CLIENT_CONN`      | `2000`        | 客户端连接上限                                       |
| `DEFAULT_POOL_SIZE`    | `80`          | 后端连接池大小（PostgreSQL max\_connections=600，余量充足） |
| `RESERVE_POOL_SIZE`    | `30`          | 预留连接（突发流量缓冲）                                  |
| `RESERVE_POOL_TIMEOUT` | `3`           | 预留连接激活超时（秒）                                   |
| `AUTH_TYPE`            | `plain`       | 认证方式                                          |

***

## 二、开发环境部署

开发环境采用**前后端分离运行**模式：后端基础设施通过 Docker Compose 容器化运行（含 Nginx 负载均衡 + PgBouncer + 3 个 API 副本），前端 UI 通过 Node.js 本地运行（便于 HMR 热更新调试）。

### 2.1 前置环境要求

| 要求             | 最低版本                                 | 推荐版本                                 | 说明                                         |
| -------------- | ------------------------------------ | ------------------------------------ | ------------------------------------------ |
| 操作系统           | Windows 10 / macOS 12 / Ubuntu 20.04 | Windows 11 / macOS 14 / Ubuntu 22.04 | 需支持 Docker                                 |
| Docker Desktop | 27.0                                 | 27.5+                                | 含 Docker Engine + Compose v2               |
| Docker Compose | v2.20                                | v2.32+                               | Docker Desktop 内置（使用 `docker compose` 命令）  |
| Node.js        | 22.x LTS                             | 24.x LTS                             | 前端构建运行（ui 要求 ≥22）                          |
| pnpm           | 9.x                                  | 10.x                                 | 前端包管理（`npm i -g pnpm` 或 `corepack enable`） |
| 系统内存           | 8 GB                                 | 16 GB+                               | Docker VM 默认内存 + 沙箱镜像构建                    |
| 磁盘空间           | 20 GB                                | 40 GB+                               | 镜像（sandbox 约 3.3GB） + 数据卷                  |
| CPU            | 4 核                                  | 8 核+                                 | 沙箱构建与多副本运行                                 |

### 2.2 一键部署后端（推荐）

```powershell
# Windows（在项目根目录执行，默认 development 环境）
.\deploy.ps1
```

```bash
# Linux / macOS（在项目根目录执行）
./deploy.sh development
```

`deploy.ps1` 自动完成 11 个步骤：

1. 检查 Docker 运行状态
2. 从 `api/.env.example` 创建 `.env`（如不存在；仓库当前提供 `api/.env.dev.example`，首次执行前先复制重命名）；生产模式校验 `ENV=production`、无 `CHANGE_ME_*` 残留
3. 停止旧容器 + 清理残留沙箱（先停 API 再清沙箱，避免孤儿容器）
4. 构建 Sandbox 三层镜像（base\[OS+Chrome+字体] → runtime\[Python 依赖] → app\[代码秒级]）
5. 构建 API 镜像
6. 构建 PgBouncer 镜像（生产环境额外构建 UI 镜像）
7. 启动所有服务（3 个 API 副本，`docker compose --env-file .env -f docker/docker-compose.yml up -d --scale api=3`）
8. **nginx 配置自检与自愈**（校验 WebSocket `Upgrade` 转发头，缺失则强制重建 nginx 容器重绑配置）
9. 等待服务就绪（约 60-90 秒）并打印状态
10. 验证 PgBouncer 连接池 + Nginx 网关 + API 健康（探针 `/api/status/live`）
11. 验证辅助服务（SearXNG 仅 profile 启用时校验）+ 代码一致性校验（MD5 比对）

> **数据库迁移自动执行**：`api-migrate` 服务在 API 启动前运行 `alembic upgrade head`（幂等），确保 schema 一致。多副本场景下避免并发迁移竞态。

> **重要：Docker 部署需调整 .env 中的连接地址**。`api/.env.dev.example` 模板默认值为本地非 Docker 开发场景（`localhost`、库名 `tbdatabase`）。Docker 部署时务必修改为容器内通信值：
>
> ```env
> # Docker 部署必改项（容器内通过服务名通信）
> SQLALCHEMY_DATABASE_URI=postgresql+asyncpg://postgres:postgres@pgbouncer:5432/tbdatabase
> REDIS_HOST=redis
> REDIS_PORT=6379
> ```

### 2.3 手动 Docker Compose 部署（可选）

```bash
# 构建并启动后端全部服务（3 个 API 副本）
docker compose --env-file .env -f docker/docker-compose.yml up -d --build --scale api=3

# 查看服务状态
docker compose --env-file .env -f docker/docker-compose.yml ps

# 等待 API 健康检查通过（约 30-60 秒，首次构建沙箱镜像约 10-15 分钟）
```

### 2.4 启动前端 UI（本地 Node.js 运行）

```powershell
# 进入前端目录
cd ui

# 安装依赖（首次执行）
pnpm install

# 启动开发服务器（端口 3000）
pnpm dev
```

### 2.5 配置前端 API 地址

前端通过 `NEXT_PUBLIC_API_BASE_URL` 环境变量指定后端地址。本地开发时，在 `ui/` 目录创建 `.env.local`（可复制 `ui/.env.local.example`）：

```bash
# 后端 API 地址（本仓库 .env 的 API_PORT=8000；默认 8000，经 Nginx 负载均衡）
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
# dev server 放行的局域网来源（Next 16 默认拦截非 localhost 源的 /_next/* 请求）
NEXT_DEV_ORIGIN=xx.xx.xx.xx, localhost # xx.xx.xx.xx为 IP 地址
```

> **重要**：若不创建 `.env.local`，前端在开发模式会使用 [ui/src/lib/api/fetch.ts](ui/src/lib/api/fetch.ts) 中的本机兜底地址 `http://localhost:8000/api`；跨机器/局域网访问时务必通过 `.env.local` 覆盖为实际地址。
>
> **`NEXT_DEV_ORIGIN`**：Next 16 默认拦截非 `localhost` 来源的 `/_next/*` 请求，导致 WebSocket **握手错误**与模块缓存异常。该值由 [ui/next.config.ts](ui/next.config.ts) 读取后注入 `allowedDevOrigins`（并始终追加 `localhost`），**无需修改 `next.config.ts`**。

### 2.6 验证后端服务

```bash
# 1.查看服务状态（应全部为 healthy）
docker compose --env-file .env -f docker/docker-compose.yml ps

# 2.验证 API 存活（免认证探针，经 Nginx 负载均衡；详情端点 /api/status 需 JWT）
curl http://localhost:8000/api/status/live

# 3.验证 SearXNG（仅 COMPOSE_PROFILES=searxng 启用时；容器内访问，端口未暴露到宿主机）
docker compose --env-file .env -f docker/docker-compose.yml exec searxng wget -qO- http://127.0.0.1:8080/healthz

# 4.验证 SSO 配置接口
curl http://localhost:8000/api/auth/sso/config

# 5.访问 API 文档
# 浏览器打开 http://localhost:8000/docs
```

预期输出（`docker compose --env-file .env -f docker/docker-compose.yml ps`）：

```
NAME              STATUS                   PORTS
api               Up (healthy)             8000/tcp
api-migrate       exited (0)               8000/tcp
nginx             Up                       0.0.0.0:8000->80/tcp
pgbouncer         Up (healthy)             5432/tcp
postgres          Up (healthy)             5432/tcp
redis             Up (healthy)             6379/tcp
```

> **SearXNG 默认不启动**：`searxng` 由 `COMPOSE_PROFILES=searxng` 门控，dev 默认不出现；未启用时 `search_web` 自动降级 Bing 兜底。
>
> **sandbox 容器状态为 Exited 是正常行为**：docker-compose 中的 sandbox 服务仅用于构建 `sandbox:latest` 镜像，实际沙箱容器由 API 通过 Docker SDK 在用户发起会话时按需创建（预热池预创建）。

### 2.7 SSO 登录

开发环境将 `OIDC_ISSUER` 指向测试 IdP（如 Keycloak/Authing 测试环境），用户通过 IdP 账号登录：

1. 浏览器访问 `http://localhost:3000`
2. 前端调用 `GET /api/auth/sso/config` 获取 OIDC 授权页 URL（含 state/nonce/PKCE）
3. 重定向到测试 IdP 登录页
4. 用户输入 IdP 账号密码登录
5. IdP 重定向回 `http://xx.xx.xx.xx:3000/callback?code=<授权码>&state=<状态>`
6. 前端调用 `POST /api/auth/sso/callback {code, state}` 换取 JWT
7. 登录成功，前端存储 JWT

> 开发环境需在 `.env` 中显式配置 `OIDC_ISSUER` / `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` / `OIDC_REDIRECT_URI`（详见 [四、SSO 单点登录配置详解](#四sso-单点登录配置详解)）。

***

## 三、生产环境部署

生产环境采用**全栈 Docker 化**模式：通过 `docker/docker-compose.prod.yml` 覆盖编排，新增 UI 服务、切换生产 Nginx 站点配置、配置资源限制和日志轮转，仅对外暴露 Nginx 端口。

> **当前生产为内外网双域名模式**：项目侧使用 `prod-http.conf`（内网 80 直服，配套 `ALLOW_INSECURE_SSO=true` 与双回调白名单），公网 TLS 由边缘 Nginx 终止后转发至部署服务器。若为单域名纯公网部署，改用 `prod-ssl.conf` 并在本机准备 SSL 证书。

### 3.1 硬件条件

| 资源    | 最低配置      | 推荐配置（支撑 20 并发） | 说明                                                    |
| ----- | --------- | -------------- | ----------------------------------------------------- |
| CPU   | 4 核       | 8 核+           | 沙箱构建与并发任务调度                                           |
| 内存    | 8 GB      | 32 GB+         | 单沙箱内存上限 `SANDBOX_MEM_LIMIT=2g`，API/PG/Redis 各 0.5-1GB |
| 磁盘    | 50 GB SSD | 100 GB+ SSD    | 镜像（sandbox 约 3.3GB） + 数据卷 + 沙箱临时文件                    |
| 网络带宽  | 10 Mbps   | 50 Mbps+       | SSE 流式输出 + 搜索抓取                                       |
| 公网 IP | 1 个       | 1 个            | 需开放 80/443 端口                                         |

> **沙箱内存是主要瓶颈**：每个活跃会话的沙箱容器（Ubuntu + Chromium + VNC + Python + LibreOffice）约占 1.5GB 内存。20 并发会话需预留 30GB+ 内存。

### 3.2 软件条件

| 要求             | 最低版本             | 推荐版本                 | 说明                                                           |
| -------------- | ---------------- | -------------------- | ------------------------------------------------------------ |
| 操作系统           | Ubuntu 22.04 LTS | Ubuntu 24.04 LTS     | 推荐 Linux 部署                                                  |
| Docker Engine  | 27.0             | 27.5+                | 容器运行时                                                        |
| Docker Compose | v2.20            | v2.32+               | 服务编排（v2 语法 `docker compose`）                                 |
| Git            | 2.30             | 2.40+                | 代码拉取                                                         |
| SSL 证书         | -                | Let's Encrypt / 商业证书 | 仅 HTTPS 模式（`prod-ssl.conf`）需要；内网 HTTP 模式（`prod-http.conf`）无需 |
| 正式域名           | -                | 必备                   | 已解析到服务器 IP，且在 IdP 后台已注册回调地址                                  |

### 3.3 完整部署实施步骤

#### 第 1 步：服务器初始化

```bash
# 1.更新系统
sudo apt update && sudo apt upgrade -y

# 2.安装 Docker（官方脚本）
curl -fsSL https://get.docker.com | sudo sh

# 3.将当前用户加入 docker 组（免 sudo）
sudo usermod -aG docker $USER
newgrp docker

# 4.验证安装
docker --version
docker compose version
```

#### 第 2 步：拉取项目代码

```bash
# 部署目录默认 /opt/app, 可用 APP_DIR 覆盖为任意目录/软链
APP_DIR="${APP_DIR:-/opt/app}"
# 克隆项目（或通过 scp 上传代码包）
git clone <your-repo-url> "$APP_DIR"
cd "$APP_DIR"
```

> **项目名与数据卷**：Compose 默认项目名为 `web-app`，容器名和数据卷前缀随之变化；沿用旧部署时请在 `.env` 设置 `COMPOSE_PROJECT_NAME=旧名称`，否则会创建并使用新的空数据卷。

#### 第 3 步：创建生产环境配置

```powershell
# 从生产模板创建 .env
cp .env.production.example .env

# 编辑 .env，替换所有 CHANGE_ME_* 占位符
vi .env
```

**生产环境必改项**：

```env
# 运行环境
ENV=production
LOG_LEVEL=INFO

# LLM 密钥（推荐外置注入，非空时优先于 config.yaml 的 llm_config.api_key）
LLM_API_KEY=<你的 LLM API Key>

# 数据库强密码
POSTGRES_PASSWORD=<强密码>
SQLALCHEMY_DATABASE_URI=postgresql+asyncpg://postgres:<强密码>@pgbouncer:5432/tbdatabase

# JWT 密钥（生成命令: openssl rand -hex 32）
SECRET_KEY=<openssl 生成的 64 位 hex>

# CORS 跨域配置（必须显式指定，不能留 *；双域名两个都要列）
CORS_ALLOWED_ORIGINS=http://xx.a.com,https://xx.b.com

# OIDC 生产配置（IdP 注册应用获取）
OIDC_ISSUER=https://idp.example.com/realms/main
OIDC_CLIENT_ID=<IdP 应用 Client ID>
OIDC_CLIENT_SECRET=<IdP 应用 Client Secret>

# 内外网双域名（当前生产；单域名纯 HTTPS 部署时改为单个 https 回调并设 ALLOW_INSECURE_SSO=false）
OIDC_REDIRECT_URI=http://xx.a.com/callback
OIDC_REDIRECT_URIS=http://xx.a.com/callback,https://xx.b.com/callback
OIDC_PUBLIC_ORIGINS=https://xx.b.com
OIDC_PUBLIC_ISSUER=                                      # 与内网 issuer 同源时留空
ALLOW_INSECURE_SSO=true                                  # 放行内网 http 回调（公网回调仍 https）

# SearXNG 密钥（生成命令: openssl rand -hex 32）+ 启用搜索容器
SEARXNG_SECRET=<openssl 生成的 64 位 hex>
COMPOSE_PROFILES=searxng

# 沙箱预热池（每 worker 语义，常驻总量 = 副本数 × 2 × MIN_SIZE，安全水位见 1.1）
SANDBOX_POOL_ENABLED=true
SANDBOX_POOL_MIN_SIZE=1
SANDBOX_HIBERNATE_ENABLED=true

# Nginx 模式与端口（内网 HTTP 模式；HTTPS 模式改 NGINX_PROD_CONF=prod-ssl.conf）
NGINX_PROD_CONF=prod-http.conf
API_PORT=80

# API 副本数（建议 ≥3，根据服务器资源调整）
API_REPLICAS=3
```

> **安全提示**：`deploy.ps1 -Environment production` / `deploy.sh` 会自动校验 `.env` 含 `ENV=production`、无 `CHANGE_ME_*` 残留占位符、值无反引号、`SECRET_KEY` 非默认值，未通过校验将终止部署。

#### 第 4 步：放置 SSL 证书（仅 HTTPS 模式）

```bash
# 创建 SSL 证书目录
mkdir -p docker/nginx/ssl

# 将证书文件放入：
#   docker/nginx/ssl/fullchain.pem   证书链（含中间证书）
#   docker/nginx/ssl/privkey.pem     私钥
```

> 证书可通过 Let's Encrypt（`certbot certonly`）、商业 CA 或企业内部 PKI 获取。证书文件名必须为 `fullchain.pem` 与 `privkey.pem`，路径对应 `docker/nginx/conf.d/prod-ssl.conf` 中的 `/etc/nginx/ssl/` 挂载点。**当前生产为内网 HTTP 模式（`prod-http.conf`）无需此步骤**；公网 TLS 由边缘 Nginx 终止。

#### 第 5 步：配置 AI 大模型与外部服务（可选）

```bash
vi api/config.yaml
```

修改 `llm_config` 中的 `api_key`、`base_url`、`model_name` 为实际值（**推荐改在 `.env` 用 `LLM_API_KEY` 注入**，避免密钥进入 git 跟踪文件；也可部署后经管理界面配置）。MCP/A2A 外部服务通过管理界面在线维护（配置存 DB）。

> **config.yaml 已 bind mount（单一事实源）**：修改（界面保存或直接编辑宿主文件）经配置签名热重建即时生效，**无需重建镜像**。

#### 第 6 步：一键部署（推荐）

```powershell
# Windows：生产环境部署（前后端全容器化）
.\deploy.ps1 -Environment production
```

```bash
# Linux 服务器（生产部署均基于 Linux）
cd "${APP_DIR:-/opt/app}" && git pull && sed -i 's/\r$//' deploy.sh && chmod +x deploy.sh && ./deploy.sh
```

生产模式下脚本额外执行：

- 校验 `.env` 含 `ENV=production`、无 `CHANGE_ME_*` 残留占位符、值无反引号、`SECRET_KEY` 非默认值
- 构建 UI 镜像（`docker build --build-arg NEXT_PUBLIC_API_BASE_URL=/api`）
- 使用 `--env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml` 叠加生产配置
- 启用 ui 服务 + 资源限制 + 日志轮转（`deploy.sh` 另做 SSO 双域名校验与对象存储冒烟测试）
- 健康检查使用免认证存活探针 `/api/status/live`

#### 第 7 步：手动部署（可选）

```bash
# 使用生产编排文件构建并启动（首次构建约 15-25 分钟，沙箱镜像较大约 3.3GB）
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --build --scale api=3
```

#### 第 8 步：验证服务状态

```bash
# 1.查看全部服务状态（应全部为 healthy）
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps

# 2.验证 API 存活探针（内网 HTTP 模式；HTTPS 模式加 -k 并用 https://）
curl http://localhost/api/status/live

# 3.验证前端页面
curl http://localhost/

# 4.（HTTPS 模式）验证 HTTP→HTTPS 跳转（应返回 301）
curl -I http://localhost/

# 5.验证 SSO 配置接口
curl http://localhost/api/auth/sso/config

# 6.访问 API 文档
# 浏览器打开 http://你的内网域名/docs
```

预期输出（内网 HTTP 模式；HTTPS 模式下 nginx 端口为 `80 + 443`）：

```
NAME              STATUS                   PORTS
api               Up (healthy)             8000/tcp
api-migrate       exited (0)               8000/tcp
nginx             Up                       0.0.0.0:80->80/tcp
pgbouncer         Up (healthy)             5432/tcp
postgres          Up (healthy)             5432/tcp
redis             Up (healthy)             6379/tcp
ui                Up (healthy)             3000/tcp
```

> `searxng` 仅在 `.env` 设置 `COMPOSE_PROFILES=searxng` 时出现。

#### 第 9 步：SSO 登录测试

1. 浏览器访问 `http://xx.a.com`（内网）或 `https://xx.b.com`（公网）
2. 自动重定向到对应 OIDC IdP 登录页（内网/公网 issuer 由 `OIDC_ISSUER` / `OIDC_PUBLIC_ISSUER` 决定）
3. 输入 IdP 账号密码登录
4. IdP 重定向回对应回调地址 `.../callback?code=<授权码>&state=<状态>`
5. 前端完成登录，跳转到首页

#### 第 10 步（可选）：配置防火墙

```bash
# 仅开放必要端口
sudo ufw allow 22/tcp      # SSH
sudo ufw allow 80/tcp      # HTTP（301 跳转 HTTPS）
sudo ufw allow 443/tcp     # HTTPS
sudo ufw enable
```

### 3.4 生产环境部署检查清单

- [ ] `.env` 中 `ENV=production`、`LOG_LEVEL=INFO`
- [ ] `.env` 无 `CHANGE_ME_*` 残留占位符、值无反引号（`deploy.sh` / `deploy.ps1` 自动校验）
- [ ] 已按 [安全提醒](#安全提醒部署前必改的密码与密钥) 逐项替换默认密码 / API Key / 密钥
- [ ] 数据库密码已修改（`POSTGRES_PASSWORD`）
- [ ] `SQLALCHEMY_DATABASE_URI` 指向 `pgbouncer:5432`，密码与 `POSTGRES_PASSWORD` 一致，库名为 `tbdatabase`
- [ ] `REDIS_PASSWORD` 已设置为强密码（生产 Redis 启用 `--requirepass`）
- [ ] `SECRET_KEY`（JWT 密钥）已修改为 `openssl rand -hex 32` 生成的强密钥
- [ ] `CREDENTIAL_ENCRYPTION_KEY` 已设置独立 Fernet 密钥并与数据库分开备份（留空将从 `SECRET_KEY` 派生）
- [ ] `CORS_ALLOWED_ORIGINS` 已设置为全部正式前端域名（双域名两个都要列），不能留 `*`
- [ ] `LLM_API_KEY` 已配置（推荐；留空会回落 config.yaml 内置 key，脚本仅告警）
- [ ] `COMPOSE_PROFILES=searxng` 已设置（生产启用搜索主引擎；留空降级 Bing）
- [ ] `SEARXNG_SECRET` 已设置为 `openssl rand -hex 32` 生成的强密钥
- [ ] OIDC IdP 凭据已配置（`OIDC_ISSUER` / `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET`）
- [ ] `OIDC_REDIRECT_URI` 与 IdP 注册地址完全一致；双域名另配 `OIDC_REDIRECT_URIS` / `OIDC_PUBLIC_ORIGINS` / `ALLOW_INSECURE_SSO=true`
- [ ] 对象存储已按 provider 配置（默认 MinIO：`MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` 与 `OSS_ACCESS_KEY` / `OSS_SECRET_KEY` 已替换 `minioadmin` 默认值，`OSS_PUBLIC_ENDPOINT` 为浏览器可达地址）
- [ ] `llm_config.max_concurrency` 全局预算已按上游 RPM 配额校准（500RPM→100）
- [ ] （可选）向量检索已配置 `EMBEDDING_PROVIDER` 与 Ollama 地址；留空则知识库仅使用 FTS 关键词模式
- [ ] Bot / A2A 入站等功能开关已按上线范围设置（默认 `off`；启用时改为 `on`）
- [ ] 沙箱休眠已开启（`SANDBOX_HIBERNATE_ENABLED=true`）
- [ ] `SANDBOX_POOL_MIN_SIZE` 已按 `副本数 × workers(2) × MIN_SIZE` 核算常驻沙箱总量（生产默认 1）
- [ ] 监控栈已启动（`docker/monitoring/`，Linux 全量含 node-exporter）且 `GRAFANA_ADMIN_PASSWORD` 已修改
- [ ] （HTTPS 模式）SSL 证书已放置（`docker/nginx/ssl/fullchain.pem` + `docker/nginx/ssl/privkey.pem`）
- [ ] 正式域名已解析到服务器 IP
- [ ] 防火墙仅开放所需端口（内网 HTTP：22/80；HTTPS：22/80/443）
- [ ] 数据卷已配置定期备份（`postgres_data`、`redis_data`）

### 3.5 生产环境资源限制与日志轮转（docker/docker-compose.prod.yml）

| 服务        | 内存限制   | 日志轮转     | 重启策略   | 说明                                      |
| --------- | ------ | -------- | ------ | --------------------------------------- |
| api       | 4 GB   | 50MB×5 份 | always | FastAPI + Docker SDK + Playwright（3 副本） |
| postgres  | 4 GB   | 50MB×5 份 | always | 主数据库                                    |
| redis     | 2 GB   | 50MB×5 份 | always | 缓存/会话/锁                                 |
| pgbouncer | 512 MB | 50MB×5 份 | always | 连接池                                     |
| ui        | 1 GB   | 50MB×5 份 | always | Next.js standalone                      |
| nginx     | 512 MB | 50MB×5 份 | always | 反向代理                                    |
| searxng   | 512 MB | 50MB×5 份 | always | 元搜索                                     |
| sandbox   | -      | 50MB×5 份 | no     | 仅构建镜像，按需创建                              |

> **日志轮转**：`json-file` 驱动，`max-size: 50m`，`max-file: 5`，单个服务最多保留 250MB 日志，防止磁盘占满。

### 3.6 发版上线与桌面端正式包（BH 轮）

**服务端发版**：

```bash
# 本地推送 → 服务器拉取 → 一键部署（deploy.sh 默认 production：全量镜像构建+迁移+健康检查+SSO双域名验证+对象存储冒烟）
git push && ssh <prod> "cd /path/to/<repo> && git pull && ./deploy.sh"
```

**桌面端正式包（Windows 开发机执行）**：

```powershell
# -ServerUrl/-WebUrl 为构建期注入的服务地址（随 asar 打包，运行时 env 可覆盖）；
# 缺省参数=开发机地址，正式发版必须显式传生产域名（内网 80 直服，/api 与连接器 WSS 同源反代）
.\build-exe.ps1 -Version 0.3.26 -ServerUrl http://xx.a.com -WebUrl http://xx.a.com
# 产物: desktop\app\release\XXXX助手 Setup 0.3.26.exe（含 asar 门禁校验）
```

**桌面端发布（升级触达）**：管理端「版本管理」上传 Setup exe（AV 轮通道：EXE→对象存储+发布登记）；已装客户端启动时轮询 `GET /api/desktop/latest-release` 与本地版本语义化比对，弹窗引导下载升级；新用户直接分发安装包。

要点（BH 轮实现）：`build-config.json` 构建期确定性重写（防上次正式配置残留进开发包）、gitignore 不入库（防环境串包）、asar 必需文件门禁含此项；Linux 打包同参数（`--server/--web-url`，build-linux.sh）。

***

## 四、SSO 单点登录配置详解

### 4.1 开发 vs 生产 配置对照表

| 配置项                                          | 开发环境                               | 生产环境                                                           | 说明                         |
| -------------------------------------------- | ---------------------------------- | -------------------------------------------------------------- | -------------------------- |
| `ENV`                                        | `development`                      | `production`                                                   | 运行环境（决定日志、https 校验等默认行为）   |
| `OIDC_ISSUER`                                | 测试 IdP issuer                      | **正式 IdP issuer**                                              | OIDC 发现与验签基准               |
| `OIDC_CLIENT_ID`                             | 测试 IdP Client ID                   | **正式 IdP Client ID**                                           | OIDC 应用客户端 ID              |
| `OIDC_CLIENT_SECRET`                         | 测试 IdP Client Secret               | **正式 IdP Client Secret**                                       | OIDC 应用客户端密钥               |
| `OIDC_REDIRECT_URI`                          | `http://xx.xx.xx.xx:3000/callback` | `http://xx.com/callback`                                       | 默认回调地址（白名单首项/兜底）           |
| `OIDC_REDIRECT_URIS`                         | (空)                                | 内外网双回调白名单                                                      | 按请求来源匹配回调地址                |
| `OIDC_PUBLIC_ORIGINS` / `OIDC_PUBLIC_ISSUER` | (空)                                | 公网 Origin / 公网 issuer                                          | 公网来源时切换公网 issuer           |
| `ALLOW_INSECURE_SSO`                         | `false`                            | `true`                                                         | 放行内网 http 回调（双域名部署需开启）     |
| `SECRET_KEY`                                 | 默认值                                | `openssl rand -hex 32`                                         | JWT 签名密钥                   |
| `CORS_ALLOWED_ORIGINS`                       | `*`                                | 全部正式域名（双域名都要列）                                                 | 允许跨域的前端域名（生产必须显式指定）        |
| `API_PORT` / `NGINX_PROD_CONF`               | `8000` / -                         | `80` / `prod-http.conf`（内网）或 `prod-ssl.conf`（HTTPS）            | Nginx 端口与站点配置模式            |
| 前端 API 地址                                    | `http://xx.xx.xx.xx:8000/api`      | `/api`（同源反代）                                                   | `NEXT_PUBLIC_API_BASE_URL` |
| `restart`                                    | `unless-stopped`                   | `always`                                                       | 容器重启策略                     |
| 日志                                           | 默认（无限制）                            | 轮转 50MB×5 份                                                    | 防止磁盘占满                     |
| 内存限制                                         | 无                                  | 各服务有上限                                                         | 防止 OOM 拖垮宿主机               |
| 沙箱预热池                                        | `SANDBOX_POOL_ENABLED=false`       | `SANDBOX_POOL_ENABLED=true` + `SANDBOX_HIBERNATE_ENABLED=true` | 生产开启降低冷启动延迟并防内存堆积          |

### 4.2 OIDC 发现与 issuer 选择机制

后端 [api/app/core/config.py](api/app/core/config.py) 不再内置任何 IdP 地址；所有端点来自 `{OIDC_ISSUER}/.well-known/openid-configuration`：

- `authorization_endpoint`：前端跳转授权页
- `token_endpoint`：后端授权码交换 / client\_credentials
- `jwks_uri`：ID Token 验签公钥
- `userinfo_endpoint`：可选用户信息兜底
- `end_session_endpoint`：登出 URL（可被 `OIDC_END_SESSION_ENDPOINT` 覆盖）

发现文档与 JWKS 在进程内缓存（默认 1 小时）；`kid` 未命中时强制刷新一次 JWKS。

**内外网双域名**：`/auth/sso/config` 按请求来源（回调参数 > Origin > Referer）匹配 `OIDC_REDIRECT_URIS` 白名单；来源命中 `OIDC_PUBLIC_ORIGINS` 时使用 `OIDC_PUBLIC_ISSUER`（未配置则回落到 `OIDC_ISSUER`）。

> IdP 域名如需像公司内网域名一样固定解析，可在 api 容器 `extra_hosts` 中按实际域名添加静态绑定；代码不再硬编码任何 IdP 域名。
>
> ⚠️ 若容器走公网 DNS 被污染导致 token 交换 302，排查方式与历史分流域名问题一致：确认 `extra_hosts` 绑定与 DNS 视图。

### 4.3 SSO 配置项填写指引

#### 开发环境

```env
# .env 中的 OIDC 配置（开发环境）
ENV=development

# 指向测试 IdP（Keycloak/Authing 等）
OIDC_ISSUER=https://idp-test.example.com/realms/main
OIDC_CLIENT_ID=<测试 IdP Client ID>
OIDC_CLIENT_SECRET=<测试 IdP Client Secret>

# 回调地址：改为你的开发机 IP:3000（需在测试 IdP 后台已注册）
OIDC_REDIRECT_URI=http://xx.xx.xx.xx:3000/callback
```

#### 生产环境（内外网双域名）

```env
# .env 中的 OIDC 配置（生产环境）
ENV=production

# 正式 IdP 凭据（需在 IdP 后台注册应用获取）
OIDC_ISSUER=https://idp.example.com/realms/main
OIDC_CLIENT_ID=<正式 IdP Client ID>
OIDC_CLIENT_SECRET=<正式 IdP Client Secret>

# --- 内外网双域名（当前生产；两个回调均需在 IdP 后台注册）---
OIDC_REDIRECT_URI=http://xx.a.com/callback
OIDC_REDIRECT_URIS=http://xx.a.com/callback,https://xx.a.com/callback
OIDC_PUBLIC_ORIGINS=https://xx.b.com
OIDC_PUBLIC_ISSUER=                              # 与内网 issuer 同源时留空
ALLOW_INSECURE_SSO=true                          # 放行内网 http 回调（公网回调仍 https）
CORS_ALLOWED_ORIGINS=http://xx.a.com,https://xx.b.com

# --- 单域名纯 HTTPS 模式（切换时）---
# OIDC_REDIRECT_URI=https://你的域名/callback
# OIDC_REDIRECT_URIS=
# ALLOW_INSECURE_SSO=false
```

**关键提醒**：

- `OIDC_REDIRECT_URI` / `OIDC_REDIRECT_URIS` 中每个回调地址必须与 IdP 后台注册地址**完全一致**（含协议、域名、端口、路径）
- `OIDC_ISSUER` / `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` / `OIDC_REDIRECT_URI` 必须同时配置；只配置一部分会被生产启动校验拒绝
- 公网回调必须是 HTTPS；内网 http 回调需 `ALLOW_INSECURE_SSO=true` 豁免
- IdP 客户端凭据（开发/生产）是**不同**的，切勿混用
- 登出依赖 IdP 的 `end_session_endpoint`；IdP 不提供时可留空，系统仅做本地登出

### 4.4 OIDC 标准端点与安全约束

所有端点均由发现文档提供，不依赖任何厂商路径：

| 端点   | 来源                       | 说明                                                    |
| ---- | ------------------------ | ----------------------------------------------------- |
| 授权页  | `authorization_endpoint` | 前端跳转，携带 `state`/`nonce`/PKCE challenge                |
| 令牌端点 | `token_endpoint`         | 后端授权码交换与 client\_credentials                          |
| 用户信息 | `userinfo_endpoint`      | 可选，ID Token 缺字段时补齐                                    |
| JWKS | `jwks_uri`               | ID Token 验签（`kid` 未命中自动刷新一次）                          |
| 登出   | `end_session_endpoint`   | RP-Initiated Logout，可被 `OIDC_END_SESSION_ENDPOINT` 覆盖 |

安全约束：

- 授权码交换必须携带 `redirect_uri` 与 PKCE `code_verifier`；回调地址以 Redis 中 `state` 绑定值为准
- `state` 一次性消费（GETDEL），默认 10 分钟过期；Redis 不可用时 fail-closed
- ID Token 必须通过 JWKS 验签，校验 `iss/aud/exp/iat/nbf/nonce`，多 audience 时校验 `azp`
- 仅允许非对称签名算法（RS/ES/PS），拒绝 `none` 与 `HS*`
- 日志不记录 `access_token`/`id_token`/`refresh_token`/`client_secret`

***

## 附加：1000 人并发就绪与优化成果

> 详细方案与验证记录（架构演进、压测与 E2E 报告）仅保留在本地/历史分支，当前仓库不再包含 `docs/optimization/` 目录。
>
> 注：早期仓库中的压测资产（`docs/optimization/load_test/`，Locust 脚本）当前已不在仓库内。

### 已落地优化（T0-T5.1，2026-08-22）

| 阶段   | 优化项                                                                               | 效果                                                        |
| ---- | --------------------------------------------------------------------------------- | --------------------------------------------------------- |
| T0   | Nginx worker\_connections 4096 / Redis 池 100 / 沙箱休眠开启 / 任务超时配置化                   | 连接与资源层加固                                                  |
| T1   | Pub/Sub 单连接多路复用 + 会话列表缓存(30s) + Nginx token 一致性哈希 + 兜底轮询配置化                       | 100 SSE 订阅实测 **100% 走多路复用**（Redis 连接数与用户数解耦），列表查询 DB 压力≈0 |
| T2   | 会话事件行表（session\_events 游标增量读+jsonb 双写）+ Redis Stream TTL                          | 断连补发实测 **4/4 无丢失**；事件读带宽降 90%                             |
| T3   | Swarm 多宿主调度引导 + 沙箱规格分级（standard/small）+ 休眠语义校准                                    | 单机 swarm 全链路实测通过；64G 宿主容量缺口关闭                             |
| T4   | api 侧 Prometheus 六盘指标 + `/api/metrics`（内网 ACL）+ Grafana 五大盘 + 9 条告警 + Locust 阶梯压测 | 100 用户压测 **1088 请求 0 失败**（SSE P95=26ms）                   |
| T5.1 | LLM 跨 worker 分布式信号量（Redis ZSet 全局预算）                                              | 全集群共享 max\_concurrency 预算，对齐上游 RPM 配额，Redis 异常自动降级        |

### 当前承载能力

- **测试环境（32G 单机）**：100 并发在线（50% 在线/30% idle/20% 活跃）稳定，0 失败
- **生产环境（64G 可扩展）**：按 1000 人模型（200 活跃任务/300 idle/500 在线）设计就绪，待生产环境全量压测验收（压测脚本资产需另行准备）

### 剩余关键路径（生产验收）

1. T4.2 全量压测（1000 用户 × 每档 30 分钟）
2. T3.1 跨机 Swarm 漂移验证（worker 节点加入指引见 `deploy.ps1 -Swarm`）
3. node-exporter 启动（宿主内存 >85% 告警生效）+ LLM 配额扩容（商务，2000RPM+ 或多 key）

***

## 常用运维命令

```bash
# ========== 开发环境（docker/docker-compose.yml）==========
docker compose --env-file .env -f docker/docker-compose.yml up -d --build --scale api=3   # 构建并启动后端（3 副本）
.\deploy.ps1                                 # 一键部署（推荐）
docker compose --env-file .env -f docker/docker-compose.yml ps                             # 查看服务状态
docker compose --env-file .env -f docker/docker-compose.yml logs -f api                    # 查看 API 日志
docker compose --env-file .env -f docker/docker-compose.yml logs -f nginx                  # 查看 Nginx 日志
docker compose --env-file .env -f docker/docker-compose.yml down                           # 停止全部服务
docker compose --env-file .env -f docker/docker-compose.yml down -v                        # 停止并清除数据卷（删数据，慎用）
docker compose --env-file .env -f docker/docker-compose.yml restart api                    # 重启 API
docker compose --env-file .env -f docker/docker-compose.yml up -d --scale api=5            # 扩缩容 API 副本

# ========== 生产环境（docker/docker-compose.prod.yml）==========
# 定义 compose 文件前缀变量（PowerShell）
$dc = "--env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml"

.\deploy.ps1 -Environment production          # Windows 一键生产部署（推荐）
cd "${APP_DIR:-/opt/app}" && git pull && sed -i 's/\r$//' deploy.sh && chmod +x deploy.sh && ./deploy.sh   # Linux 一键生产部署（推荐）
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --build --scale api=3   # 构建并启动全栈
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps                             # 查看服务状态
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml logs -f nginx                  # 查看 Nginx 日志
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml logs -f ui                     # 查看 UI 日志
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml restart api                    # 重启 API
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml down                           # 停止全部服务
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --scale api=5            # 扩缩容 API 副本

# ========== 网络 / DNS 排查（分流域名静态绑定）==========
# 分流域名应解析到内网IP（而非公网GTM网关），否则 SSO token 交换 302
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml exec api getent hosts <IdP域名>
docker inspect "${COMPOSE_PROJECT_NAME:-web-app}-api-1" --format '{{json .HostConfig.ExtraHosts}}'   # 查看 extra_hosts 绑定

# ========== 监控栈（独立启用，须显式指定根 .env）==========
docker compose --env-file .env -f docker/monitoring/docker-compose.monitoring.yml up -d prometheus grafana

# ========== SSL 证书更新（HTTPS 模式，不中断服务）==========
# 1. 替换 docker/nginx/ssl/fullchain.pem 与 docker/nginx/ssl/privkey.pem
# 2. 重载 Nginx 配置（若文件被替换为新 inode，reload 无效，需 up -d --force-recreate nginx）
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml exec nginx nginx -s reload
# 3. 验证证书
curl -vI https://你的域名 2>&1 | grep -A5 "SSL certificate"

# ========== 数据库 ==========
# 迁移在 api-migrate 服务启动时自动执行（alembic upgrade head），无需手动运行
# 如需手动执行：
docker compose --env-file .env -f docker/docker-compose.yml run --rm --entrypoint alembic api-migrate upgrade head  # 执行迁移
docker compose --env-file .env -f docker/docker-compose.yml exec api alembic revision --autogenerate -m "描述"      # 生成迁移脚本
docker compose --env-file .env -f docker/docker-compose.yml exec postgres pg_dump -U postgres tbdatabase > backup.sql   # 备份数据库
docker compose --env-file .env -f docker/docker-compose.yml exec -T postgres psql -U postgres tbdatabase < backup.sql   # 恢复数据库

# ========== 沙箱管理 ==========
docker ps --filter "name=sandbox-"                  # 查看运行中的沙箱
docker rm -f sandbox-<8位UUID>                     # 手动销毁沙箱
docker images | grep sandbox                       # 查看沙箱镜像

# ========== 前端 UI（本地开发）==========
cd ui
pnpm install                                       # 安装依赖
pnpm dev                                           # 启动开发服务器（端口 3000）
pnpm build                                         # 构建生产产物
pnpm test                                          # 运行单元测试（vitest）

# ========== 日志管理（生产）==========
# 生产环境已配置日志轮转（max-size: 50m, max-file: 5），单个服务最多保留 250MB 日志
docker inspect --format='{{.LogPath}}' <容器名>      # 查看容器日志文件路径
docker system prune -a --volumes                    # 清理所有未使用的 Docker 资源（谨慎操作）
```

***

## 常见问题

### Q1: 启动后 API 服务一直重启？

1. 检查 PostgreSQL、PgBouncer、Redis 是否健康：`docker compose --env-file .env -f docker/docker-compose.yml ps`
2. 检查 `.env` 中 `SQLALCHEMY_DATABASE_URI` 是否正确（主机名应为 `pgbouncer`、库名 `tbdatabase`；容器内勿用 `localhost`）
3. 检查 `api-migrate` 服务是否成功完成（迁移失败会导致 API 不启动）：`docker compose --env-file .env -f docker/docker-compose.yml logs api-migrate`
4. 检查 LLM 密钥是否有效：`LLM_API_KEY`（.env，优先）或 `api/config.yaml` 的 `llm_config.api_key`
5. 生产模式重点：查看是否有"\[生产环境配置校验失败]"（SECRET\_KEY/CORS/SSO 凭据为默认值或键缺失）
6. 查看日志：`docker compose --env-file .env -f docker/docker-compose.yml logs api`

### Q2: 沙箱容器创建失败？

1. 确保 Docker Socket 已挂载（compose 中 `api` 服务配置了 `/var/run/docker.sock`）
2. 确保 `sandbox:latest` 镜像已构建：`docker images | grep sandbox`
3. 确保沙箱网络 `web-app-network` 存在：`docker network ls | grep web-app`
4. 检查磁盘空间是否充足：`df -h`

### Q3: 搜索功能不工作？

1. 确认 SearXNG 已启用：`searxng` 由 `COMPOSE_PROFILES=searxng` 门控；未启用时 `search_web` 自动降级 Bing 兜底，功能不中断
2. 已启用时检查容器健康：`docker compose --env-file .env -f docker/docker-compose.yml ps searxng`
3. 国内服务器可能需配置代理：`.env` 中设置 `SANDBOX_HTTPS_PROXY`

### Q4: 前端无法连接后端？

1. **开发环境**：确认 `ui/.env.local` 中 `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api` 与 `NEXT_DEV_ORIGIN=<本机IP>, localhost`
2. **若不创建 `.env.local`**，前端在开发模式会使用本机兜底地址 `http://localhost:8000/api`，跨机器访问需覆盖
3. **生产环境**：确认 Nginx 配置正确，`/api/` 反代到 `api:8000`，前端使用 `/api`（同源反代）
4. 检查浏览器控制台 CORS 错误：后端从 `CORS_ALLOWED_ORIGINS` 读取允许的域名（开发默认 `*`，生产必须显式指定）

### Q5: 如何更换 AI 模型？

编辑 `api/config.yaml` 的 `llm_config`，修改 `base_url`、`api_key`、`model_name`。任何兼容 OpenAI API 格式的服务均可接入（DeepSeek、通义千问、智谱 GLM、Kimi、本地 Ollama 等）。推荐通过\*\*管理界面（系统设置→模型供应商）\*\*修改——保存即写宿主文件（bind mount 单一事实源），全部 API 副本经配置签名热重建在下一次请求生效，**无需重建镜像**。

### Q6: 如何添加新的 MCP 工具？

MCP/A2A 配置已迁移至数据库（`mcp_servers`/`a2a_servers` 表），通过\*\*管理界面（MCP 服务管理）\*\*在线增删与启停，无需修改配置文件或重启。

### Q7: SSO 登录失败？

1. **检查 OIDC 配置完整性**：`OIDC_ISSUER` / `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` / `OIDC_REDIRECT_URI` 必须同时配置；只配置一部分会被生产启动校验拒绝
2. **检查发现文档**：浏览器访问 `{OIDC_ISSUER}/.well-known/openid-configuration` 应可访问；容器内网络需能访问 IdP
3. **检查回调地址**：`OIDC_REDIRECT_URI` / `OIDC_REDIRECT_URIS` 必须与 IdP 后台注册的回调地址**完全一致**（含协议、域名、端口、路径）
4. **内网 http 回调**：需 `ALLOW_INSECURE_SSO=true` 豁免；公网回调仍必须为 HTTPS
5. **报"登录状态已失效"**：`state` 已过期/被重放，或前端未透传 `state`；确认前端回调页带 `state` 参数
6. **报"ID Token 校验失败"**：检查 IdP 签名算法是否在发现文档声明、`nonce` 是否一致、服务器时钟是否偏差过大
7. **查看后端日志**：`docker compose --env-file .env -f docker/docker-compose.yml logs api`，搜索 `OIDC` 相关错误
8. **验证 SSO 配置接口**：`curl http://localhost:8000/api/auth/sso/config`（开发/内网）或 `curl -k https://域名/api/auth/sso/config`（HTTPS）

### Q8: 修改 config.yaml 后如何生效？

`config.yaml` 已 bind mount 进所有 API 副本（单一事实源），修改（管理界面保存或直接编辑宿主文件）后经配置签名热重建自动生效，**无需重建镜像、无需重启**。校验多副本一致性：`docker compose --env-file .env -f docker/docker-compose.yml exec api md5sum /app/config.yaml`（各副本与宿主文件应一致）。

### Q9: 生产环境部署前如何校验配置？

`deploy.sh`（Linux）/ `deploy.ps1 -Environment production`（Windows）会自动校验：

- `.env` 必须含 `ENV=production`（防止误用开发配置部署到生产）
- `.env` 不能含 `CHANGE_ME_*` 残留占位符（防止误用模板值部署）
- `.env` 值不允许反引号、`SECRET_KEY` 不得为内置默认值

未通过校验将终止部署并提示具体错误。

### Q10: 如何更新 SSL 证书？

```bash
# 1. 替换证书文件
# 将新的 fullchain.pem 和 privkey.pem 放到 docker/nginx/ssl/ 目录

# 2. 重载 Nginx 配置（不中断服务）
#    注意：若文件被替换为新 inode，reload 会读到旧内容，需 up -d --force-recreate nginx 重绑
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml exec nginx nginx -s reload

# 3. 验证证书
curl -vI https://你的域名 2>&1 | grep -A5 "SSL certificate"
```

### Q11: 如何备份数据库？

```bash
# 备份
docker compose --env-file .env -f docker/docker-compose.yml exec postgres pg_dump -U postgres tbdatabase > backup_$(date +%Y%m%d).sql

# 恢复
docker compose --env-file .env -f docker/docker-compose.yml exec -T postgres psql -U postgres tbdatabase < backup_YYYYMMDD.sql
```

建议配置 cron 定时备份：

```bash
# 每日凌晨 3 点备份
0 3 * * * cd "${APP_DIR:-/opt/app}" && docker compose --env-file .env -f docker/docker-compose.yml exec -T postgres pg_dump -U postgres tbdatabase > /backups/tbdatabase_$(date +\%Y\%m\%d).sql
```

***

## 技术栈总览

| 层级       | 技术                                              | 说明                                                              |
| -------- | ----------------------------------------------- | --------------------------------------------------------------- |
| **前端**   | Next.js 16.1.6 + React 19.2.3                   | App Router 服务端渲染 + 客户端交互，output: standalone                     |
|          | Tailwind CSS 4 + Radix UI                       | 样式与组件库                                                          |
|          | noVNC                                           | 浏览器内远程桌面（沙箱 VNC）                                                |
|          | docx-preview / pptx-preview / pdfjs-dist / xlsx | 会话文件在线预览                                                        |
|          | pnpm                                            | 包管理（corepack 激活）                                                |
| **桌面端**  | Electron 33 + Python sidecar                    | Web 主窗 + 本地节点连接器；出站 WSS、目录白名单、命令审批、PyInstaller/NSIS/AppImage 打包 |
| **后端**   | Python 3.12 + FastAPI                           | 异步高性能 API 框架                                                    |
|          | SQLAlchemy 2.0 + Alembic + asyncpg              | 异步 ORM + 数据库迁移 + PostgreSQL 驱动                                  |
|          | Pydantic Settings                               | 类型安全的环境变量管理                                                     |
|          | Docker SDK (python-docker)                      | 沙箱容器动态管理                                                        |
|          | Playwright                                      | 浏览器自动化（CDP 协议）                                                  |
|          | APScheduler + sse-starlette                     | 定时任务调度 + SSE 流式响应                                               |
|          | python-jose + bcrypt                            | JWT 认证 + 密码哈希                                                   |
|          | httpx + cryptography                            | 异步 HTTP 客户端（OIDC 发现/令牌/userinfo）+ 凭证加密                          |
|          | uvicorn + uv                                    | ASGI 服务器（多 worker）+ 依赖管理                                        |
| **认证**   | OIDC 授权码 + PKCE                                 | SSO 单点登录（对接企业 OIDC IdP）                                         |
|          | JWT (access + refresh)                          | 应用侧会话管理                                                         |
|          | Redis 黑名单                                       | 登出 token 失效                                                     |
| **AI**   | OpenAI 兼容 API                                   | LLM 接入（DeepSeek/GLM/Qwen/Kimi 等，主/快/规划/多模态分级）                   |
|          | MCP 协议 (streamable-http)                        | 外部工具集成（连接池复用）                                                   |
|          | A2A 协议                                          | Agent 互联（含入站）                                                   |
|          | Ollama Embedding（可选）                            | 知识库向量检索（默认 `bge-m3`）                                            |
| **基础设施** | PostgreSQL 15                                   | 关系型数据库（max\_connections=600）                                    |
|          | PgBouncer                                       | 连接池（transaction 模式，80 后端连接）                                     |
|          | Redis 7.2.4                                     | 缓存 + 消息队列 + SSE 事件流 + Token 黑名单（maxmemory 2gb）                  |
|          | MinIO                                           | 对象存储（私有桶 + 预签名下载，可切换腾讯 COS / 阿里 OSS）                            |
|          | Nginx (latest)                                  | 反向代理 + 负载均衡（一致性哈希）+ SSE/WebSocket + SSL 终止                      |
|          | Docker Compose v2                               | 服务编排（多副本水平扩展）                                                   |
| **沙箱**   | Ubuntu 22.04                                    | 隔离执行环境                                                          |
|          | Chromium + CDP (9222)                           | 浏览器自动化                                                          |
|          | Xvfb + x11vnc + websockify (5900/5901)          | 虚拟显示 + VNC 远程桌面                                                 |
|          | Supervisor                                      | 多进程管理                                                           |
|          | Python 3.10 + Node.js 24                        | 代码执行环境                                                          |
|          | LibreOffice + poppler + qpdf + pandoc           | 文档处理工具链                                                         |
| **搜索**   | SearXNG                                         | 元搜索引擎（Google/Bing/DDG/Wikipedia/Brave 聚合）                       |
| **多模态**  | 经 MCP 管理界面动态接入                                  | 如智谱 BigModel：glm-4.6v (视觉) / cogview-4 (绘图) / glm-asr-2512 (语音) |

***

## 相关文档

| 文档                                                                   | 说明                                                             |
| -------------------------------------------------------------------- | -------------------------------------------------------------- |
| [部署配置指南.md](部署配置指南.md)                                               | 工业级部署与配置详细指南（架构总览、开发/生产部署、配置项参考、SSO 详解、Nginx、运维操作、监控栈、FAQ）     |
| [docker/README.md](docker/README.md)                                 | 容器编排与安装部署（服务拓扑、镜像构建、Nginx 模式、PgBouncer、监控、Swarm、运维命令）          |
| [desktop/README.md](desktop/README.md)                               | 桌面端与本地节点连接器（运行链路、安全防线、开发调试、Windows/Linux 打包、发版）                |
| [api/README.md](api/README.md)                                       | 后端 API（分层结构、核心链路、路由概览、配置、迁移、测试）                                |
| [api/app/README.md](api/app/README.md)                               | 后端分层与业务域结构（文件归属规则、依赖方向、各层职责）                                   |
| [ui/README.md](ui/README.md)                                         | 前端 UI（页面与组件、API 地址解析、SSO、测试、构建部署）                              |
| [mcp-multimodal/readme.md](mcp-multimodal/readme.md)                 | 多模态 MCP 服务（视觉/OCR/语音/视频/绘图工具与独立部署）                             |
| [docker/minio/README.md](docker/minio/README.md)                     | MinIO 对象存储（镜像、端口、凭据、私有桶、预签名与备份）                                |
| [.specs/README.md](.specs/README.md)                                 | Spec Coding 工作流、变更分级与规格模板                                      |
| [AGENTS.md](AGENTS.md)                                               | AI 助手协作约束（改动前必读的硬规则入口）                                         |
| [docs/README.md](docs/README.md)                                     | 文档导航：01 架构总览 / 02 后端开发 / 03 前端开发 / 04 部署运维 / 05 本地调试 / 06 项目结构 |
| [docs/04-deployment-operations.md](docs/04-deployment-operations.md) | 部署运维指南（部署架构、环境准备、一键部署、配置管理、监控告警、故障排查、备份恢复、安全加固）                |
| [docs/01-architecture-overview.md](docs/01-architecture-overview.md) | 系统架构总览（Clean Architecture 分层、Agent 执行模型、工具系统、服务拓扑）             |

***

## 服务端一键部署

```bash
cd "${APP_DIR:-/opt/app}" && git pull && sed -i 's/\r$//' deploy.sh && chmod +x deploy.sh && ./deploy.sh
```

> **重要**: 修改服务器 `.env` 后必须重新执行本命令使配置生效（容器环境变量在创建时固化，`docker compose restart` 不会重读 `.env`）；`dns` / `extra_hosts` 变更需重建 api 容器才生效。
>
> 部署末尾会自动在 api 容器内实测对象存储链路（`[OK] object storage reachable` 即正常，`[WARN]` 按提示排查 `.env` provider/端点/凭据），并做内外网双域名 SSO 校验。
