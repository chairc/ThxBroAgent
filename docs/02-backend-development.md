# 后端开发指南 — Python 工程师

> **文档角色**: 专业 Python 工程师
> **适用读者**: 后端开发工程师
> **版本**: 2.1.0 | **更新日期**: 2026-12-17

---

## 一、技术栈

| 类别 | 技术 | 说明 |
|---|---|---|
| **语言** | Python 3.12 | |
| **Web 框架** | FastAPI + Uvicorn | `app.main:app` |
| **ORM / 迁移** | SQLAlchemy 2.x（asyncpg）+ Alembic | async session |
| **数据校验** | Pydantic v2 | Settings / DTO |
| **数据库** | PostgreSQL 15（pgvector 镜像） | 业务数据 + 向量列 |
| **缓存 / 队列** | Redis 7.2.4（redis-py asyncio） | 缓存、锁、Stream 任务队列、Pub/Sub |
| **对象存储** | MinIO / 腾讯 COS / 阿里 OSS | 工厂选择，默认 MinIO |
| **沙箱** | Docker SDK | standalone / swarm |
| **浏览器** | Playwright | 自动化 / 快照 / 视觉点击 |
| **LLM** | OpenAI 兼容 / Anthropic / Gemini | 数据库模型目录：问答主模型 + 分类/规划/视觉角色 |
| **协议** | MCP / A2A / Bot | |
| **流式** | sse-starlette | SSE + Last-Event-ID |
| **调度** | APScheduler | 定时任务 |
| **指标** | prometheus-client | 多进程模式 |

---

## 二、项目结构

```
api/
├── app/
│   ├── main.py                 # FastAPI 入口：中间件、路由、异常处理、/api/metrics
│   ├── bootstrap/              # 组合根
│   │   ├── lifecycle.py        # 启动/关闭编排
│   │   └── wiring/             # 按业务域装配依赖（sessions/agents/skills/…）
│   ├── core/                   # config / system_settings / features / security / metrics
│   ├── interfaces/
│   │   ├── http/               # 路由（20 个业务域 + authz 策略层）+ router.py + dependencies.py
│   │   ├── schemas/            # DTO + 事件→SSE 映射
│   │   ├── middleware/auth.py  # 全局 JWT 认证
│   │   └── errors/             # 统一异常响应
│   ├── application/<业务域>/   # 用例编排
│   ├── domain/
│   │   ├── agents/             # Agent 体系
│   │   ├── sessions/           # 会话领域
│   │   ├── ports/              # 跨域能力端口
│   │   └── <业务域>/           # models + repositories
│   └── infrastructure/
│       ├── persistence/<域>/   # ORM + 仓储实现 + uow
│       ├── external/<能力>/    # LLM / sandbox / browser / search / storage / sso ...
│       ├── storage/            # Redis/Postgres、锁、信号量、缓存
│       ├── connector/          # 桌面本地节点桥
│       ├── observability/      # 运行时指标
│       ├── security/           # 凭证加密
│       └── logging/
├── alembic/                    # 迁移脚本
├── config/                     # experiments.yaml
├── scripts/                    # 运维脚本
├── skills/                     # 技能源文件（仅迁移/回退）
├── tests/                      # 单元测试
├── config.yaml                 # 运行时配置
├── pyproject.toml / requirements.txt / uv.lock
├── Dockerfile / run.sh / dev.sh
└── .env.dev.example
```

完整结构见 [06-project-structure.md](./06-project-structure.md)。

---

## 三、分层规范

### 3.1 依赖方向

```
interfaces → application → domain ← infrastructure
                ↑
            bootstrap（组合根）
```

- `domain` 不得导入 FastAPI / SQLAlchemy / 具体 Redis 客户端。
- 跨域能力通过 `domain/ports/` 抽象；实现在 `infrastructure/`，装配在 `bootstrap/wiring/`。
- `application` 不得直接 new 基础设施实现；存量反向依赖由架构测试冻结，只减不增。

### 3.2 文件归属

