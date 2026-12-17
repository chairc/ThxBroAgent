# ThxBro 通用智能体 — 架构总览

> **文档角色**: 架构师
> **适用读者**: 技术负责人、架构师、高级开发工程师
> **版本**: 2.1.0 | **更新日期**: 2026-12-17

---

## 一、系统定位

ThxBro 是一个**可私有部署的通用 AI Agent 系统**，定位为"AI 员工"：用户用自然语言描述目标，系统自主规划、调用工具、在隔离环境中执行并交付结果。

核心能力：

- **自主任务规划与执行**：Planner 拆解任务 + ReAct 工具循环，支持计划更新与交付验收
- **沙箱隔离执行**：云端 Docker 沙箱（预热池 + 空闲休眠）或用户本机节点（桌面连接器）
- **MCP / A2A 生态**：连接外部工具与远端 Agent
- **知识与记忆**：知识库检索（FTS + 可选向量）、用户长期记忆、项目级记忆
- **技能中心**：技能以数据库为事实源，支持版本、安装、收藏、上传与对话提炼
- **业务扩展**：Bot 平台、定时任务/自动化、任务账本、项目管理、管理端
- **多模态**：图像理解、OCR、语音、视频、绘图（独立 MCP 服务）
- **企业接入**：OIDC 单点登录（SSO）+ JWT、RBAC 双作用域（平台/组织）、授权审计与组织控制台
- **桌面端**：Electron Web 主窗 + 本地节点 sidecar，在用户本机受控执行

---

## 二、整体架构

```
┌──────────────────────────────────────────────────────────────────────────┐
│                          用户浏览器 / 桌面端                              │
│  Web: Next.js 16 + React 19 + SSE        Desktop: Electron + 本地节点     │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ HTTP / SSE / WebSocket
┌───────────────────────────────┴──────────────────────────────────────────┐
│                         Nginx 网关（token + IP 一致性哈希）                │
│                  SSE 会话粘性 · WebSocket · 限流 · 500m 上传              │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │
┌───────────────────────────────┴──────────────────────────────────────────┐
│                    API 服务（FastAPI，3 副本 × 2 worker）                  │
│                                                                          │
│  bootstrap 组合根（wiring / lifecycle）                                   │
│  ┌──────────┐  ┌────────────┐  ┌──────────┐  ┌───────────────────────┐   │
│  │ 接口层    │→│ 应用层      │→│ 领域层    │←│ 基础设施层             │   │
│  │interfaces│  │application │  │ domain   │  │ infrastructure        │   │
│  └──────────┘  └────────────┘  └──────────┘  └───────────────────────┘   │
│  REST/SSE/WS     用例编排        Agent/Flow/Tool    DB/Redis/LLM/沙箱     │
│  Schema/中间件   17 个业务域      端口/仓储抽象      搜索/存储/连接器       │
└───┬──────────┬──────────┬──────────┬──────────┬──────────┬──────────────┘
    │          │          │          │          │          │
┌───┴────┐ ┌───┴────┐ ┌───┴────┐ ┌───┴────┐ ┌───┴────┐ ┌───┴──────────┐
│Postgres│ │PgBouncer│ │ Redis  │ │ MinIO  │ │Sandbox │ │ SearXNG      │
│pgvector│ │ 连接池   │ │缓存/队列│ │对象存储 │ │执行环境 │ │ 搜索引擎      │
└────────┘ └────────┘ └────────┘ └────────┘ └────────┘ └──────────────┘
                                              │
                                     ┌────────┴────────┐
                                     │ mcp-multimodal  │
                                     │ 视觉/OCR/语音等  │
                                     └─────────────────┘
```

桌面端额外链路：Electron 主进程拉起 `app_node` sidecar，经出站 WSS 连接 `/api/connector/ws`，由云端 Agent 下发受控命令（目录白名单 + 审批 + 只读模式）。

---

## 三、分层架构

### 3.1 分层职责

| 层 | 职责 | 关键目录 |
|---|---|---|
| **组合根 (Bootstrap)** | 对象构造、依赖装配、进程生命周期 | `api/app/bootstrap/` |
| **接口层 (Interfaces)** | HTTP/SSE/WS 路由、DTO、中间件、异常映射 | `api/app/interfaces/` |
| **应用层 (Application)** | 用例编排、事务边界、跨域协作 | `api/app/application/` |
| **领域层 (Domain)** | 业务模型、规则、Agent/Flow/Tool、端口与仓储接口 | `api/app/domain/` |
| **基础设施层 (Infrastructure)** | 数据库、缓存、存储、LLM、沙箱、搜索等适配器 | `api/app/infrastructure/` |

