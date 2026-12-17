# app 目录说明（FastAPI 后端应用主体）

本目录是项目的后端应用核心，包含 HTTP/SSE/WebSocket 接口、Agent 任务编排、领域逻辑、数据库与外部服务适配。整体采用分层架构（Clean Architecture / DDD 风格），并在每一层内部**按业务域归类**（会话、Agent、Bot、技能、知识库、自动化、身份、管理与文件），把"接口协议、业务用例、领域规则、基础设施实现"分开。

> 相邻目录：`api/alembic/`（数据库迁移）、`api/skills/`（技能知识包回退源）、`api/scripts/`（运维脚本）、`api/tests/`（单元测试）、`api/config/`（实验配置）。配置唯一入口为 `app/core/config.py`，`api/core/` 已清空。

---

## 1. 分层与业务域结构

```
┌──────────────────────────────────────────────────────────────┐
│ bootstrap   组合根：依赖装配（wiring）与进程生命周期（lifecycle）│
├──────────────────────────────────────────────────────────────┤
│ interfaces  接口层：HTTP 路由 / SSE / Schema / 中间件 / 错误映射│
├──────────────────────────────────────────────────────────────┤
│ application 应用层：用例编排（按业务域分目录）                  │
├──────────────────────────────────────────────────────────────┤
│ domain      领域层：业务模型、规则、Agent/Flow/Tool、端口与仓储  │
├──────────────────────────────────────────────────────────────┤
│ infrastructure 基础设施层：DB/Redis/COS/LLM/沙箱/搜索等适配器   │
└──────────────────────────────────────────────────────────────┘
```

依赖方向只能是 `interfaces → application → domain ← infrastructure`，组合根 `bootstrap` 负责把具体实现注入到端口上。领域层不得依赖 FastAPI/SQLAlchemy/具体 Redis 客户端；存量反向依赖由 `tests/app/test_architecture_boundaries.py` 的冻结清单管理，只允许减少、不允许新增。

```text
app/
├── main.py                     # 应用实例、中间件、路由注册、指标端点
├── bootstrap/                  # 组合根：只做对象构造与生命周期，不含业务规则
│   ├── lifecycle.py            # 启动/关闭编排（原 main.lifespan）
│   └── wiring/                 # 按业务域拆分的依赖工厂（单例语义不变）
│       ├── config.py  skills.py  status.py  files.py  sessions.py
│       ├── identity.py  admin.py  organization.py  projects.py  knowledge.py  memory.py
│       ├── user_services.py  bots.py  a2a.py  agents.py  queue.py  drive.py
│       ├── models.py  runtime.py
│       └── automation.py
├── core/                       # 进程配置、系统设置覆盖、功能开关、指标、安全、时间
├── interfaces/                 # 接口层：协议转换，不含业务规则
│   ├── http/                   # 路由（按业务域分目录）
│   │   ├── router.py           #   唯一路由聚合入口
│   │   ├── dependencies.py     #   请求级依赖（当前用户、请求语言与功能开关守卫）
│   │   └── <业务域>/           #   sessions/ automation/ admin/ bots/ a2a/ organization/ 等 20 个路由域
│   ├── schemas/<业务域>/       # 请求/响应 DTO、事件→SSE 映射（base.py 为统一响应包装）
│   ├── middleware/auth.py      # 全局 JWT 认证（与 CORS 一起在 main.py 注册）
│   └── errors/                 # 统一异常响应
├── application/<业务域>/       # 用例编排：sessions/ agents/ bots/ a2a/ skills/ memory/ …（17 域 + errors）
├── domain/                     # 领域层：模型、规则、Agent/Flow/Tool、端口与仓储抽象
│   ├── <业务域>/               #   models/（领域模型）+ repositories/（仓储端口）
│   ├── agents/                 #   Agent 体系：planner/react/flows/base/tools/prompts/retrieval
│   ├── ports/                  #   跨域能力端口（LLM、Sandbox、Search、UoW、缓存…）
│   └── observability/          #   指标采集与持久化
└── infrastructure/             # 基础设施层：领域端口的具体实现
    ├── persistence/<业务域>/   #   ORM 模型 + DB 仓储实现；base.py / uow.py
    ├── external/<能力>/        #   llm/ sandbox/ browser/ search/ file_storage/ email/ 等 13 类适配器
    ├── storage/                #   Redis/Postgres/COS、分布式锁、各类缓存
    ├── observability/          #   Prometheus 指标、轮询统计
    ├── connector/              #   桌面端本地节点桥
    ├── logging/                #   日志初始化（setup_logging）
    ├── security/               #   凭证加密（credential_cipher）
    └── db_sanitize.py          #   DB 敏感数据脱敏
```

