# 项目结构参考 — 全角色

> **文档角色**: 全角色
> **适用读者**: 所有开发与运维人员
> **版本**: 2.1.0 | **更新日期**: 2026-12-17

---

## 一、顶层结构

```
ThxBro/
├── api/                        # 后端 API 服务（Python 3.12 + FastAPI，分层架构）
├── ui/                         # 前端 Web 控制台（Next.js 16 + React 19）
├── desktop/                    # 桌面端（Electron 壳 + Python 本地节点 sidecar）
├── mcp-multimodal/             # 多模态 MCP 服务（视觉/OCR/语音/视频/绘图）
├── docker/                     # 容器编排与运行期配置中心（Compose / Nginx / PgBouncer / MinIO / 监控 / 沙箱镜像）
├── scripts/                    # 运维脚本（沙箱清理、dc 快捷命令、Swarm 初始化）
├── docs/                       # 项目参考文档（本目录）
├── .specs/                     # Spec Coding 规格驱动开发（CONSTITUTION / 工作流 / features）
├── .env                        # 运行配置（gitignored，从模板复制）
├── .env.development.example    # 开发环境变量模板
├── .env.production.example     # 生产环境变量模板
├── deploy.sh                   # Linux 一键部署脚本（生产默认，支持 development）
├── deploy.ps1                  # Windows 一键部署脚本（-Environment / -Swarm）
├── build-exe.ps1               # Windows 桌面端打包（内嵌 Python 运行时 + PyInstaller sidecar + NSIS）
├── build-linux.sh              # Linux 桌面端打包（AppImage / 可选 deb）
├── AGENTS.md                   # AI 助手协作约束（Spec Coding 入口）
├── 部署配置指南.md              # 部署与配置的单一事实源文档
└── README.md                   # 项目总览与完整部署说明
```

**模块职责**:

| 模块 | 技术栈 | 作用 |
|---|---|---|
| `api/` | Python 3.12 + FastAPI | 核心后端：HTTP/SSE/WS、Agent 编排、工具调度、业务域服务 |
| `ui/` | Next.js 16 + React 19 + TypeScript | Web 控制台：会话、任务账本、知识库、资料库、记忆、技能、Bot、自动化、管理端与组织控制台 |
| `desktop/` | Electron + Python | 桌面端双窗形态：云端 Web 主窗 + 本地节点连接器（在本机受控执行命令） |
| `mcp-multimodal/` | Python 3.12 + Playwright | 多模态 MCP 服务（图像理解 / OCR / 语音 / 视频 / 绘图 / 文档解析） |
| `docker/` | Docker Compose / Swarm | 编排、网关、连接池、对象存储、搜索、监控与沙箱镜像 |
| `scripts/` | Bash / PowerShell | 运维辅助脚本 |

> 部署细节与配置项的权威说明见 [部署配置指南](../部署配置指南.md)；接口与后端约定见 [api/README.md](../api/README.md)。

---

## 二、后端结构（api/）

### 2.1 顶层

```
api/
├── app/                        # 应用主体（分层 + 按业务域归类）
│   ├── main.py                 # FastAPI 入口：中间件、路由、异常处理、/api/metrics
│   ├── bootstrap/              # 组合根：wiring 依赖装配 + lifecycle 生命周期
│   ├── core/                   # 进程配置、系统设置覆盖、功能开关、安全、指标、时间
│   ├── interfaces/             # 接口层：HTTP 路由、Schema、中间件、错误映射
│   ├── application/            # 应用层：用例编排（17 个业务域 + errors）
│   ├── domain/                 # 领域层：模型、规则、Agent/Flow/Tool、端口与仓储接口
│   └── infrastructure/         # 基础设施层：persistence / external / storage / connector / observability
├── alembic/                    # 数据库迁移
│   ├── versions/               # 迁移脚本
│   └── env.py                  # 迁移运行入口
├── config/                     # 运行时实验开关（experiments.yaml）
├── scripts/                    # 运维脚本（管理员引导、凭证加密、技能导入/迁移）
├── skills/                     # 技能源文件（仅迁移/回退；生产事实源为数据库）
├── tests/                      # 单元测试（按 app 分层组织）
├── config.yaml                 # 运行时配置：Agent / 搜索 / 自动化 / 记忆 / 工具加载（模型目录与 MCP/A2A 在 DB）
├── pyproject.toml              # 依赖与项目元数据
├── requirements.txt            # 锁定依赖（含开发依赖）
├── uv.lock                     # uv 锁文件
├── Dockerfile                  # API 镜像构建
├── run.sh                      # 容器启动：uvicorn 多 worker（迁移由 api-migrate 负责）
├── dev.sh                      # 本地热重载启动
├── alembic.ini                 # Alembic 配置
└── .env.dev.example            # 开发环境变量模板
```

