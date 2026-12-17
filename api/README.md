# API 服务

基于 FastAPI 构建的后端 API 服务，提供会话管理、AI Agent 调度、文件与知识库、沙箱执行、定时任务、桌面连接器等能力。整体按 `interfaces → application → domain ← infrastructure` 分层，详细架构说明见 [app/README.md](app/README.md)。

## 技术栈

- Python 3.12
- FastAPI + Uvicorn（`app.main:app`）
- SQLAlchemy 2.x（asyncpg）+ Alembic
- PostgreSQL（业务数据）+ Redis（缓存、分布式锁/信号量、Stream 任务队列、Pub/Sub）
- Docker SDK（沙箱容器，standalone / swarm）
- Playwright（浏览器自动化）、WebSocket（VNC 代理转发）
- OpenAI 兼容 / Anthropic / Gemini 模型接入（数据库模型目录，支持快慢档与视觉兜底）、MCP / A2A / Bot 协议
- APScheduler（定时任务）、Prometheus Client（指标）
- SSE（`sse-starlette`）流式对话与事件推送

## 项目结构

```
api/
├── app/
│   ├── main.py              # FastAPI 入口：lifespan、中间件、路由、异常处理
│   ├── bootstrap/           # 组合根：依赖装配（wiring）与生命周期（lifecycle）
│   ├── core/                # 进程级配置、功能开关、系统设置覆盖、安全与指标
│   ├── application/         # 应用层：用例编排（会话、Agent、组织、管理与资料库等）
│   ├── domain/              # 领域层：业务模型、Agent/Flow/Tool、端口与仓库接口
│   ├── infrastructure/      # 基础设施层：DB/Redis/COS/LLM/沙箱/搜索/任务队列适配器
│   └── interfaces/          # 接口层：REST/SSE/WS 路由、Schema、中间件、鉴权策略
├── alembic/                 # 数据库迁移脚本与运行入口
├── config/                  # 实验开关配置（experiments.yaml）
├── scripts/                 # 运维脚本（管理员引导、凭证加密、技能导入/迁移）
├── tests/                   # 单元测试（按 app 分层组织）；tests/integration 为需真实 Postgres 的集成用例
├── skills/                  # 技能源文件(仅迁移/回退用; 生产事实来源为数据库)
├── config.yaml              # 运行时配置：Agent/搜索/文件展示/记忆等
├── alembic.ini              # Alembic 配置
├── pyproject.toml           # 依赖与项目元数据
├── requirements.txt         # 锁定依赖（含开发依赖）
├── dev.sh                   # 本地热重载启动（先执行 alembic upgrade head）
├── run.sh                   # 容器启动：uvicorn 多 worker（迁移由 api-migrate 负责）
├── Dockerfile
└── .env.dev.example         # 本地开发环境变量模板
```

## 核心链路概览

### HTTP 请求

```
客户端 → CORS / JWT 认证中间件
      → 路由（interfaces/http/<业务域>）
      → 依赖注入（bootstrap/wiring/<业务域>）与路由权限策略（interfaces/http/authz）
      → 应用服务（application/<业务域>）
      → 领域对象 / 仓库接口（domain）
      → 基础设施实现（infrastructure）
      → 统一响应 {code, msg, data}
```

除登录、存活探针、沙箱内部回调等白名单路径外，所有接口都必须携带 JWT：

- `Authorization: Bearer <access_token>`
- 或 `?token=<access_token>`（浏览器直接下载等场景）

### 对话与 Agent 执行

```
POST /api/sessions/{id}/chat (SSE)
  → 会话归属校验 → 断连事件补发
  → AgentService.chat：会话锁 → 更新消息 → 创建/复用任务
  → AgentTaskRunner：沙箱准备 → Skills/MCP/A2A 初始化
  → PlannerReActFlow：Planner 规划 → ReAct 工具循环 → Summarize
  → 领域事件 → SSE EventMapper → 前端
```

- 任务输入/输出流基于 Redis Stream，支持多 Worker、跨副本恢复与取消。
- 长时间无事件由看门狗终止（默认 300 秒，可配置），执行期间有软警告与心跳。
- 简单问答走轻量直答通道，不创建沙箱任务。

### 定时任务

- APScheduler 调度，DB 为唯一事实源，启动时 reconcile 全部启用任务。
- `TaskExecutor` 通过数据库原子认领（advisory lock）+ 执行租约/心跳，保证多副本下同一任务只执行一次。

## API 路由概览

所有业务路由统一挂在 `/api` 前缀下（`main.py` 中 `include_router(router, prefix="/api")`）。