**依赖方向**：`interfaces → application → domain ← infrastructure`。领域层不得依赖 FastAPI/SQLAlchemy/具体 Redis 客户端；组合根 `bootstrap/wiring` 负责把实现注入到端口。存量反向依赖由 `tests/app/test_architecture_boundaries.py` 冻结管理，只允许减少。

### 3.2 业务域地图

| 业务域 | 应用层 | 领域层 | 接口层 |
|---|---|---|---|
| 会话 / 聊天 | `application/sessions`、`agents` | `domain/sessions`、`agents` | `interfaces/http/sessions` |
| 文件 / 对象存储 | `application/files` | `domain/files`、`ports/storage` | `interfaces/http/files` |
| 资料库（文件库） | `application/drive` | `domain/drive` | `interfaces/http/drive` |
| 身份 / SSO / 组织与 RBAC | `application/identity`、`organization` | `domain/identity`、`subscription`、`admin` | `interfaces/http/identity`、`organization`、`admin` |
| 技能中心 | `application/skills` | `domain/skills` | `interfaces/http/skills`、`admin` |
| 知识库 | `application/knowledge` | `domain/knowledge` | `interfaces/http/knowledge` |
| 用户记忆 | `application/memory` | `domain/memory` | `interfaces/http/memory` |
| 项目管理 | `application/projects` | `domain/projects` | `interfaces/http/projects` |
| 定时任务 / 自动化 | `application/automation` | `domain/automation` | `interfaces/http/automation` |
| Bot 平台 | `application/bots` | `domain/bots` | `interfaces/http/bots` |
| A2A 入站 | `application/a2a` | `domain/a2a` | `interfaces/http/a2a` |
| 管理端 | `application/admin` | `domain/admin`、`app_config` | `interfaces/http/admin`、`app_config` |
| 桌面端版本 | — | `domain/desktop_release` | `interfaces/http/desktop_release` |
| 本地节点 | — | `ports/runtime`、`ports/sandbox` | `interfaces/http/connectors` |
| 用户服务配置 | `application/user_services` | — | `interfaces/http/user_services` |
| 状态 / 配置 | `application/status`、`app_config` | `domain/status`、`app_config` | `interfaces/http/status`、`app_config` |

---

## 四、Agent 执行模型

### 4.1 入口分流

```
用户消息
   │
   ├── 简单问答 / 轻量意图 ──→ DirectReplyRunner（不创建沙箱任务，快速直答）
   │
   └── 任务型请求
           │
           ▼
   AgentTaskRunner（单任务运行时）
           │  会话锁 → 沙箱准备 → Skills/MCP/A2A/知识/记忆装配
           ▼
   PlannerReActFlow（状态机）
           │
   ┌───────┼───────────────┬──────────────────┐
   ▼       ▼               ▼                  ▼
Planner   ReAct           计划更新          Summarize
规划      工具循环         按进展修订         交付总结
```

### 4.2 三层 Agent

| 组件 | 位置 | 职责 |
|---|---|---|
| `PlannerAgent` | `domain/agents/orchestration/planner_agent.py` | 把需求拆成步骤，产出计划并支持更新 |
| `ReActAgent` | `domain/agents/orchestration/react_agent.py` | 按步骤循环"思考 → 工具调用 → 观察"，直至完成 |
| `Summarize` | `PlannerReActFlow` 收尾 | 生成交付摘要、汇总附件与交付凭据 |
| `PlannerReActFlow` | `domain/agents/orchestration/planner_react_flow.py` | 规划 → 执行 → 更新计划 → 总结的状态机 |
| `AgentTaskRunner` | `domain/agents/runtime/agent_task_runner.py` | 沙箱准备、工具装配、事件产出、交付物扫描 |
| `BaseAgent` | `domain/agents/core/agent_base.py` | 上下文压缩、工具解析、流式输出、并行工具执行 |

### 4.3 执行保障