| 内容 | 位置 |
|---|---|
| HTTP/SSE/WS 路由 | `interfaces/http/<域>/` |
| 请求/响应 DTO、事件→SSE | `interfaces/schemas/<域>/` |
| 用例编排 | `application/<域>/` |
| 业务模型/规则/策略 | `domain/<域>/` |
| 仓储与外部能力抽象 | `domain/<域>/repositories/`、`domain/ports/` |
| ORM 与仓储实现 | `infrastructure/persistence/<域>/` |
| Redis/LLM/沙箱/存储等实现 | `infrastructure/external/<能力>/`、`infrastructure/storage/` |
| 对象构造与依赖装配 | `bootstrap/wiring/` |

### 3.3 请求处理链路

```
客户端
  → CORS / AuthMiddleware（JWT，注入 user_id）
  → 路由函数（interfaces/http/<域>/*_routes.py）
  → FastAPI Depends（bootstrap/wiring/<域>.py 提供工厂）
  → 应用服务（application/<域>/）
  → 领域对象 / 仓储端口（domain/<域>/）
  → 基础设施实现（infrastructure/...）
  → Pydantic Schema → 统一响应
```

### 3.4 Unit of Work

- 接口：`domain/ports/storage/uow.py`
- 实现：`infrastructure/persistence/uow.py`
- 每次请求通过 `uow_factory()` 创建独立实例，禁止并发请求共用 session。

---

## 四、Agent 与工具

### 4.1 Agent 体系

| 组件 | 位置 | 说明 |
|---|---|---|
| `PlannerAgent` | `domain/agents/orchestration/planner_agent.py` | 规划与计划更新 |
| `ReActAgent` | `domain/agents/orchestration/react_agent.py` | 工具循环执行 |
| `PlannerReActFlow` | `domain/agents/orchestration/planner_react_flow.py` | 流程状态机 |
| `AgentTaskRunner` | `domain/agents/runtime/agent_task_runner.py` | 单任务运行时 |
| `BaseAgent` | `domain/agents/core/agent_base.py` | 上下文压缩、流式、并行工具 |
| `DirectReplyRunner` | `application/agents/direct_reply/` | 简单问答直答 |

关键配置（`config.yaml`）：

| 配置 | 默认 | 说明 |
|---|---|---|
| `agent_config.max_iterations` | 500 | 单任务最大迭代 |
| `agent_config.session_timeout_seconds` | 14400 | 会话硬超时（4h） |
| `agent_config.session_warning_seconds` | 12000 | 超时软警告 |
| `agent_config.stream_final_answer` | true | 最终答案流式 |
| `agent_config.tool_filter_enabled` | false | 工具按需装配 |
| `agent_config.async_tool_enabled` | true | 异步工具事件化 |
| `agent_config.watchdog_intervention_mode` | enforce | 看门狗模式 |
| `agent_config.worker_max_concurrency` | 3 | Worker 并发上限（0=关闭） |

### 4.2 工具定义

所有工具继承 `BaseTool`，用 `@tool` 声明 Schema：

```python
from app.domain.agents.tools.base import BaseTool, tool

class MyTool(BaseTool):
    name = "my_tool"

    @tool(
        name="my_action",
        description="动作说明",
        parameters={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        required=["query"],
    )
    async def my_action(self, query: str, **kwargs):
        """执行动作"""
        return f"result: {query}"
```

`BaseTool.invoke()` 自动过滤冗余参数、校验必填项并统一返回 `ToolResult`。

### 4.3 新增工具步骤

1. 在 `domain/agents/tools/` 新建工具类（或扩展现有工具类方法）。
2. 在 `domain/agents/tools/pack_registry.py` 注册/更新工具包描述符；`classify_tool_effect` 会核定效果等级。
3. 如需按需注入，设置 `optional=True` 并给出注入条件。
4. 增加单元测试，确认注册前后 `get_tools()` / `has_tool()` 行为一致。
5. 同步更新 `domain/agents/tools/README.md` 与管理端工具包展示。

### 4.4 工具治理配置

| 配置 | 说明 |
|---|---|
| `tool_execution_config.enabled` | 并行执行开关 |
| `tool_execution_config.max_concurrency` | 并行上限（默认 5） |
| `tool_execution_config.stateful_tool_prefixes` | 有状态工具前缀（串行） |
| `agent_config.tool_approval_mode` | `off` / `observe` / `enforce` |
| `agent_config.tool_approval_enforce_ratio` | enforce 灰度比例 |
| `agent_config.tool_approval_enforce_tools` | 进入审批的工具白名单 |
| `agent_config.tool_effect_overrides` | 工具效果等级覆盖 |