| 模块 | 前缀 | 主要能力 |
| --- | --- | --- |
| 认证 | `/api/auth` | SSO 配置/回调、登录、刷新、登出、当前用户 |
| 状态 | `/api/status` | 健康检查（需认证）；`/api/status/live` 免认证存活探针 |
| 设置 | `/api/app-config` | 应用配置（Agent / MCP / A2A）读写与连通性测试、登录方式与 SMTP 设置、`/features` 开关快照、公开 `/ui` 配置、模型目录 `/models*` |
| 用户服务 | `/api/user-services` | 用户级服务地址与凭据配置 |
| 用户设置 | `/api/user-settings` | 助理回复语气与人设偏好（仅当前用户） |
| 文件 | `/api/files` | 上传、元信息、直链解析、下载 |
| 资料库（文件库） | `/api/drive` | 目录/文件树、正文、分享/外链、配额与 Agent 授权（`LIBRARY_ENABLED=off` 时 404） |
| 会话 | `/api/sessions` | 创建/列表（含 SSE 流）、详情、改标题、删除、停止、排队、本地节点目录 |
| 聊天 | `/api/sessions/{id}/chat` | SSE 流式对话与断连恢复（`Last-Event-ID`） |
| 会话文件/Shell | `/api/sessions/{id}/files`、`/api/sessions/{id}/shell` | 沙箱文件读取、Shell 输出读取 |
| VNC | `/api/sessions/{id}/vnc` | WebSocket 代理 |
| 定时任务 | `/api/scheduled-tasks` | CRUD、启停、立即触发、执行历史 |
| 模板任务 | `/api/template-tasks` | 模板任务管理 |
| 任务执行 | `/api/task-executions` | 执行记录查询 |
| 项目 | `/api/projects` | 项目 CRUD、会话归属调整 |
| 例程 | `/api/routines` | 例程编排与执行 |
| Bot | `/api/bots` | Bot 注册表与入站配置 |
| A2A | `/api/a2a` | A2A 协议入站（Agent Card、消息接收） |
| 自动化 | `/api/automation/webhook` | Webhook 触发入口 |
| 任务账本 | `/api/tasks/ledger` | 跨会话聚合进行中任务/最近完成/工作产物（只读，`TASK_LEDGER_ENABLED=off` 时 404） |
| 知识库 | `/api/knowledge` | 知识库、文档导入、检索预览 |
| 用户记忆 | `/api/memories` | 长期记忆管理 |
| 技能中心 | `/api/skills` | 统一技能列表/版本/安装/收藏/上传/对话提炼 |
| 设置（用户模型） | `/api/app-config/chat-models`、`/api/app-config/my-models` | 聊天可用模型与个人模型自助管理 |
| 管理端 | `/api/admin` | 用户、组织、角色、权限、订阅计划、资料库配额、内容治理、授权审计、系统设置与会话管理 |
| 组织控制台 | `/api/organization` | 组织 owner/admin 的成员、角色、权限目录与授权审计（`ORGANIZATION_CONSOLE_ENABLED` 关闭时 404） |
| 授权 | 全局依赖（`interfaces/http/authz/`） | RBAC 双作用域路由策略随请求统一校验管理端与组织接口；前台 `asset.*` 码仅用于前端 UI 门控 |
| 管理端内容治理 | `/api/admin/content`、`/api/admin/skills` | 记忆总览、技能管理（个人/系统/公共/工作空间）、版本与导入报告 |
| 桌面端版本 | `/api/desktop/latest-release`、`/api/admin/desktop-releases` | 升级检查与发布管理 |
| 桌面连接器 | `/api/connector/ws` | 本地节点协议桥（WebSocket） |
| 内部接口 | `/api/internal/sandbox` | 沙箱异步任务回调（Docker 网络隔离） |
| 指标 | `/api/metrics` | Prometheus 抓取（不进入 OpenAPI，建议网关限制内网） |

> 启动后访问 `/docs` 查看完整 OpenAPI 文档。

## 配置说明

### 配置分层

| 来源 | 内容 |
| --- | --- |
| 环境变量 / `.env` | 进程级配置：数据库、Redis、OSS、SSO、JWT、沙箱、端口、品牌名称等 |
| `config.yaml` | 运行时配置：Agent、搜索、文件展示、工具缓存、记忆策略、自动化等，可由管理端热更新（配置签名热重建） |
| 模型目录（DB） | 语言模型的唯一事实源：管理端录入官方/个人模型，密钥加密落库；按每轮消息选择与用量配额生效 |
| 系统设置覆盖层 | 管理端写入 DB 的覆盖值优先级最高（DB > `config.yaml` > 代码默认值），启动时加载并在保存后按版本号热刷新 |

常用环境变量（完整清单见 `.env.dev.example` 与仓库根 `.env.development.example`）：