- **会话锁**：Redis 分布式锁优先，进程内 `asyncio.Lock` 兜底，拒绝同会话并发。
- **任务队列**：任务输入/输出基于 Redis Stream，支持多 Worker、跨副本恢复与取消。
- **看门狗**：长时间无事件终止（默认 300 秒，`TASK_NO_EVENT_TIMEOUT_SECONDS`）；`watchdog_intervention_mode=observe|enforce`。
- **异步工具**：`async_tool_enabled=true` 时，长任务走"会话挂起（ASYNC_WAITING）→ 沙箱回调跨副本唤醒"。
- **完成核对**：`delivery_verification_enabled` 与 `COMPLETION_GATE_MODE=off|warn`，未达判据回退修复。
- **Worker 委派**：`worker_max_concurrency>0` 时注入 `worker` 工具包，Coordinator 可并行派发子任务。
- **排队执行**：`QUEUED_EXECUTION_ENABLED` 控制同会话排队；关闭时仍返回 `SESSION_BUSY`。

---

## 五、工具系统

### 5.1 工具包（Tool Packs）

工具继承 `BaseTool`，通过 `@tool` 声明 OpenAI Function Calling Schema；`BaseTool.invoke()` 统一处理参数过滤、必填校验与 `ToolResult` 返回。工具包注册表在 `domain/agents/tools/pack_registry.py`。

| 工具包 | 环境 | 效果等级 | 说明 |
|---|---|---|---|
| `file` | cloud | write | 沙箱工作区文件读写/检索/查看 |
| `shell` | cloud | dangerous | 云端沙箱命令执行（含异步任务/后台进程） |
| `browser` | cloud | read | 浏览器浏览/交互/截图/网络请求 |
| `search` | cloud | read | 原生 WebSearch 检索（缓存/预算受控） |
| `message` | both | read | 向用户提问与主动通知 |
| `mcp` | both | write | MCP 外部工具族（运行时发现清单） |
| `a2a` | both | write | 远端 Agent 调用/能力卡片/并行委派 |
| `skill` | both | read | 技能列表/匹配/指南查看 |
| `task_callback` | cloud | read | `task_wait` 异步等待/取消 |
| `knowledge` | cloud | read | 知识库检索（有启用库时注入） |
| `session_recall` | cloud | read | 本人历史会话语义检索 |
| `drive` | both | write | 文件库列表/检索/读取/新建/修改（修改需用户会话级授权） |
| `local_shell` | local | dangerous | 本机命令/文件/应用打开（桌面连接器在线时注入） |
| `user_memory` | both | write | 长期记忆保存与检索 |
| `skill_authoring` | both | write | 个人技能保存与指南管理 |
| `worker` | cloud | write | Coordinator-Worker 子任务并行委派 |
| `result_recall` | cloud | read | 超长工具结果句柄化召回 |

### 5.2 工具治理

- **效果分级**：`read` / `write` / `dangerous`，由 `classify_tool_effect` 统一核定。
- **审批模式**：`tool_approval_mode=off|observe|enforce`；`enforce` 下命中白名单的工具逐次请求用户批准。
- **并行执行**：无状态工具并行（`max_concurrency` 默认 5），有状态工具串行；`shell_execute` 按 `session_id` 参数级隔离。
- **预算与去重**：工具调用预算、幂等工具去重、工具结果缓存。
- **加载模式**：`tool_loading` 支持 `full` / 分组按需装配（`tool_filter_enabled`）。

---

## 六、执行面：云端沙箱与本机节点

### 6.1 云端沙箱

- **镜像**：`docker/sandbox/`，Ubuntu 22.04 + Python 3.10 + Node.js + Chromium + LibreOffice + 中文字体 + VNC。
- **隔离**：独立文件系统/进程空间；资源限制（`SANDBOX_MEM_LIMIT`、`SANDBOX_CPU_QUOTA`、`SANDBOX_PIDS_LIMIT`）。
- **池化**：`SANDBOX_POOL_ENABLED`，`MIN_SIZE=5`、`MAX_SIZE=20`；空闲休眠（7200s）与销毁（14400s）。
- **调度**：`SANDBOX_SCHEDULER_MODE=standalone|swarm`；Swarm 模式跨宿主调度（`SANDBOX_SWARM_NETWORK`）。
- **生命周期**：`SANDBOX_TTL_MINUTES=60`；API 通过 Docker Socket 创建，启动时回收孤儿沙箱。

### 6.2 本机节点（桌面连接器）