---

## 五、提示词系统

```
domain/agents/prompts/
├── zh/                        # 中文提示词包（母版：system / planner / react）
├── en/                        # 英文提示词包（按中文逐段改写）
├── fragments/                 # 公共片段（中英成对）
│   ├── attachments.py         # 附件处理
│   ├── automation.py          # 自动化场景
│   ├── data_tools.py          # 数据工具使用
│   ├── delivery.py            # 交付与验收
│   ├── execution.py           # 执行期扩展
│   ├── skills.py              # 技能使用
│   └── watchdog.py            # 看门狗干预
└── registry/                  # PromptPack 登记、manifest 哈希门禁
```

约定：

- 品牌名、创建方等公共项从配置读取，不硬编码。
- 规划器不加载执行期扩展片段，降低 token 消耗。
- 提示词正文不包含批次号、会话 ID、代码常量名等开发噪声。
- 中文是唯一母版；修改中文母版或 `_ZH` 片段必须同步 `en/` / `_EN`，并执行 `python -m app.domain.agents.prompts.registry.manifest --sync` 刷新哈希基线。
- `REPLY_LANGUAGE_MODE=off` 时固定中文包、不注入语言块，输出与改造前逐字一致；修改提示词需补充/更新对应测试。

---

## 六、配置

### 6.1 配置分层

| 优先级 | 来源 | 内容 |
|---|---|---|
| 最高 | 环境变量 / `.env` | 数据库、Redis、OSS、SSO、JWT、沙箱、端口、品牌 |
| 高 | 管理端系统设置（DB） | 品牌/导航/注册登录策略/Agent 通用配置/邮件/资料库默认配额等覆盖值 |
| 中 | `config.yaml` | Agent/搜索/记忆/自动化/工具加载等（模型目录与 MCP/A2A 服务在 DB） |
| 低 | 代码默认值 | `app/core/config.py` |

### 6.2 常用环境变量

```bash
ENV=development
LOG_LEVEL=DEBUG
APP_NAME=ThxBro
APP_NICKNAME=ThxBro
APP_CREATOR=ICtrlCV
APP_CONFIG_FILEPATH=config.yaml

SQLALCHEMY_DATABASE_URI=postgresql+asyncpg://postgres:postgres@localhost:5432/tbdatabase
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=

RUN_DB_MIGRATION_ON_STARTUP=false      # Compose 部署由 api-migrate 负责

# LLM 密钥不再通过环境变量注入：请在「系统管理 → 模型供应商」中配置（加密落库）

# 对象存储
OSS_PROVIDER=minio
OSS_BUCKET=thxbro
OSS_ENDPOINT=http://localhost:9000
OSS_PUBLIC_ENDPOINT=http://localhost:9000
OSS_ACCESS_KEY=minioadmin
OSS_SECRET_KEY=minioadmin

# 认证与跨域
SECRET_KEY=change-me
CORS_ALLOWED_ORIGINS=*
OIDC_ISSUER=
OIDC_CLIENT_ID=
OIDC_CLIENT_SECRET=
OIDC_REDIRECT_URI=
```

生产环境（`ENV=production`）启动时校验默认密钥、CORS 通配、OIDC 完整性与回调协议。

### 6.3 config.yaml 主要段落

> LLM 配置已迁至数据库 `llm_models` 表，由「系统管理 → 模型供应商」维护；`config.yaml` 不再包含模型段与模型密钥。

| 段落 | 说明 |
|---|---|
| `agent_config` | 迭代、超时、流式、工具过滤、审批、Worker、记忆域、技能脚本白名单 |
| `mcp_config.mcpServers` | MCP 服务兼容占位（真实服务数据在 DB，经管理端「服务配置」维护） |
| `a2a_config.a2a_servers` | A2A 服务兼容占位（真实服务数据在 DB，经管理端「服务配置」维护） |
| `search_config` | 搜索缓存与策略 |
| `file_presentation_config` | 文件展示与预览 |
| `tool_cache_config` / `idempotent_tool_dedup_config` | 工具缓存与去重 |
| `session_prompt_cache_config` | 会话提示词缓存 |
| `tool_execution_config` | 并行执行 |
| `automation_config` | 定时任务与 Webhook |
| `auth_config` | 认证相关 |
| `memory_config` | 记忆抽取/压缩 |
| `tool_loading` | 工具加载模式（full/分组） |