### 2.2 应用代码（app/）

```
app/
├── main.py                     # 应用实例、CORS/Auth 中间件、路由注册、指标端点
│
├── bootstrap/                  # 组合根（只做对象构造与生命周期，不含业务规则）
│   ├── lifecycle.py            # 启动/关闭编排（日志、迁移、连接、预热池、调度器、后台循环）
│   └── wiring/                 # 按业务域拆分的依赖工厂
│       ├── config.py  skills.py  status.py  files.py  sessions.py
│       ├── identity.py  admin.py  organization.py  projects.py  knowledge.py  memory.py
│       ├── user_services.py  bots.py  a2a.py  agents.py  queue.py  drive.py
│       ├── models.py  automation.py
│       └── runtime.py          # 运行期能力提供者（Redis / LLM / 缓存失效 / 本地节点）
│
├── core/                       # 进程级核心
│   ├── config.py               # Settings（Pydantic BaseSettings）
│   ├── system_settings.py      # 管理端系统设置覆盖层（DB > config.yaml > 代码默认值）
│   ├── features.py             # 运行时功能开关（按交互/助理/资料库/RBAC/i18n 分组；执行类默认关，只读投影与部分能力默认开）
│   ├── security.py             # JWT 认证、密码哈希
│   ├── metrics/                # 指标定义
│   └── timeutil.py
│
├── interfaces/                 # 接口层（协议转换，不含业务规则）
│   ├── http/
│   │   ├── router.py           # 唯一路由聚合入口
│   │   ├── dependencies.py     # 请求级依赖（当前用户 / 功能开关守卫；管理授权由 authz 策略校验）
│   │   ├── authz/              # 路由策略表与全局授权执行依赖
│   │   └── <业务域>/           # 20 个路由域，见下表
│   ├── schemas/<业务域>/       # 请求/响应 DTO；sessions/event.py 负责事件→SSE 映射
│   ├── middleware/auth.py      # 全局 JWT 认证
│   └── errors/                 # 统一异常响应
│
├── application/                # 应用层：用例编排（按业务域分目录）
│   ├── sessions/               # fork / ledger / lifecycle / recall / wake / worker
│   ├── agents/                 # chat / context / direct_reply / lifecycle / queued_execution / runtime / task
│   ├── bots/                   # backfill / group / management / registry / runtime
│   ├── automation/             # events / executions / routines / scheduling / templates
│   ├── memory/                 # extraction / user
│   ├── identity/               # access / deletion / oidc / preferences / registration / third_party / token / user + 授权审计与快照服务
│   ├── admin/                  # base / models / services / settings（含 email_service）
│   ├── app_config/             # catalog / usage
│   ├── organization/           # 组织控制台门面（复用 admin 子服务）
│   ├── a2a/  skills/  knowledge/  projects/  drive/  files/  user_services/  status/
│   └── errors/
│
├── domain/                     # 领域层：模型、规则、Agent/Flow/Tool、端口与仓储抽象
│   ├── agents/
│   │   ├── core/               #   Agent 基类、Token 计数、LLM 分级路由、MCP 事件总线
│   │   ├── orchestration/      #   Planner / ReAct / PlannerReActFlow / 计划更新策略
│   │   ├── tools/              #   工具集与工具包注册表
│   │   ├── prompts/            #   系统 / 规划 / 执行提示词 + fragments/
│   │   ├── classification/     #   意图分类、任务类型分类、技能提炼判定
│   │   ├── context/            #   步骤上下文、轮次信号
│   │   ├── delivery/           #   工具调用校验、批次核对、交付验收
│   │   ├── retrieval/          #   查询扩展、召回、LLM 重排
│   │   ├── runtime/            #   AgentTaskRunner、执行面、看门狗、沙箱引导
│   │   ├── models/             #   工具结果、审计、搜索/研究模型
│   │   └── repositories/       #   工具审计仓储接口
│   ├── sessions/               # context / events / lifecycle / models / projections / repositories
│   ├── ports/                  # 跨域能力端口：agents/health/identity/integration/llm/media/notifications/runtime/sandbox/search/security/storage/task
│   ├── <业务域>/               # a2a/admin/app_config/automation/bots/desktop_release/drive/files/identity/
│   │                           # knowledge/memory/projects/skills/status/subscription 的 models 与 repositories
│   ├── observability/          # 指标采集、性能剖析
│   └── experiments/            # 实验解析
│
└── infrastructure/             # 基础设施层（领域端口的具体实现）
    ├── persistence/<业务域>/   # ORM 模型 + DB 仓储实现；base.py / models_registry.py / uow.py
    ├── external/
    │   ├── llm/                #   OpenAI 兼容 / Anthropic / Gemini 适配、流式、DSML、Token、Embedding
    │   ├── sandbox/            #   Docker 沙箱（standalone / swarm）、预热池、TTL、清理
    │   ├── browser/            #   Playwright 自动化、可访问性快照、对话框监管、视觉点击
    │   ├── search/             #   DeepSeek Search/Fetch 主链、SearXNG 降级、正文抓取
    │   ├── file_storage/       #   MinIO / 腾讯 COS / 阿里 OSS + 工厂
    │   ├── email/              #   SMTP 投递适配器
    │   ├── message_queue/      #   Redis Stream 消息队列
    │   ├── task/  task_callback/  # Redis Stream 任务与异步回调
    │   ├── sso/                #   OIDC 客户端与第三方登录固定适配器
    │   ├── health_checker/  json_parser/  image/
    ├── storage/                # Redis/Postgres、分布式锁与信号量、各类缓存、Pub/Sub、TTL、权限快照缓存
    ├── connector/              # 桌面端本地节点桥（local_node_bridge）
    ├── observability/          # Prometheus 运行时水位采集
    ├── security/               # 凭证加密（credential_cipher）
    ├── logging/                # 日志初始化
    └── db_sanitize.py          # DB 敏感数据脱敏
```