```bash
# 基础
ENV=development
APP_NAME=项目名称
APP_NICKNAME=项目名称简写
APP_CREATOR=项目负责人
LOG_LEVEL=DEBUG
APP_CONFIG_FILEPATH=config.yaml

# 数据库 / Redis
SQLALCHEMY_DATABASE_URI=postgresql+asyncpg://postgres:postgres@localhost:5432/tbdatabase
REDIS_HOST=localhost
REDIS_PORT=6379
# 本地直接运行 API 时开启启动迁移（Compose 部署由 api-migrate 负责，保持 false）
RUN_DB_MIGRATION_ON_STARTUP=false

# 模型配置：启动后在管理端「模型供应商」录入（密钥加密落库，不写 .env / config.yaml）

# 对象存储（默认 MinIO，私有桶+预签名）
OSS_PROVIDER=minio
OSS_BUCKET=thxbro
OSS_ENDPOINT=http://localhost:9000
OSS_PUBLIC_ENDPOINT=http://localhost:9000
OSS_ACCESS_KEY=minioadmin
OSS_SECRET_KEY=minioadmin

# 认证与跨域（生产必须显式配置）
SECRET_KEY=change-me
CORS_ALLOWED_ORIGINS=*
OIDC_ISSUER=
OIDC_CLIENT_ID=
OIDC_CLIENT_SECRET=
OIDC_REDIRECT_URI=
```

生产环境（`ENV=production`）启动时会校验默认密钥、CORS 通配、OIDC 配置完整性与回调协议，校验失败会拒绝启动。

## 本地开发

### 1. 准备依赖

```bash
cd api

# 创建并激活虚拟环境
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

# 安装依赖（含 pytest 等开发依赖）
pip install uv
uv pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install
```

### 2. 准备中间件

本地需要可访问的 PostgreSQL 与 Redis。最省事的方式是只启动依赖服务：

```bash
# 在仓库根目录
docker compose --env-file .env -f docker/docker-compose.yml up -d postgres redis
```

### 3. 配置环境

```bash
cp .env.dev.example .env
# 按需修改数据库、Redis、OSS、SSO 等地址
```

### 4. 启动服务

```bash
# 热重载
./dev.sh
# 等价于
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

默认不会自动迁移（`RUN_DB_MIGRATION_ON_STARTUP=false`）。本地首次运行前先执行 `alembic upgrade head`，或在 `.env` 中设置 `RUN_DB_MIGRATION_ON_STARTUP=true` 由 lifespan 自动升级。

访问：

- API 文档：`http://localhost:8000/docs`
- 存活探针：`http://localhost:8000/api/status/live`

### 5. 独立脚本

`scripts/` 下的运维脚本或一次性任务不经 `app.main` 启动，不会自动执行组合根装配。
若脚本会调用应用层服务（`app.application.*`），必须在调用前先导入 `app.bootstrap.wiring`：

```python
# 1. 先完成组合根装配：把基础设施实现注册到应用层端口
import app.bootstrap.wiring  # noqa: F401

# 2. 再导入并调用应用层服务
from app.application.knowledge.service import KnowledgeService
```

原因：应用层通过 `app.domain.ports.runtime.providers` 调用 Redis、LLM、缓存失效、
本地节点等能力，具体实现由 `bootstrap/wiring/runtime.py` 在导入时注册。未导入时会抛
`RuntimeError: 运行期能力提供者未注册`。

直接用 `runpy` 执行已有脚本时同理：

```bash
cd api
uv run python -c "import app.bootstrap.wiring, runpy; runpy.run_path('scripts/xxx.py', run_name='__main__')"
```

## 数据库迁移

迁移脚本位于 `alembic/versions/`，运行配置见 `alembic.ini`。

```bash
# 在 api/ 下执行
alembic current                 # 当前版本
alembic heads                   # 最新版本
alembic revision --autogenerate -m "描述"   # 基于 ORM 差异生成脚本
alembic upgrade head            # 升级
alembic downgrade -1            # 回退一个版本
```

- 容器部署由 `api-migrate` 一次性服务先执行迁移，再启动 API 副本；`run.sh` 不再重复迁移。
- 仅当 `RUN_DB_MIGRATION_ON_STARTUP=true` 时，应用 lifespan 才会执行 `alembic upgrade head`（幂等），适用于独立运行镜像或本地开发。

## 测试

```bash
cd api
pytest                                   # 全量单测
pytest tests/app/domain -q               # 指定目录
pytest tests/app/domain/test_prompt_pack_parity.py -q
```

测试配置见 `pytest.ini`（单测超时 30 秒）。默认只收集 `tests/app`，不依赖真实 Postgres/Redis/COS。

需要真实 PostgreSQL 的集成用例放在 `tests/integration/`（不纳入默认收集），按目录 README 提供连接串运行：

```bash
TEST_POSTGRES_URL="postgresql+asyncpg://postgres:<password>@127.0.0.1:5434/tbdatabase" \
  pytest tests/integration -q
```

## Docker 部署

API 通过仓库根目录的 Compose 编排统一部署，环境变量由根目录 `.env` 提供：

```bash
# 开发/内网环境
docker compose --env-file .env -f docker/docker-compose.yml up -d

# 生产（含 UI/Nginx）
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d
```

容器内启动流程（`run.sh`）：

1. 以 2 个 uvicorn worker 启动，并配置优雅退出（30s）、并发上限（2000）与连接队列（2048）；
2. 数据库迁移由 Compose 的 `api-migrate` 服务在启动前统一执行，API 进程不重复迁移。

镜像构建见 `api/Dockerfile`，健康检查使用 `/api/status/live`。