- **链路**：Electron → `app_node`（sidecar）→ 出站 WSS `/api/connector/ws`。
- **安全**：目录白名单、命令审批（auto/confirm/readonly）、高危命令黑名单、只读能力白名单、审批超时默认拒绝。
- **交付分流**：web 会话用 `local_upload_file`（对象存储 + 会话文件）；desktop 会话用 `local_open_file`（本机直接打开）。

---

## 七、数据与事件流

### 7.1 核心对话链路

```
POST /api/sessions/{id}/chat (SSE)
  → 会话归属校验 → Last-Event-ID 断连补发
  → AgentService.chat：会话锁 → 更新消息 → 创建/复用任务
  → AgentTaskRunner：沙箱准备 → Skills/MCP/A2A 初始化
  → PlannerReActFlow：Planner → ReAct → Summarize
  → 领域事件 → EventMapper → SSE → 前端时间线
```

### 7.2 SSE 事件类型

| 事件 | 关键字段 | 说明 |
|---|---|---|
| `message` | `role`、`message`、`is_streaming`、`is_final`、`is_thinking`、`is_ask` | 流式消息/思考/提问；群聊含 Bot 身份字段 |
| `title` | `title` | 会话标题 |
| `plan` | `steps[]` | 任务计划 |
| `step` | `id`、`status`、`description`、`progress` | 步骤状态 |
| `tool` | `tool_call_id`、`name`、`function`、`status`、`args`、`content`、`success` | 工具调用 |
| `wait` | `async_handles[]` | 等待用户输入或异步任务回流 |
| `done` | — | 流结束 |
| `error` | `error`、`error_code`、`retryable`、`hint`、`actions` | 错误（失败卡片字段可选） |
| `file` | `file`、`status` | 文件同步状态 |
| `skill` / `skill_suggestion` | 技能信息 | 技能使用/提炼建议 |
| `queued` | 排队位次 | 同会话排队 |

SSE 连接保活由 `EventSourceResponse(ping=15)` 的 comment 帧处理；长等待另有软警告消息事件。

### 7.3 数据存储

| 存储 | 用途 |
|---|---|
| PostgreSQL（pgvector） | 用户、会话、消息、事件、文件、技能、知识库、记忆、自动化、Bot、A2A、配置 |
| Redis | 缓存、分布式锁/信号量、会话提示词缓存、Stream 任务队列、Pub/Sub、指标快照 |
| MinIO / COS / OSS | 对象存储（默认 MinIO，私有桶 + 预签名） |
| 沙箱文件系统 | Agent 执行产物，按需同步到对象存储 |

---

## 八、服务拓扑

### 8.1 开发环境

| 服务 | 部署形态 | 宿主端口 | 说明 |
|---|---|---|---|
| `nginx` | Docker | `${API_PORT:-8000}`（本地 `.env` 示例为 8001） | 统一入口 |
| `api` | Docker，默认 3 副本 × 2 worker | 仅容器网络 | FastAPI |
| `api-migrate` | Docker 一次性 | — | Alembic 迁移 + 技能入库 |
| `postgres` | Docker | `127.0.0.1:${POSTGRES_PORT:-5432}`（示例 5432） | pgvector/pgvector:pg15 |
| `pgbouncer` | Docker | 仅容器网络 | transaction 模式连接池 |
| `redis` | Docker | 仅容器网络 | 缓存/队列/锁 |
| `minio` | Docker | `127.0.0.1:9000/9001` | 对象存储 |
| `sandbox` | Docker 按需 | 动态 | 执行沙箱 |
| `searxng` | Docker profile | 按需 | 未启用时搜索降级 |
| `ui` | 本地 `pnpm dev` | 3000（`package.json`） | Next.js 开发服务器 |

### 8.2 生产环境

| 服务 | 部署形态 | 宿主端口 | 说明 |
|---|---|---|---|
| `nginx` | Docker | 80 / 443 / 8000 / 3000 | 统一入口，SSE/WebSocket |
| `api` | Docker，3 副本 × 2 worker | 仅容器网络 | `restart: always` |
| `ui` | Docker（Next standalone） | 经 Nginx | `NEXT_PUBLIC_API_BASE_URL=/api` |
| `postgres` / `pgbouncer` / `redis` / `minio` | Docker | Postgres 仅本机；MinIO 本机 9000/9001 | 数据与存储 |
| `sandbox` | Docker 按需 | 动态 | 预热池 + 休眠 |
| `prometheus` / `grafana` / `node-exporter` | 独立监控栈 | Grafana `127.0.0.1:3001` | 可观测性 |

