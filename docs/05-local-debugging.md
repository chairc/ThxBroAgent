# 本地调试指南 — 全角色

> **文档角色**: 全角色（后端 / 前端 / 运维）
> **适用读者**: 所有开发与调试人员
> **版本**: 2.0.1 | **更新日期**: 2026-12-17

---

## 一、环境准备

### 1.1 后端（API）

**依赖**：

- Python 3.12
- uv（推荐）或 pip
- PostgreSQL 15（pgvector 镜像）
- Redis 7+
- MinIO（或可访问的对象存储）

**初始化**：

```bash
cd api

# 1. 虚拟环境
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. 安装依赖
pip install uv
uv pip install -r requirements.txt

# 3. Playwright 浏览器
playwright install

# 4. 环境变量
cp .env.dev.example .env
# 按需修改数据库 / Redis / OSS / SSO 地址
```

本地最小中间件（仓库根目录）：

```bash
docker compose --env-file .env -f docker/docker-compose.yml up -d postgres redis minio
```

**数据库迁移**（独立运行时）：

```bash
cd api
alembic upgrade head
```

或设置 `RUN_DB_MIGRATION_ON_STARTUP=true` 由 lifespan 自动升级（Compose 部署由 `api-migrate` 负责，保持 `false`）。

**启动**：

```bash
cd api
./dev.sh
# 等价于
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --timeout-graceful-shutdown 0
```

调试入口：

- API 文档：`http://localhost:8000/docs`
- 存活探针：`http://localhost:8000/api/status/live`
- 健康详情（需 JWT）：`http://localhost:8000/api/status`

> 通过 Docker 部署后端时，入口是 Nginx 的 `API_PORT`（本地 `.env` 示例为 `8001`），此时直连 `http://localhost:8001/api`。

### 1.2 前端（UI）

**依赖**：Node.js ≥ 22、pnpm 9+。

```bash
cd ui
pnpm install

# 指向本地后端
cat > .env.local <<'EOF'
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_DEV_ORIGIN=localhost
EOF

pnpm dev     # 默认 http://localhost:3000（端口见 ui/package.json 的 dev 脚本）
```

### 1.3 沙箱

```bash
cd docker/sandbox
docker build -t sandbox:latest .
# 或直接执行build脚本
sh ./build.sh

# 验证
docker run --rm sandbox:latest python3 -c "import pandas, matplotlib; print('OK')"
```

沙箱镜像较大（Chromium / LibreOffice / 中文字体），首次构建较慢；支持 `Dockerfile.base → Dockerfile.runtime → Dockerfile` 分层构建。

---

## 二、后端调试

### 2.1 单元测试

```bash
cd api

pytest                                  # 全量单测（testpaths=tests/app）
pytest -q                               # 静默
pytest tests/app/domain -q              # 指定目录
pytest tests/app/domain/test_domain_errors.py -q
pytest -k "tool" -q                     # 关键字过滤
pytest --lf                             # 上次失败
```

`pytest.ini` 关键项：

- `addopts = -v -s --timeout=30 --timeout-method=thread`（单测超时保护）
- `testpaths = tests/app`（默认只收集单元测试）
- `cache_dir = tmp/.pytest_cache`

`tests/conftest.py` 的 `TestClient` 不进入 lifespan，避免依赖真实 Postgres/Redis/COS。

测试目录：

```
api/tests/
├── conftest.py
└── app/
    ├── application/            # 应用层用例
    ├── domain/                 # 领域层
    ├── infrastructure/         # 适配器
    ├── interfaces/             # 路由（http/）与协议层
    ├── core/                   # 配置/安全
    └── test_architecture_boundaries.py  # 架构边界守护
```

### 2.2 断点调试（VSCode）

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "FastAPI Debug",
      "type": "debugpy",
      "request": "launch",
      "module": "uvicorn",
      "args": ["app.main:app", "--reload", "--port", "8000"],
      "cwd": "${workspaceFolder}/api",
      "env": { "PYTHONPATH": "${workspaceFolder}/api" },
      "justMyCode": false
    },
    {
      "name": "Pytest Debug",
      "type": "debugpy",
      "request": "launch",
      "module": "pytest",
      "args": ["${file}", "-v", "-s"],
      "cwd": "${workspaceFolder}/api",
      "env": { "PYTHONPATH": "${workspaceFolder}/api" },
      "justMyCode": false
    }
  ]
}
```

### 2.3 日志

```python
import logging
logger = logging.getLogger(__name__)
logger.debug("会话状态: %s, 步骤: %s", session.status, step.description)
```

```bash
LOG_LEVEL=DEBUG        # .env
```

```bash
docker compose ... logs -f --tail=100 api
docker compose ... logs api 2>&1 | grep -E "ERROR|Exception|timeout"
```

### 2.4 独立脚本调试

`api/scripts/` 下的脚本不经 `app.main`，必须先完成组合根装配：

```python
import app.bootstrap.wiring  # noqa: F401