**文件归属规则**

| 内容 | 位置 |
| --- | --- |
| HTTP/SSE/WS 路由与协议转换 | `interfaces/http/<业务域>/` |
| 请求/响应 DTO、事件→SSE 投影 | `interfaces/schemas/<业务域>/` |
| 单个用户/后台动作的用例编排 | `application/<业务域>/` |
| 业务状态、规则、策略、领域事件 | `domain/<业务域>/` |
| 仓储或外部能力的抽象 | `domain/<业务域>/repositories/`、`domain/ports/` |
| ORM 与仓储实现 | `infrastructure/persistence/<业务域>/` |
| Redis/LLM/浏览器/沙箱等具体实现 | `infrastructure/<能力>/` |
| 对象构造、依赖组装、进程生命周期 | `bootstrap/` |

业务域一览（按层实际存在）：

- `application/`：`sessions`、`agents`、`bots`、`a2a`、`skills`、`memory`、`knowledge`、`drive`、`automation`、`identity`、`admin`、`organization`、`files`、`projects`、`user_services`、`status`、`app_config`
- `domain/`：上述业务域对应的领域模型与规则，另有 `subscription`、`desktop_release`、`observability`、`experiments`
- `interfaces/http/`：另含 `connectors`、`sandbox`、`desktop_release`、`drive`、`organization`

---

## 2. 应用入口与生命周期

`main.py` 只做四件事：读取配置、创建 `FastAPI`、注册中间件与异常处理器、挂载路由与 `/api/metrics`。生命周期委托给 `bootstrap/lifecycle.py`。

`lifespan` 启动阶段依次完成（任一步失败仅降级，不阻断主流程）：

- 重新初始化日志 → 执行 `alembic upgrade head` → 再次初始化日志（恢复被 Alembic 覆盖的级别）
- 初始化 Postgres / Redis / COS 客户端
- MCP/A2A 配置种子化（DB 为运行时配置事实源）
- 加载系统设置覆盖层、初始化 Skills 提示词缓存
- 回收孤儿沙箱、初始化沙箱预热池、启动分布式 TTL 消费循环与泄漏对账
- 启动文件同步 Worker、定时任务调度器、MCP 事件订阅器、IAM Token 保活、僵尸会话恢复、排队派发、A2A 入站恢复

关闭阶段按相反顺序优雅退出，重点停止调度器、后台循环、沙箱池，并等待 Agent 任务收尾。

---

## 3. 请求处理链路

### 3.1 普通 HTTP 请求

```
客户端
  → CORS / AuthMiddleware（JWT 校验，注入 user_id）
  → 路由函数（interfaces/http/<业务域>/*_routes.py）
  → FastAPI Depends（bootstrap/wiring/<业务域>.py 提供工厂）
  → 应用服务（application/<业务域>/*_service.py）
  → 领域对象 / 仓储端口（domain/<业务域>/）
  → 基础设施实现（infrastructure/persistence、infrastructure/external）
  → Pydantic Schema 序列化 → 统一响应
```

- **依赖注入**集中在 `bootstrap/wiring/`：按域构建 LLM、沙箱、搜索、缓存、锁、UoW 工厂等；路由只声明 `Depends(...)`。进程级单例（AgentService、TaskScheduler、沙箱池等）的缓存与热重建语义保持不变。
- **请求级依赖**（`get_current_user`）位于 `interfaces/http/dependencies.py`；管理端授权由 `interfaces/http/authz/` 的路由策略统一判定（旧 `require_admin` / `require_super_admin` 守卫已移除）。
- **数据访问**使用 Unit of Work + Repository：`domain/ports/storage/uow.py` 定义接口，`infrastructure/persistence/uow.py` 实现。每次操作通过 `uow_factory()` 创建独立实例，避免并发请求共用 session 导致事务串扰。
- **配置来源**：`config.yaml` 保存 Agent/搜索/记忆/自动化/工具等运行时配置，可被 DB 系统设置覆盖；模型目录与 MCP/A2A 服务数据在数据库；`app/core/config.py` 负责进程级基础配置。