---

## 七、API 约定

### 7.1 统一响应体

```json
{
  "code": 200,
  "msg": "操作成功",
  "data": {}
}
```

- 业务失败用 `Response.fail(code, msg, data)`；HTTP 状态码需真实反映失败时（如存活探针 503）直接返回 `JSONResponse`。
- 新增字段只增不改；可选字段必须有默认值。

### 7.2 认证

- `Authorization: Bearer <access_token>`
- 下载等浏览器直连场景支持 `?token=<access_token>`
- 白名单：登录/SSO 回调、`/api/status/live`、沙箱内部回调、Webhook、A2A 入站等（见 `AuthMiddleware`）

### 7.3 路由概览

| 模块 | 前缀 | 能力 |
|---|---|---|
| 认证 | `/api/auth` | SSO 配置/回调、邮箱注册/密码登录、第三方登录、刷新、登出、当前用户、账号注销/恢复 |
| 状态 | `/api/status` | 健康检查；`/api/status/live` 免认证 |
| 应用配置 | `/api/app-config` | Agent/MCP/A2A 配置与连通性测试；`/features` 前端开关；`/chat-models`、`/my-models` 用户模型 |
| 系统设置 | `/api/app-config` | 公开品牌/导航；超管读写（`/api/admin` 系统管理）；邮件与登录策略 |
| 用户服务 | `/api/user-services` | 用户级 MCP/A2A 配置 |
| 文件 | `/api/files` | 上传、元信息、直链、下载 |
| 资料库（文件库） | `/api/drive` | 文件库目录/文件、分享/外链、配额与 Agent 授权（`LIBRARY_ENABLED=off` 时 404） |
| 会话 | `/api/sessions` | CRUD、列表 SSE、聊天 SSE、文件、Shell、VNC、排队 |
| 任务账本 | `/api/tasks/ledger` | 跨会话只读聚合 |
| 定时/自动化 | `/api/scheduled-tasks`、`/api/template-tasks`、`/api/task-executions`、`/api/routines`、`/api/automation/webhook` | 调度、模板、历史、例程、Webhook |
| 项目 | `/api/projects` | 项目 CRUD、会话归属 |
| 知识库 | `/api/knowledge` | 库、文档导入、检索预览 |
| 用户记忆 | `/api/memories` | 记忆管理 |
| 技能中心 | `/api/skills` | 目录、版本、安装、收藏、上传、提炼 |
| 用户设置 | `/api/user-settings` | 助理回复语气与人设 |
| Bot | `/api/bots` | 注册表与入站配置（开关） |
| A2A | `/api/a2a` | Agent Card、消息接收（开关） |
| 管理端 | `/api/admin` | 用户/组织/角色/权限、订阅计划、内容治理、技能、MCP/A2A、资料库配额、授权审计、桌面版本 |
| 组织控制台 | `/api/organization` | 组织 owner/admin：组织信息、成员、角色、权限目录与授权审计（默认关闭） |
| 桌面端 | `/api/desktop/latest-release`、`/api/admin/desktop-releases` | 升级检查与发布 |
| 连接器 | `/api/connector/ws` | 本地节点 WebSocket |
| 内部回调 | `/api/internal/sandbox` | 沙箱异步任务回调 |
| 指标 | `/api/metrics` | Prometheus 抓取（建议网关限制内网） |

启动后访问 `/docs` 查看完整 OpenAPI。

### 7.4 SSE 事件

| 事件 | 关键字段 |
|---|---|
| `message` | `role`、`message`、`is_streaming`、`is_final`、`is_thinking`、`is_ask`、群聊 Bot 字段 |
| `title` | `title` |
| `plan` | `steps[]` |
| `step` | `id`、`status`、`description`、`progress` |
| `tool` | `tool_call_id`、`name`、`function`、`status`、`args`、`content`、`success` |
| `wait` | `async_handles[]` |
| `done` | — |
| `error` | `error`、可选 `error_code`/`retryable`/`user_message`/`hint`/`actions` |
| `file` | `file`、`status` |
| `skill` / `skill_suggestion` | 技能信息 |
| `queued` | 排队位次 |