from app.application.knowledge.service import KnowledgeService
```

用 `runpy` 执行已有脚本：

```bash
cd api
uv run python -c "import app.bootstrap.wiring, runpy; runpy.run_path('scripts/xxx.py', run_name='__main__')"
```

否则会抛 `RuntimeError: 运行期能力提供者未注册`。

### 2.5 沙箱内调试

```bash
# 找沙箱容器
docker ps --filter "label=sandbox" --format 'table {{.Names}}\t{{.Status}}'

# 进入
docker exec -it <sandbox-name> bash

# 查看 Agent 产物
ls -la /home/ubuntu/

# 手动执行
python3 /home/ubuntu/analyze.py

# 字体检查
python3 -c "import matplotlib.font_manager as fm; print([f.name for f in fm.fontManager.ttflist if 'Hei' in f.name or 'CJK' in f.name])"
```

---

## 三、前端调试

### 3.1 单元测试与检查

```bash
cd ui

pnpm test                       # Vitest run
pnpm test:watch                 # 监听
pnpm test src/lib/session/session-events.test.ts
pnpm lint
pnpm lint:i18n                  # 中文残留扫描
pnpm exec tsc --noEmit
```

测试框架：Vitest + jsdom，测试文件与源码同目录（`*.test.ts` / `*.test.tsx`）。

### 3.2 调试技巧

- **React Developer Tools**：检查 Provider / 组件状态。
- **SSE 调试**：浏览器 DevTools → Network → 选择 chat 请求 → EventStream 查看实时事件。
- **事件归一化**：在 `src/lib/session/session-events.ts` 的 `normalizeEvent` 临时打印 `type` / `data`。
- **请求调试**：`src/lib/api/fetch.ts` 已封装 Token 注入与刷新，可在请求处临时打日志。
- **功能开关**：`useUiFeatures()` 返回当前快照；可在 Network 面板查看 `GET /api/app-config/features`。

### 3.3 环境变量

```bash
# ui/.env.local（本地后端）
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_DEV_ORIGIN=localhost

# 生产构建
NEXT_PUBLIC_API_BASE_URL=/api
```

### 3.4 常见前端问题

| 问题 | 原因 | 解决 |
|---|---|---|
| 登录后无响应 | API 地址错误 | 检查 `NEXT_PUBLIC_API_BASE_URL` |
| SSE 连接断开 | 代理缓冲/超时 | 检查 Nginx `/api/` 配置 |
| 局域网 HMR 失效 | Next 16 来源拦截 | 配置 `NEXT_DEV_ORIGIN` |
| 会话切换残留 | 组件未重置 | 确认 `key={session.id}` |
| 入口不显示 | 功能开关关闭 | 检查 `/api/app-config/features` |
| 进不了 `/admin` 或页面空白 | 身份路由或页面码门控 | 平台管理员进 `/admin`，组织 owner/admin 进入 `/organization`；再检查页面码与读码门控 |

---

## 四、集成调试

### 4.1 完整链路

```bash
# 1. 后端（Docker，含 Nginx/API/PgBouncer/Redis/MinIO）
./deploy.sh development

# 2. 前端本地
cd ui
NEXT_PUBLIC_API_BASE_URL=http://localhost:8001/api pnpm dev
```

链路：

```
浏览器（3000）→ 前端 → Nginx（8001）→ API（容器 8000）→ Sandbox / MCP → 工具执行
```

### 4.2 会话级调试

```bash
# 观察会话状态
docker compose ... exec postgres psql -U postgres -d tbdatabase \
  -c "SELECT id, status, created_at FROM sessions ORDER BY created_at DESC LIMIT 5;"

# 观察任务/队列
docker compose ... logs -f --tail=100 api | grep -E "\[TITLE\]|\[TOOL\]|\[ERROR\]|watchdog|queued"
```

关注点：

- `[TITLE]` 标题生成
- `[TOOL]` 工具调用与结果
- `[ERROR]` 异常堆栈
- `StepEvent` / `MessageEvent` / `wait` 事件
- 看门狗与任务恢复日志

### 4.3 沙箱执行验证

```bash
docker ps --filter "label=sandbox"
docker logs -f <sandbox-name>
docker exec <sandbox-name> ls -la /home/ubuntu/

# 中文渲染验证
docker exec <sandbox-name> python3 -c "
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.figure(); plt.title('中文测试')
plt.savefig('/tmp/test.png', dpi=100)
print('OK')
"
docker cp <sandbox-name>:/tmp/test.png ./test.png
```

---

## 五、问题诊断流程

### 5.1 会话卡死

```bash
# 1. 会话状态
docker compose ... exec postgres psql -U postgres -d tbdatabase \
  -c "SELECT id, status, created_at FROM sessions WHERE id='SESSION_ID';"

# 2. API 日志
docker compose ... logs --tail 100 api

# 3. 沙箱状态
docker ps -a --filter "label=sandbox"

# 4. 看门狗 / 任务超时
docker compose ... logs api | grep -E "watchdog|no_event|timeout|ASYNC_WAITING"