---

## 九、关键架构决策

### 9.1 LLM 档位（数据库模型目录）

模型配置统一存储在数据库 `llm_models` 表，管理入口为「系统管理 → 模型供应商」，左侧栏分为：问题分类模型、问答官方模型、问答个人模型、用量统计。

| 档位 | 解析方式 | 用途与特点 |
|---|---|---|
| 问答主模型 | 官方模型中 `is_default=true` 的非角色记录；否则取首个启用的非角色官方模型 | ReAct 主执行；思考模式与推理强度由模型 `params` 配置 |
| 问答备选模型 | 其他启用的官方模型与用户个人模型 | 聊天选择器可选 |
| 问题分类模型 | 官方模型 `params.derived_role="fast"` | 意图/任务分类、检索重排；保存时固定 `thinking_mode=disabled`、`reasoning_effort=low` |
| 规划模型 | 官方模型 `params.derived_role="planner"` | 未配置时规划阶段回退主模型 |
| 视觉兜底模型 | 官方模型 `params.derived_role="vision"` | 未配置时按主模型视觉能力派生轻量兜底 |

- 问题分类模型未配置时，后端自动用主模型派生关闭思考 + low 的轻量实例，保证分类低时延。
- 角色记录（fast/planner/vision）不参与问答默认模型，也不会出现在问答模型列表与聊天选择器。
- 模型 API Key 只写入 `llm_models`（仓储层加密），不再从 `.env` 或 `config.yaml` 注入。

### 9.2 提示词分层

```
system.py（系统提示词）
  └── 公共约束 + 品牌/创建方（来自配置）
planner.py（规划提示词）
react.py（执行提示词）
fragments/（可复用片段）
  ├── attachments.py   ├── automation.py   ├── data_tools.py
  ├── delivery.py      ├── execution.py    ├── skills.py
  └── watchdog.py
```

规划器不加载执行期扩展片段，降低每次规划 token。

### 9.3 配置分层

| 优先级 | 来源 | 内容 |
|---|---|---|
| 最高 | 环境变量 / `.env` | 数据库、Redis、OSS、SSO、JWT、沙箱、端口、品牌等 |
| 高 | 管理端系统设置（DB） | 品牌、导航、部分运行时覆盖 |
| 中 | `config.yaml` | Agent、搜索、工具、记忆、自动化（模型目录与 MCP/A2A 服务在 DB） |
| 低 | 代码默认值 | `app/core/config.py` |

敏感项分层：模型 API Key 仅在管理端录入并加密落库；OIDC Secret、数据库/Redis/对象存储凭据等部署密钥经环境变量注入，不写入 `config.yaml`。

### 9.4 功能开关纪律

新能力默认关闭（`api/app/core/features.py`，环境变量控制），关闭态必须与改动前逐项一致；只读投影 / 展示类缺省开启：

- Bot 注册表：`BOT_REGISTRY_MODE=off|shadow|on`；Bot 运行时：`BOT_RUNTIME_MODE=off|on`；A2A 入站：`A2A_INBOUND_MODE=off|on`
- 只读投影类默认开启：`TASK_LEDGER_ENABLED`、`DELIVERY_EVIDENCE_ENABLED`、`SESSION_ORIGIN_LABELS_ENABLED`、`TASK_LEDGER_WORKER_VIEW_ENABLED` 等
- 默认开启的展示/能力开关：`LIBRARY_ENABLED`、`LIBRARY_QUOTA_ENFORCE_ENABLED`、`LIBRARY_AGENT_TOOLS_ENABLED`、`SUBSCRIPTION_PLAN_ENABLED`、`MODEL_CHAT_SELECTOR_ENABLED`、`I18N_MODE`、`REPLY_LANGUAGE_MODE`（可显式 `off` 回退）；`ORGANIZATION_CONSOLE_ENABLED`、`LIBRARY_SHARE_LINK_ENABLED` 默认关闭
- 执行 / 并发 / 写入类默认关闭：如 `QUEUED_EXECUTION_ENABLED`、`PARALLEL_DISPATCH_ENABLED`、`SESSION_LOCK_HARDENED`、`ASK_USER_OPTIONS_ENABLED`
- 接口 RBAC：`PERMISSION_ENFORCE_MODE` 缺省 `on`（`shadow` 仅记录 would-deny，`off` 已退役且非法值 fail-closed）；`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY` 默认关闭