**业务域一览（按层实际存在）**:

| 层 | 业务域 |
|---|---|
| `application/` | sessions、agents、bots、a2a、skills、memory、knowledge、drive、automation、identity、admin、organization、files、projects、user_services、status、app_config |
| `domain/` | 上述域对应的模型与规则，另有 subscription、desktop_release、observability、experiments |
| `interfaces/http/` | 上述域的路由，另有 authz、connectors、sandbox、desktop_release |

### 2.3 接口层路由域

| 目录 | 前缀 | 能力 |
|---|---|---|
| `identity/` | `/api/auth` | SSO 配置/回调、邮箱注册/密码登录、第三方登录、刷新、登出、当前用户、账号注销/恢复 |
| `status/` | `/api/status` | 健康检查（需认证）、`/api/status/live` 免认证存活探针 |
| `app_config/` | `/api/app-config` | 用户端聊天模型目录与我的模型 |
| `admin/app_config_routes.py` | `/api/app-config` | Agent/MCP/A2A 配置读写与连通性测试；`/features` 开关快照；`/models*` 模型目录、巡检与用量 |
| `admin/system_settings_routes.py` | `/api/app-config`、`/api/admin` | 公开品牌/导航 + 超管读写（DB 覆盖层） |
| `user_services/` | `/api/user-services` | 用户级 MCP/A2A 服务地址与凭据配置 |
| `user_settings/` | `/api/user-settings` | 用户的助理回复语气与人设 |
| `files/` | `/api/files` | 上传、元信息、直链解析、下载 |
| `drive/` | `/api/drive` | 文件库目录/文件、分享/外链、配额与 Agent 授权（`LIBRARY_ENABLED=off` 时 404） |
| `sessions/` | `/api/sessions` | 会话 CRUD、列表 SSE、聊天 SSE、文件/Shell、VNC、排队、任务账本 |
| `automation/` | `/api/scheduled-tasks`、`/api/template-tasks`、`/api/task-executions`、`/api/routines`、`/api/automation/webhook` | 定时任务、模板任务、执行历史、例程、Webhook |
| `admin/` | `/api/admin` | 用户/组织/角色/权限、订阅计划、内容治理、技能管理、MCP/A2A、资料库配额、授权审计、系统设置、桌面版本发布 |
| `organization/` | `/api/organization` | 组织控制台（owner/admin）：组织信息、成员、角色、权限目录与授权审计（默认关闭） |
| `authz/` | — | 管理端路由策略表与全局授权执行依赖 |
| `desktop_release/` | `/api/desktop/latest-release`、`/api/admin/desktop-releases` | 桌面端升级检查与发布管理 |
| `projects/` | `/api/projects` | 项目 CRUD、会话归属调整 |
| `knowledge/` | `/api/knowledge` | 知识库、文档导入、检索预览 |
| `memory/` | `/api/memories` | 长期记忆管理 |
| `skills/` | `/api/skills` | 统一技能目录、版本、安装、收藏、上传、对话提炼 |
| `bots/` | `/api/bots` | Bot 注册表与入站配置（功能开关） |
| `a2a/` | `/api/a2a` | A2A 协议入站（Agent Card、消息接收，功能开关） |
| `connectors/` | `/api/connector/ws` | 桌面本地节点协议桥（WebSocket） |
| `sandbox/` | `/api/internal/sandbox` | 沙箱异步任务回调（内部端点） |