新增事件：`domain/sessions/models/event.py` 定义 → `interfaces/schemas/sessions/event.py` 映射 → `router`/前端消费。

### 7.5 权限与授权（RBAC）

> 完整模型、执行顺序、审计与扩展清单见 [07-permission-framework.md](./07-permission-framework.md)；此处为后端开发速查。

- **路由策略表**：`interfaces/http/authz/policy.py` 的 `ROUTE_POLICIES` 将 `(method, path)` 映射到动作码 + 作用域；`enforcer.py` 的 `enforce_route_permission` 作为管理端唯一授权闸门，禁止新增 `require_admin` / `require_super_admin` 身份守卫。
- **作用域**：`platform`（平台角色码 ∪ 平台级授予）与 `organization`（路径 / 查询 / `X-Org-Id` 解析 + active 成员校验）隔离，平台作用域不并入组织授予；业务对象归属与 ACL 仍由服务层判定。
- **不可委派与豁免**：`SUPER_ADMIN_ONLY_ROUTES` 按路由声明超管专属；`ADMIN_PREFIX_EXEMPTIONS` 声明管理前缀下的用户自助豁免；`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY=on` 时未登记的管理前缀路由默认拒绝。
- **有效权限与缓存**：`AuthzSnapshotService` 解析有效权限码；`AUTHZ_REDIS_CACHE_ENABLED=on` 时读取按 `users.authz_version` 版本化的快照（TTL 30 秒），Redis 异常回源，数据库异常 fail-closed。
- **执行模式**：`PERMISSION_ENFORCE_MODE` 缺省 `on`；`shadow` 仅记录 would-deny 不拒绝；`off` 已退役，非法值按 `on` 处理。
- **授权审计**：角色 / 授予 / 成员变更与业务同事务写 `authz_audit_events`（append-only）；查询按 `admin.audit.read`（平台）或 `org.audit.read`（组织）授权并按作用域强制过滤。
- **前端门控与资产权限**：页面码 `page.admin.*` / `page.organization.*` 仅控入口，读码控加载、写码控操作；前台 `asset.*` 码（迁移 0023）仅用于 UI 门控，不登记 `ROUTE_POLICIES`，业务接口仍由登录 + owner/ACL 与服务层不变量校验。组织作用域下 `asset.*` 取「目标组织授予 ∩ 平台内置 `user` 角色已勾选码」，无有效组织时回退平台级权限。`/api/organization/**` 独立于 `/admin/**`。

---

## 八、数据库迁移

```bash
cd api

alembic current                 # 当前版本
alembic heads                   # 最新版本
alembic revision --autogenerate -m "描述"
alembic upgrade head
alembic downgrade -1
```

- 容器部署由 `api-migrate` 一次性服务先执行迁移；`run.sh` 不重复迁移。
- 仅 `RUN_DB_MIGRATION_ON_STARTUP=true` 时 lifespan 才执行 `alembic upgrade head`。
- 所有写入 PostgreSQL 的数据必须过滤 Unicode NULL（`sanitize_for_postgres` / `db_sanitize`）。

---

## 九、技能中心

### 9.1 事实来源

- 生产环境技能统一存于数据库：
  - `skills`：稳定 `skill_id`、名称、描述、类型/归属、状态、当前版本指针
  - `skill_versions`：不可变版本（完整 `SKILL.md` + 正文 + 解析元数据 + 内容摘要）
  - `skill_assets`：版本资源（`scripts/`、`references/`、`assets/`）
  - `skill_user_states`：用户安装/启用/收藏
  - `skill_usages`：按稳定技能 ID 聚合的使用统计
- `api/skills/` 仅作为迁移/回退源；运行时仓储为 `DatabaseSkillRepository`。

### 9.2 迁移与校验

```bash
cd api

alembic upgrade head

# 预演
python scripts/migrate_skills_to_db.py --dry-run

# 正式迁移（可重复，按内容摘要幂等）
python scripts/migrate_skills_to_db.py --drop-legacy-user-skills

# 一致性校验
python scripts/migrate_skills_to_db.py --verify
```