### 3.2 聊天 SSE 流（核心链路）

入口：`POST /api/sessions/{session_id}/chat`（`interfaces/http/sessions/chat_routes.py`）

1. 校验会话归属（`_session_common._validate_session_ownership`）。
2. 若请求带 `Last-Event-ID`，先从已持久化事件中补发断连期间的事件。
3. 进入 `AgentService.chat()`：
   - 获取会话级锁（Redis 分布式锁优先，进程内 `asyncio.Lock` 兜底），拒绝同会话并发请求。
   - 更新 `latest_message` 并通知会话列表刷新。
   - 获取/重建任务（死任务会重建，避免输出流永不产数据）。
4. `AgentTaskRunner`（`domain/agents/runtime/agent_task_runner.py`）在后台任务中执行：
   - 发送心跳事件、确保沙箱就绪、同步 Skills、初始化 MCP/A2A 工具。
   - 构造 `PlannerReActFlow` 并执行 `Planner → ReAct → Summarize`。
5. 领域事件通过 `EventMapper`（`interfaces/schemas/sessions/event.py`）映射为 SSE 事件，实时推送给前端。
6. 任务输入/输出流基于 Redis Stream（`infrastructure/external/task/redis_stream_task.py`），支持多 Worker、跨副本恢复与取消标记；无事件看门狗在长时间无产出时终止卡死任务。

### 3.3 定时/自动化任务

- `application/automation/scheduling/scheduler.py`：基于 APScheduler，DB 为唯一事实源，启动时 reconcile `enabled` 任务。
- `application/automation/scheduling/executor.py`：实际执行入口，使用 DB 原子认领 + 执行租约保证多副本互斥。
- 执行过程复用 Agent 任务链路，产出的会话与事件与手动聊天一致。

---

## 4. 领域层设计（`domain/`）

### 4.1 模型、端口与仓储

- `domain/<业务域>/models/`：业务模型（Pydantic / dataclass），如 `Session`、`Message`、`Plan`、`File`、`User`、`Event`。
- `domain/ports/`：跨域或外部能力**端口**（抽象基类/Protocol），如 `LLM`、`Sandbox`、`Browser`、`SearchEngine`、`FileStorage`、`Task`、`MessageQueue`、`UoW`。
- `domain/<业务域>/repositories/`：仓储接口，隔离具体数据库实现。

### 4.2 Agent 体系

| 组件 | 位置 | 说明 |
| --- | --- | --- |
| `PlannerAgent` | `domain/agents/orchestration/planner_agent.py` | 把用户需求拆成步骤，并在执行过程中更新计划 |
| `ReActAgent` | `domain/agents/orchestration/react_agent.py` | 按步骤循环“思考 → 调用工具 → 观察结果”，最后汇总输出 |
| `PlannerReActFlow` | `domain/agents/orchestration/planner_react_flow.py` | 状态机式流程编排：规划 → 执行 → 更新计划 → 总结 |
| `AgentTaskRunner` | `domain/agents/runtime/agent_task_runner.py` | 单个任务的运行时：沙箱准备、工具装配、事件产出、交付物扫描 |
| `BaseAgent` | `domain/agents/core/agent_base.py` | 上下文压缩、工具调用解析、流式输出、并行工具执行等公共能力 |

辅助模块：

- `domain/agents/classification/query_intent_classifier.py`：意图分类，简单问答走轻量直答（`DirectReplyRunner`），不创建任务。
- `domain/agents/classification/task_type_classifier.py`：任务类型识别，决定规划策略。
- `domain/agents/delivery/`：工具调用校验、批量任务核对与交付物验收。
- `domain/agents/orchestration/plan_update_policy.py`：何时跳过计划更新的策略。
- `domain/agents/runtime/execution_env.py`：执行面（本地节点/沙箱）语义单点收敛与提示词构建。

### 4.3 工具体系（`domain/agents/tools/`）

所有工具继承 `BaseTool`，通过 `@tool(name, description, parameters, required)` 声明 OpenAI Function Calling Schema。`BaseTool.invoke()` 负责：

- 过滤 LLM 生成的冗余/幻觉参数；
- 检查必填参数并返回可读错误；
- 统一返回 `ToolResult`，由 Agent 转为工具消息。

主要工具：`shell`、`file`、`browser`、`search`、`deep_research`、`mcp`、`a2a`、`knowledge`、`skill`、`skill_authoring`、`user_memory`、`session_recall`、`local_shell`、`task_callback`、`message`。