### 2.4 技能目录（skills/）

`api/skills/` 是技能的**迁移/回退源**，运行时事实来源是数据库（`skills`、`skill_versions`、`skill_assets`、`skill_user_states`、`skill_usages`）。当前内置技能包括：

```
api/skills/
├── docx/  xlsx/  pptx/  powerpoint/  pdf/           # 文档/表格/演示与 PDF 处理
├── extracting-keywords/  markdown-converter/  mermaid-visualizer/  design-md/
├── arxiv/  maps/  find-file/  codebase-inspection/
├── antv-g2-chart/  antv-g6-graph/  architecture-diagram/  baoyu-infographic/
├── frontend-design/  popular-web-designs/  claude-design/
├── p5js/  ascii-video/  manim-video/  songsee/  songwriting-and-ai-music/  humanizer/
├── computer-operator/  blocked-page-recovery/  claude-code/  codex/  opencode/
├── freight-forwarder-compare/  freight-quote-advisor/  domestic-freight-compare/  xlan-freight-rate/
├── competitor-news-monitor/  product-price-monitor/  email-inbox-triage/  meeting-action-items/
├── weekly-review-planning/  document-to-action-items/
└── ...
```

单个技能目录至少包含 `SKILL.md`，可按需包含 `scripts/`、`references/`、`assets/`。

---

## 三、前端结构（ui/）