Compose 部署中 `api-migrate` 在迁移后自动执行技能入库；默认失败不阻断启动，CI 可用 `--fail-on-error` 严格校验。

### 9.3 对话 `/` 技能选择

`POST /api/sessions/{id}/chat` 支持可选 `skill_ids`。服务端在任务创建时校验可访问性、状态与版本，将指南注入本轮上下文；选择仅代表本轮使用，不自动安装，也不执行技能脚本。

---

## 十、功能开关

开关集中在 `app/core/features.py`，由环境变量控制；执行/并发/写入类默认关闭，只读投影类默认开启，部分展示/能力类默认开启且可显式关闭：

| 开关 | 默认 | 说明 |
|---|---|---|
| `BOT_REGISTRY_MODE` | off | Bot 注册表（off/shadow/on） |
| `BOT_RUNTIME_MODE` | off | Bot 运行时 1v1 闭环 |
| `A2A_INBOUND_MODE` | off | A2A 入站协议 |
| `THIRD_PARTY_LOGIN_ENABLED` | off | 第三方账号登录与绑定（模板默认开启，部署级最终否决门） |
| `LIBRARY_ENABLED` | on | 资料库-文件库（off 回退知识库入口，`/api/drive` 404） |
| `LIBRARY_QUOTA_ENFORCE_ENABLED` | on | 文件库配额超限阻断 |
| `LIBRARY_SHARE_LINK_ENABLED` | off | 文件库外链分享 |
| `LIBRARY_AGENT_TOOLS_ENABLED` | on | Agent 文件库工具 |
| `SUBSCRIPTION_PLAN_ENABLED` | on | 订阅计划与配额（off 返回 404） |
| `ORGANIZATION_CONSOLE_ENABLED` | off | `/api/organization/**` 独立组织控制台 |
| `MODEL_CHAT_SELECTOR_ENABLED` | on | 聊天模型选择器 |
| `TASK_LEDGER_ENABLED` | on | 任务账本只读聚合 |
| `DELIVERY_EVIDENCE_ENABLED` | on | 交付凭据摘要 |
| `DELIVERY_EVIDENCE_POINTER_ENABLED` | on | 交付凭据证据指针 |
| `TASK_LEDGER_WORKER_VIEW_ENABLED` | on | 账本父子视图 |
| `SESSION_ORIGIN_LABELS_ENABLED` | on | 线索来源标签 |
| `QUEUED_EXECUTION_ENABLED` | off | 同会话排队 |
| `PARALLEL_DISPATCH_ENABLED` | off | 并行派活入口 |
| `PROJECT_MEMORY_ENABLED` | off | 项目级记忆 |
| `SESSION_DRAFT_ENABLED` | off | 会话草稿 |
| `SESSION_LOCK_HARDENED` | off | 会话锁加固（owner token / 比对释放 / 续期） |
| `TASK_LEDGER_SIGNALS_ENABLED` | off | 账本轮次信号（等待原因 / 失败摘要） |
| `SESSION_INPUT_TRIGGER_ENABLED` | off | 运行中输入触发收敛（queued 位次提示） |
| `BACKGROUND_COMPLETION_NOTIFY_ENABLED` | off | 后台完成主动回报（toast / 通知 / 未读点） |
| `ASK_USER_OPTIONS_ENABLED` | off | 反问候选答案列表（工具 schema 暴露 options） |
| `FAILURE_CARD_ENABLED` | off | 统一失败卡片 |
| `FAILURE_APPROACH_PRESETS_ENABLED` | off | 失败后结构化「换路子」预设 |
| `WAIT_REASON_ENABLED` | off | 等待原因可见化 |
| `COMPLETION_GATE_MODE` | off | 完成核对（off/warn） |
| `TASK_NOTES_ENABLED` | off | 任务工作笔记 |
| `DISCOVERY_GUIDE_ENABLED` | off | 可发现性引导（左栏引导） |
| `GROUP_COLLAB_VISIBILITY_ENABLED` | off | 群 Bot 协作来源可见化 |
| `QUICK_START_ENABLED` | off | 首页快捷开始（本机作用域折叠为高级行） |
| `PERMISSION_ENFORCE_MODE` | on | 接口 RBAC（on/shadow；off 已退役，非法值按 on） |
| `AUTHZ_ADMIN_ROUTE_DEFAULT_DENY` | off | 管理前缀未登记策略路由默认拒绝 |
| `AUTHZ_REDIS_CACHE_ENABLED` | off | 权限快照 Redis 缓存 |
| `AUTHZ_AUDIT_REQUIRED` | off | 授权审计强制落库（失败回滚业务） |
| `I18N_MODE` | on | 接口文案本地化（显式 off 回退 legacy 中文） |
| `REPLY_LANGUAGE_MODE` | on | 回复语言统一（显式 off 固定中文提示词包） |
| `REPLY_LANGUAGE_GUARD_ENABLED` | off | 最终回复语言纠偏（语言不符时重写一次） |