### 4.4 提示词、技能与知识

- `domain/agents/prompts/`：系统提示词、Planner/ReAct/直答提示词，按片段组合，品牌名与创建方来自配置项。
- `domain/skills/`：`services/skill_service.py` + `authoring/spec_validator.py` + `authoring/package_parser.py` + `cache/prompt_cache.py`，按需注入技能指南并做双层缓存（`api/skills/` 仅作为迁移回退源，运行时以 DB 为事实源）。
- `domain/knowledge/`：文档二进制解析、分块、中文分词，`knowledge/retrieval/` 为检索策略。
- `domain/agents/retrieval/`：查询扩展、召回、LLM 重排的检索管线。

### 4.5 可观测性与稳定性

- `domain/observability/`：指标采集、持久化、Shell 调用分析。
- 领域层内置：上下文压缩、无事件超时、SSE 断连恢复、任务取消、优雅降级等策略。

---

## 5. 基础设施层（`infrastructure/`）

| 子目录 | 实现内容 |
| --- | --- |
| `persistence/<业务域>/models/` | SQLAlchemy ORM 模型（与 `domain/<业务域>/models` 的业务模型区分）；`persistence/base.py` 定义统一 `Base`，`persistence/models_registry.py` 汇总导入全部模型 |
| `persistence/<业务域>/repositories/` | UoW/仓储的数据库实现；`persistence/uow.py` 为 UoW 实现 |
| `external/llm/` | 多厂商 LLM 客户端（OpenAI 兼容 / Anthropic Messages / Gemini）、流式分片、DSML 解析、Token 计数、用量追踪、嵌入服务 |
| `external/email/` | SMTP 投递适配器（超时限制、错误归一化、不记录凭据） |
| `external/sso/` | 标准 OIDC 客户端与第三方登录固定适配器（GitHub / 微信） |
| `external/sandbox/` | Docker 沙箱（standalone / swarm）、预热池、TTL 清理、运行时安全注入 |
| `external/browser/` | Playwright 浏览器自动化、可访问性快照、对话框监管、视觉点击 |
| `external/search/` | DeepSeek官方Search/Fetch主链、SearXNG降级、网页正文抓取 |
| `external/file_storage/` | 对象存储实现（MinIO / 腾讯 COS / 阿里 OSS + 工厂） |
| `external/message_queue/` | Redis Stream 消息队列 |
| `external/task/`、`external/task_callback/` | Redis Stream 任务与异步回调管理 |
| `external/health_checker/` | Postgres / Redis 健康检查 |
| `external/json_parser/` | LLM 畸形 JSON 修复解析 |
| `external/image/` | 图片压缩（多模态输入前处理） |
| `connector/` | 桌面端本地节点桥（本机执行面） |
| `storage/` | Redis/Postgres/COS 客户端、分布式锁与信号量、各类缓存、Pub/Sub、TTL 管理 |
| `observability/` | Prometheus 运行时水位采集、轮询统计 |
| `logging/` | 日志初始化 |

> `infrastructure/persistence/*/models` 是**数据库表结构**；`domain/*/models` 是**业务领域对象**，两者通过仓储层转换，不要混用。

---

## 6. 接口层（`interfaces/`）

- `http/router.py`：唯一的路由聚合入口，按域注册会话、聊天、文件、知识库、自动化、管理端等子路由。
- `http/<业务域>/`：按业务拆分路由。会话相关路由拆为 CRUD/列表 SSE、聊天 SSE、文件读取、Shell 输出、VNC 代理、排队查询等子模块，共享 `/sessions` 前缀。
- `http/dependencies.py`：HTTP 请求级依赖（当前用户、角色校验）。
- `schemas/<业务域>/`：请求/响应 DTO；`schemas/sessions/event.py` 负责事件到 SSE 的映射；`schemas/base.py` 为共享响应包装。
- `middleware/auth.py`：全局 JWT 认证（`main.py` 注册 CORS 与 Auth 两个中间件）。
- `errors/exception_handlers.py`：统一异常响应。

---

## 7. 关键设计约定