```
ui/
├── src/
│   ├── app/                       # App Router 页面
│   │   ├── layout.tsx             # 根布局（服务端注入 API 地址/品牌/语言）
│   │   ├── layout-client.tsx      # Provider 装配与 AuthGuard 路由守卫
│   │   ├── page.tsx               # 会话主页（对话 + 侧栏）
│   │   ├── login/page.tsx         # 登录页（SSO / 手机号密码 / 邮箱 / 注册）
│   │   ├── callback/page.tsx      # 统一回调（OIDC / 第三方登录、关联与补验证）
│   │   ├── recovery/page.tsx      # 公开的注销恢复页
│   │   ├── sessions/page.tsx      # 兼容路由（重定向到 /）
│   │   ├── sessions/[id]/page.tsx # 会话详情（SSE 渲染）
│   │   ├── tasks/page.tsx         # 任务账本
│   │   ├── knowledge/page.tsx     # 知识库
│   │   ├── library/page.tsx       # 资料库（知识库 + 文件库双标签）
│   │   ├── drive/public/[token]/page.tsx  # 文件库外链公开页
│   │   ├── skills/page.tsx        # 技能中心
│   │   ├── bots/page.tsx          # Bot 管理
│   │   ├── automation/page.tsx    # 定时任务 / 自动化
│   │   ├── services/page.tsx      # 用户服务配置
│   │   ├── organization/page.tsx  # 组织控制台（组织 owner/admin）
│   │   └── admin/page.tsx         # 平台管理端
│   │
│   ├── components/                # 按业务域分组
│   │   ├── asset-permission-gate.tsx      # 前台 asset 权限门控（无读码提示 / 只读提示条）
│   │   ├── frontend-route-guard.tsx       # 布局层路由访问门控（路径 → asset 读码）
│   │   ├── chat/                  # 会话详情主视图、消息气泡、输入框、思考块、计划/工具/交付卡片、tool-use/
│   │   ├── sessions/              # 左栏、会话列表、重命名/删除/分叉对话框
│   │   ├── projects/  tasks/  knowledge/  library/  memory/  skills/  bots/  automation/
│   │   ├── services/  admin/  organization/  settings/
│   │   ├── preview/               # 文件预览（PDF/文档/表格）
│   │   ├── vnc/                   # 远程桌面
│   │   ├── markdown/              # 统一 Markdown 渲染
│   │   ├── toggles/               # 主题/语言/动效偏好控件
│   │   └── ui/                    # Radix/shadcn 基础组件
│   │
│   ├── lib/
│   │   ├── api/                   # API 客户端（fetch 封装、认证、SSE、类型）
│   │   ├── session/               # SSE 归一化、时间线、等待/完成/交付派生
│   │   ├── access/                # 前台路由 → asset 读码规则表与访问判定
│   │   ├── chat/  files/  local/  bots/  labels/  ui/  config/  identity/  utils/
│   │   └── ...
│   │
│   ├── i18n/                      # 双语字典、翻译/格式化、I18nProvider 与语言解析
│   ├── hooks/                     # use-sessions / use-session-detail / use-task-ledger / use-ui-features / use-asset-permission 等
│   ├── providers/                 # auth / sessions / projects / theme / motion / app-settings
│   ├── config/app.config.ts       # 推荐问题、SSO 路由等静态配置
│   └── types/                     # noVNC 与 Web API 类型补充
│
├── public/                        # 静态资源
├── scripts/check-i18n.mjs         # 中文残留扫描脚本（pnpm lint:i18n）
├── next.config.ts                 # standalone 输出、dev 来源放行、Turbopack dev 缓存关闭
├── eslint.config.mjs              # ESLint 9 配置
├── postcss.config.mjs             # Tailwind 4 PostCSS 配置
├── vitest.config.ts               # 单元测试配置（jsdom）
├── ecosystem.config.cjs           # PM2 启动模板（非容器部署）
├── Dockerfile                     # 三阶段构建（deps → builder → runner）
├── .env.local.example             # 本地开发环境变量模板
├── pnpm-workspace.yaml
└── package.json
```

**前端 API 客户端模块**（`src/lib/api/`）: `fetch.ts`（请求封装/Token/SSE）、`auth.ts`、`session.ts`、`session-queue.ts`、`file.ts`、`drive.ts`、`config.ts`、`models.ts`、`features.ts`、`admin.ts`、`organization.ts`、`bots.ts`、`knowledge.ts`、`memory.ts`、`project.ts`、`skill-center.ts`、`system-settings.ts`、`task.ts`、`task-ledger.ts`、`user-services.ts`、`user-settings.ts`、`types.ts`。

---

## 四、桌面端结构（desktop/）

```
desktop/
├── app/                       # Electron 壳
│   ├── main.js                # 主进程：窗口/托盘/菜单/登录态捕获/sidecar 生命周期/版本检查
│   ├── tests/                 # node:test 单元测试（认证决策 / 模式 / 菜单 / 帧编码等）
│   ├── auth_flow.js           # 认证纯决策层（JWT 预检、刷新节流、失效分类）
│   ├── mode_state.js          # 权限模式 auto/confirm/readonly
│   ├── menus.js               # 菜单/标题条/托盘模板
│   ├── frame_codec.js         # sidecar stdin 帧编码（非 ASCII 转义）
│   ├── version_cache.js       # 升级后缓存清理判定
│   ├── app-info.js            # 应用名称单一事实源
│   ├── preload.js             # 连接器面板桥接
│   ├── web-preload.js         # Web 主窗桥接
│   ├── renderer/              # 连接器面板与自绘标题条
│   ├── build-config.json      # 构建期注入的服务地址
│   └── package.json           # Electron / electron-builder 配置
└── connector/                 # Python 本地节点
    ├── app_node.py            # WSS 客户端 + 安全三检 + 命令执行 + JSON-lines 控制协议
    ├── app_index.py           # 本地文件索引（@app-index build/search/status）
    ├── build_runtime.py       # 组装 Windows 内嵌 Python 运行时
    ├── app_node.spec          # PyInstaller 打包配置
    ├── dist/                  # 打包产物 app_node(.exe)
    └── runtime/               # 内嵌 Python 与 manifest（Windows）
```