# 5. 停止会话
curl -X POST http://localhost:8001/api/sessions/SESSION_ID/stop \
  -H "Authorization: Bearer TOKEN"
```

判断顺序：任务是否在跑 → 是否等待用户/异步任务 → 沙箱是否存活 → LLM 是否超时 → 看门狗是否已终止。

### 5.2 中文乱码

```bash
docker exec <sandbox-name> python3 -c "
import sandbox_font_config
import matplotlib.font_manager as fm
print('WenQuanYi:', fm.findfont(fm.FontProperties(family=['WenQuanYi Micro Hei'])))
print('SimHei:', fm.findfont(fm.FontProperties(family=['SimHei'])))
"
```

两者应指向同一字体；异常则重建沙箱镜像并重启 API。

### 5.3 工具调用失败

```bash
# MCP 日志
docker compose ... logs api 2>&1 | grep -E "mcp_|MCP"

# 连通性
docker compose ... exec api curl -s http://mcp-multimodal:9100/health
docker compose ... exec api curl -s http://host.docker.internal:8080/mcp

# 工具审批拦截
docker compose ... logs api | grep -E "approval|dangerous|tool_effect"
```

### 5.4 功能开关不生效

- 后端开关读取环境变量，修改后需**重建容器**（`restart` 不重读环境）。
- 前端开关来自 `/api/app-config/features`，修改后端开关后刷新页面。
- 非法值会告警并回落默认（执行类默认关，只读投影类默认开；`LIBRARY_ENABLED`、`SUBSCRIPTION_PLAN_ENABLED` 等默认开启，`ORGANIZATION_CONSOLE_ENABLED` 默认关闭）。

### 5.5 权限 / 403 排查

- 管理端接口授权集中在 `api/app/interfaces/http/authz/policy.py`；403 响应不回显所需权限码，日志记录 `required` 与 `reason`，指标 `authz_denials_total{mode,reason}`。
- 前端无入口：检查页面码 `page.admin.*` / `page.organization.*` 与功能开关；有页面无数据：检查读码；按钮/写入口缺失：检查写码（`useAuth().can` / `PermissionGate`）。
- 前台业务页（任务、自动化、知识库/文件库、技能、Bot、我的服务）无入口/只读：检查 `asset.*` 读写码与 `useAssetPermission` / `AssetPermissionGate`；直接访问 URL 被拦截时检查 `FrontendRouteGuard` 与 `@/lib/access/frontend-route-access` 规则表。组织作用域下 `asset.*` 还受平台内置 `user` 角色勾选上限约束（组织端不展示未启用的码）。
- 需要灰度观察时设置 `PERMISSION_ENFORCE_MODE=shadow`（只记录 would-deny 不拒绝；`off` 已退役，非法值按 `on` 处理），对照日志排查。
- 授权审计：平台 `GET /api/admin/authz-audit`（`admin.audit.read`），组织 `GET /api/organization/organizations/{org_id}/authz-audit`（`org.audit.read`）；权限快照缓存可检查 Redis `authz:v1:*`（`AUTHZ_REDIS_CACHE_ENABLED=on` 时）。

---

## 六、性能调试

### 6.1 LLM Token 与耗时

```bash
docker compose ... logs api 2>&1 | grep -E "token|usage|latency"
```

优化方向：

- 简单问答走直答通道，不创建任务；
- `问题分类模型`（fast 角色）承担分类/重排；未配置时自动派生主模型的关闭思考 + low 轻量档；
- 会话提示词缓存（L1 内存 + L2 Redis）；
- `tool_filter_enabled` / `tool_loading` 按需装配工具；
- 控制 Worker 并发与工具预算。

### 6.2 沙箱启动耗时

```bash
time docker run --rm sandbox:latest python3 -c "print('ready')"
```

优化方向：

- 预热池（`SANDBOX_POOL_ENABLED`、`MIN_SIZE`）；
- 空闲休眠替代反复创建；
- 分层镜像（base / runtime / app）；
- 预编译 `.pyc`。

### 6.3 连接与并发

```bash
# PgBouncer
docker compose ... logs pgbouncer | tail -50

# Redis
docker compose ... exec redis redis-cli INFO clients

# API 并发
docker stats --no-stream
```

---

## 七、相关文档

| 文档 | 角色 | 内容 |
|---|---|---|
| [01-architecture-overview.md](./01-architecture-overview.md) | 架构师 | 架构总览 |
| [02-backend-development.md](./02-backend-development.md) | Python 工程师 | 后端开发指南 |
| [03-frontend-development.md](./03-frontend-development.md) | 前端工程师 | 前端开发指南 |
| [04-deployment-operations.md](./04-deployment-operations.md) | 运维工程师 | 部署运维指南 |
| [06-project-structure.md](./06-project-structure.md) | 全角色 | 项目结构参考 |
| [07-permission-framework.md](./07-permission-framework.md) | 全角色 | 权限框架与 403 / 审计排查 |