> 非 `features.py` 的配置型开关：`CONTEXT_STATE_BLOCK_ENABLED`（`domain/memory/models/memory_config.py`）、`TOOL_LOADING_MODE`（`domain/agents/tools/loading_mode.py`，`full` / `group`）、Bot Token 预算 `BOT_BUDGET_*`（`domain/bots/policy/budget.py`）。

**纪律**：关闭态必须与改动前逐项一致，并有断言测试；非法值告警并回落默认。

---

## 十一、测试

```bash
cd api

pytest                          # 全量单测（testpaths=tests/app）
pytest -q                       # 静默
pytest tests/app/domain -q      # 指定目录
pytest tests/app/domain/test_domain_errors.py -q
```

测试配置：`pytest.ini`（单测超时 30 秒，`--timeout-method=thread`）。`tests/conftest.py` 的 `TestClient` 不进入 lifespan，避免依赖真实 Postgres/Redis/COS。

测试组织：`tests/app/{application,domain,infrastructure,interfaces,core}/`，架构边界由 `tests/app/test_architecture_boundaries.py` 守护。

**要求**：

- 新增/修改业务逻辑必须有对应单测。
- 新增开关必须有"关闭态与现状一致"的断言。
- 契约（响应体/SSE 字段）变更需补充兼容性测试。
- 禁止伪造测试结果或跳过既有测试。

---

## 十二、代码与注释规范

- Python 注释与 docstring 统一 **Google Style**：模块头说明用途；公共函数/类写摘要，并按需补 `Args` / `Returns` / `Raises`；标题行与描述行末尾不加句号。
- 注释解释"做什么/为什么"，不复述代码；改代码同步改注释。
- 新增源码与脚本文件（`.py` / `.ts` / `.tsx` / `.js` / `.sh` / `.ps1` 等）必须携带 Apache 2.0 许可文件头（样板见 `LICENSE` 附录）；`#!`、编码行与模块说明保持合规位置。
- 所有实现必须落在既有架构内；禁止新增平行目录、旁路实现或第二套同类逻辑。
- 代码改动后同步更新所在目录 `README.md`；清理因改动失效的方法/类/参数/导入/配置项/注释代码。
- 收尾回写 `.specs/features/.../spec.md` 偏差记录，未收口项在 `tasks.md` 标 `- [ ] 遗留：...`。

---

## 十三、独立脚本

`scripts/` 下的脚本不经 `app.main` 启动，不会自动完成组合根装配。调用应用层服务前必须先导入 wiring：

```python
import app.bootstrap.wiring  # noqa: F401  先完成运行期能力注册

from app.application.knowledge.service import KnowledgeService
```

否则应用层通过 `domain/ports/runtime/providers` 调用 Redis/LLM/缓存失效时会抛 `RuntimeError: 运行期能力提供者未注册`。

---

## 十四、相关文档

- [01-architecture-overview.md](./01-architecture-overview.md) — 架构总览
- [03-frontend-development.md](./03-frontend-development.md) — 前端开发指南
- [04-deployment-operations.md](./04-deployment-operations.md) — 部署运维指南
- [05-local-debugging.md](./05-local-debugging.md) — 本地调试指南
- [06-project-structure.md](./06-project-structure.md) — 项目结构参考
- [07-permission-framework.md](./07-permission-framework.md) — 权限框架指南（RBAC / 路由策略 / 审计）