---

## 五、容器与编排结构（docker/）

```
docker/
├── docker-compose.yml          # 基础编排：PostgreSQL / Redis / PgBouncer / MinIO / API / api-migrate / Nginx / Sandbox / SearXNG
├── docker-compose.prod.yml     # 生产覆盖：UI 容器、HTTPS、资源限制、日志轮转、Redis 密码
├── docker-stack.yml            # Docker Swarm 多宿主编排
├── build.sh / build.ps1        # 镜像构建脚本（Windows 使用 build.ps1）
├── nginx/
│   ├── nginx.conf              # 连接数、gzip、限流、真实 IP、WebSocket map、上传 500m
│   ├── conf.d/default.conf     # 开发 HTTP 站点
│   ├── conf.d/prod-http.conf   # 生产内网 HTTP（80 直服）
│   ├── conf.d/prod-ssl.conf    # 生产 HTTPS（80→301 + 443）
│   └── ssl/                    # 证书目录（fullchain.pem / privkey.pem）
├── pgbouncer/
│   ├── Dockerfile              # 非 root 运行
│   ├── entrypoint.sh           # 由环境变量生成 userlist.txt 与 pgbouncer.ini
│   └── pgbouncer.ini.tmpl      # transaction 池模式模板
├── searxng/settings.yml        # SearXNG 引擎配置（profile 启用时挂载）
├── minio/
│   ├── init-bucket.sh          # 幂等创建私有桶并关闭匿名访问
│   └── certs/                  # 可选 TLS 证书目录
├── monitoring/                 # Prometheus + Grafana + node-exporter（独立启动）
│   ├── docker-compose.monitoring.yml
│   ├── prometheus.yml
│   ├── alerts.yml
│   └── grafana/                # 数据源与大盘 provisioning
├── sandbox/                    # Agent 执行沙箱镜像
│   ├── app/                    #   FastAPI（文件 / Shell / Python 内核 / Supervisor API）
│   ├── scripts/
│   ├── supervisord.conf        #   Chrome / VNC / API / callback_agent 进程管理
│   ├── requirements.txt        #   pandas/numpy/matplotlib/opencv 等
│   ├── Dockerfile.base / Dockerfile.runtime / Dockerfile  # 三层构建
│   └── callback_agent.py
└── README.md
```

**沙箱服务进程**（supervisord 管理）：FastAPI（8080）、Xvfb、x11vnc + websockify（5900/5901）、Chromium（9222）、callback_agent（异步任务完成回调）。

---

## 六、多模态 MCP 结构（mcp-multimodal/）

```
mcp-multimodal/
├── mcp_multimodal/
│   ├── app.py                     # 应用工厂：FastMCP、工具注册、/health、鉴权中间件
│   ├── server.py                  # 进程入口（uvicorn）
│   ├── config.py                  # 配置模型与 YAML / 环境变量加载
│   ├── core/                      # 异常、请求级 API Key 上下文、统一工具错误响应
│   ├── infrastructure/            # HTTP 客户端、BigModel API、URL 文件来源、Playwright 截图
│   └── tools/                     # 8 个 MCP 工具、base.py 公共依赖与注册表
├── tests/
├── config.yaml
├── docker-compose.yml             # 独立编排（接入 web-app-network）
├── deploy.ps1
├── Dockerfile
├── pyproject.toml
├── run.sh
└── readme.md
```

---

## 七、脚本与规格

### 7.1 根目录脚本