1. **UoW 工厂而非共享实例**：并发请求必须各自创建 UoW，避免事务互相覆盖。
2. **端口与适配器**：领域层只依赖抽象接口，替换 LLM/沙箱/搜索/存储时无需改业务代码。
3. **事件驱动**：Agent 只产出领域事件，由接口层映射为 SSE；事件同时持久化以支持断连补发。
4. **优雅降级**：Redis、沙箱池、缓存、MCP 等组件异常时尽量降级运行，不阻断主流程。
5. **幂等与并发控制**：会话锁、任务取消标记、幂等工具注册表、分布式信号量用于多副本/重复请求场景。
6. **配置分层**：进程配置走环境变量；Agent/搜索/记忆/自动化等运行时配置走 `config.yaml` 并可被 DB 系统设置覆盖；模型目录与 MCP/A2A 服务配置在数据库。
7. **组合根单一**：对象构造只在 `bootstrap/wiring/`，业务层不得直接 new 基础设施实现；存量 `application → infrastructure` 直接依赖已登记冻结，新增即失败。

---

## 8. 扩展指引

| 需求 | 修改位置 |
| --- | --- |
| 新增 HTTP 接口 | `interfaces/schemas/<域>/` 定义 DTO → `interfaces/http/<域>/` 新建路由 → `interfaces/http/router.py` 注册 → 需要时在 `bootstrap/wiring/<域>.py` 增加依赖 |
| 新增业务用例 | `application/<域>/` 新建服务；通过领域端口调用基础设施 |
| 新增外部能力 | `domain/ports/` 定义端口 → `infrastructure/external/<能力>/` 实现 → `bootstrap/wiring/` 装配 |
| 新增 ORM 表/字段 | `infrastructure/persistence/<域>/models/` 修改模型 → 在 `alembic/` 生成迁移 → 对应 `repositories/` 更新仓储 |
| 新增 Agent 工具 | `domain/agents/tools/` 继承 `BaseTool` 并用 `@tool` 声明 → 在 `domain/agents/tools/pack_registry.py` 注册工具包 |
| 新增事件类型 | `domain/sessions/models/event.py` 定义事件 → `interfaces/schemas/sessions/event.py` 增加 SSE 映射 |
| 调整提示词 | `domain/agents/prompts/`（品牌名/创建方等公共项从配置读取，不要硬编码） |

---

## 9. 测试与运行

- 单元测试位于 `api/tests/`，按 `application / domain / infrastructure / interfaces` 分层组织，各业务域用例放在对应子目录；架构边界由 `tests/app/test_architecture_boundaries.py` 守护（反向依赖与领域框架导入均为冻结清单，只减不增）。
- 本地启动：在 `api/` 执行 `./dev.sh`（先 `alembic upgrade head` 再 uvicorn 热重载），或手动执行 `alembic upgrade head` 后 `uvicorn app.main:app --reload`；仅当 `RUN_DB_MIGRATION_ON_STARTUP=true` 时 lifespan 自动迁移。
- 容器部署：由 `docker/docker-compose*.yml` 的 `api-migrate` 先执行迁移，再启动 API 副本。
- 独立脚本：不经 `app.main` 启动时，**先** `import app.bootstrap.wiring` 完成组合根注册，再调用应用层服务；否则运行期能力端口未注册会抛 `RuntimeError`。示例见 [api/README.md](../README.md#5-独立脚本)。

---

## 10. 迁移期兼容层（已清理）

`202611-api-business-layout` 重构时曾保留旧导入路径转发模块（`app/_compat.py` +
308 个 alias 模块 + `service_dependencies.py` 门面 + `api/core/*` 转发），便于
调用方分批迁移。**2026-11-20 已全部清理**：所有调用方（`app/`、`tests/`、
`alembic/`、`scripts/`）已迁到目标路径，`_compat.py` 与 `service_dependencies.py`
门面已删除，`domain/models`、`domain/services`、`application/services`、
`infrastructure/models` 等旧目录已无源码（仅残留空的 `__pycache__`）。配置唯一入口为
`app/core/config.py`。

架构守护测试 `test_no_legacy_compat_paths_remain` 保证旧路径不再出现。

---

## 11. README 约定

- 每个包目录必须有 `README.md`，仅有 `__init__.py` 的聚合包也要说明职责与子包。
- 新增、重命名或删除文件后，同步更新所在目录 README 的目录结构与模块表。
- 调整职责、依赖方向或对外入口后，改写 README 对应段落并删除过期描述。
- README 与代码不一致视为未完成，详见 [CONSTITUTION C11](../../.specs/CONSTITUTION.md)。