前端通过 `GET /api/app-config/features` 拉取开关快照，请求失败时静默回落默认值。

### 9.5 多副本一致性

- 会话锁、任务队列、幂等去重、分布式信号量均基于 Redis。
- 事件持久化支持 `Last-Event-ID` 补发；跨副本任务恢复依赖 Redis Stream。
- 定时任务以 DB 为唯一事实源，启动时 reconcile；执行时 DB 原子认领 + 租约。

---

## 十、安全性设计

| 层面 | 措施 |
|---|---|
| 认证 | OIDC SSO + JWT（access/refresh）；全局 `AuthMiddleware`，白名单仅登录/存活探针/回调/Webhook/A2A 入站等 |
| 授权 | RBAC + 双作用域（platform / organization）：管理端接口由路由策略 `ROUTE_POLICIES` 统一按动作码 + 作用域 + 成员关系判定，`SUPER_ADMIN_ONLY_ROUTES` 保留不可委派能力；页面码 `page.admin.*` / `page.organization.*` 仅控入口；前台业务页按 `asset.*` 读写码三态门控（仅 UI 门控，不替代接口归属/ACL 校验）；授权变更写 append-only 审计并递增 `authz_version`，可选版本化 Redis 快照缓存 |
| 凭证 | 数据库凭证加密（`credential_cipher`）；模型 API Key 加密存储于 `llm_models`，仅管理端写入且响应只回提示串；OIDC / DB / OSS 等部署密钥经环境变量注入；前端 refresh token 由桌面端 `safeStorage` 加密 |
| 沙箱 | 独立容器、资源配额、可选 API Token、网络隔离 |
| 本机节点 | 目录白名单、命令审批、高危命令拦截、只读模式、审批超时默认拒绝 |
| 数据 | 统一响应体、DB Unicode NULL 过滤、事件持久化瘦身（>32KB 存根） |
| 网关 | Nginx 限流、认证接口独立限流、指标端点仅内网、HTTPS 模式、安全响应头 |
| 生产校验 | `ENV=production` 时校验默认密钥、CORS 通配、OIDC 完整性，失败拒绝启动 |

---

## 十一、扩展性设计

- **新增 HTTP 接口**：`interfaces/schemas/<域>` → `interfaces/http/<域>` → `router.py` 注册 → 需要时在 `bootstrap/wiring/<域>.py` 增加依赖。
- **新增业务用例**：`application/<域>/` 新建服务，通过领域端口调用基础设施。
- **新增外部能力**：`domain/ports/` 定义端口 → `infrastructure/external/<能力>/` 实现 → `bootstrap/wiring/` 装配。
- **新增 ORM 表/字段**：`infrastructure/persistence/<域>/models/` → Alembic 迁移 → 仓储实现。
- **新增 Agent 工具**：`domain/agents/tools/` 继承 `BaseTool` + `@tool` → 在 `pack_registry.py` 注册工具包。
- **新增 SSE 事件**：`domain/sessions/models/event.py` 定义事件 → `interfaces/schemas/sessions/event.py` 增加映射 → 前端 `session-events.ts` 处理。
- **新增 MCP/A2A 服务**：管理端「服务配置」（DB，`config.yaml` 仅保留兼容占位）配置全局服务，运行时自动发现；用户可在 `/api/user-services` 自助配置个人服务。

---

## 十二、相关文档

| 文档 | 角色 | 内容 |
|---|---|---|
| [02-backend-development.md](./02-backend-development.md) | Python 工程师 | 后端开发指南 |
| [03-frontend-development.md](./03-frontend-development.md) | 前端工程师 | 前端开发指南 |
| [04-deployment-operations.md](./04-deployment-operations.md) | 运维工程师 | 部署运维指南 |
| [05-local-debugging.md](./05-local-debugging.md) | 全角色 | 本地调试指南 |
| [06-project-structure.md](./06-project-structure.md) | 全角色 | 项目结构参考 |
| [07-permission-framework.md](./07-permission-framework.md) | 架构/后端/前端 | 权限框架：RBAC 双作用域、路由策略、审计与前端门控 |
| [部署配置指南](../部署配置指南.md) | 运维/架构 | 部署与配置单一事实源 |