| 文件 | 作用 |
|---|---|
| `deploy.sh` | Linux 一键部署（`production` 默认 / `development`） |
| `deploy.ps1` | Windows 一键部署（`-Environment development|production`、`-Swarm`） |
| `build-exe.ps1` | Windows 桌面端打包 |
| `build-linux.sh` | Linux 桌面端打包 |
| `docker/build.sh` / `build.ps1` | 按服务构建镜像并重建容器 |

### 7.2 运维脚本（scripts/）

| 脚本 | 作用 |
|---|---|
| `cleanup-sandbox.sh` / `.ps1` | 清理残留沙箱容器 |
| `install-cleanup-task.sh` / `.ps1` | 安装定时清理任务 |
| `dc.sh` / `dc.ps1` | docker compose 快捷封装 |
| `swarm-init.sh` / `.ps1` | Swarm 集群初始化引导 |

### 7.3 规格目录（.specs/）

| 文件/目录 | 作用 |
|---|---|
| `CONSTITUTION.md` | 全栈开发硬约束（优先级最高） |
| `README.md` | Spec Coding 工作流与变更分级（L0–L3） |
| `APPLICATION_LAYOUT.md` / `INFRASTRUCTURE_LAYOUT.md` | 分层与目录布局约定 |
| `FRONTEND_GUIDE.md` | 前端细则与权限矩阵 |
| `ASSESSMENT.md` | Spec Coding 适配度评估 |
| `features/YYYYMM-<slug>/` | 每个 L2+ 变更的 spec.md / tasks.md |
| `templates/` | spec / tasks / checklist 模板 |

---

## 八、命名约定

### 8.1 后端（Python）

- **模块/文件**: `snake_case.py`；聚合包用 `__init__.py` + `README.md`
- **类**: `PascalCase`（如 `ReActAgent`、`PlannerReActFlow`、`AgentTaskRunner`）
- **私有/内部**: 前缀 `_`（如 `_session_common.py`）
- **常量**: `UPPER_SNAKE_CASE`（如 `TOOL_PACKS`、`MAX_ITERATIONS`）
- **端口/适配器**: 端口在 `domain/ports/`，实现在 `infrastructure/external/<能力>/`，装配在 `bootstrap/wiring/`
- **提示词片段**: 统一放在 `domain/agents/prompts/fragments/`，按主题拆分文件

### 8.2 前端（TypeScript/React）

- **组件文件**: `kebab-case.tsx`（如 `session-detail-view.tsx`）
- **组件名**: `PascalCase`（如 `SessionDetailView`）
- **Hook**: `use-kebab-case.ts`，导出 `useCamelCase`
- **API 模块**: 按资源分文件（`auth.ts` / `session.ts` / `knowledge.ts`）
- **测试**: 同名 `.test.ts` / `.test.tsx`，与源码同目录
- **样式**: Tailwind 工具类优先，主题色走 CSS 变量

### 8.3 测试

- 单元测试: `test_<module>.py`
- 架构守护: `tests/app/test_architecture_boundaries.py`（反向依赖/旧路径只减不增）
- 前端: `*.test.ts` / `*.test.tsx`（Vitest）

---

## 九、README 同步约定

- 每个包目录必须有 `README.md`（仅有 `__init__.py` 的聚合包也要说明职责与子包）。
- 新增、重命名或删除文件后，同步更新所在目录 README 的目录结构与模块表。
- 调整职责、依赖方向或对外入口后，改写 README 对应段落并删除过期描述。
- README 与代码不一致视为未完成（详见 `.specs/CONSTITUTION.md` C11）。

---

## 十、相关文档

| 文档 | 角色 | 内容 |
|---|---|---|
| [01-architecture-overview.md](./01-architecture-overview.md) | 架构师 | 架构总览 |
| [02-backend-development.md](./02-backend-development.md) | Python 工程师 | 后端开发指南 |
| [03-frontend-development.md](./03-frontend-development.md) | 前端工程师 | 前端开发指南 |
| [04-deployment-operations.md](./04-deployment-operations.md) | 运维工程师 | 部署运维指南 |
| [05-local-debugging.md](./05-local-debugging.md) | 全角色 | 本地调试指南 |
| [07-permission-framework.md](./07-permission-framework.md) | 全角色 | 权限框架指南 |
