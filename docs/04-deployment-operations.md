# 部署运维指南 — 运维工程师

> **文档角色**: 运维工程师
> **适用读者**: DevOps 工程师、SRE、系统管理员
> **版本**: 2.0.1 | **更新日期**: 2026-12-17

> 本文是运维速查与流程说明；**部署配置的单一事实源**为 [部署配置指南](../部署配置指南.md)，两者冲突时以该指南与仓库实际脚本为准。

---

## 一、部署架构

### 1.1 环境形态

| 环境 | 形态 | 前端 | 入口 |
|---|---|---|---|
| 开发 | 后端全容器化，前端本地运行 | `pnpm dev`（默认 3000） | Nginx `${API_PORT:-8000}` |
| 生产 | 全栈容器化 | `ui` 容器（Next standalone，3000） | Nginx 80/443，或内网 80 直服 |

生产为"内外网双域名"模式时：边缘 Nginx 终止公网 TLS，转发到部署服务器；项目 Nginx 用 `prod-http.conf` 80 直服。单域名公网形态则用 `prod-ssl.conf` 自行终止 HTTPS。

### 1.2 服务拓扑

```
用户浏览器
   │
   └── Nginx（token + IP 一致性哈希，SSE 粘性）
           ├── /api/ ──→ 3 × API（每副本 2 uvicorn worker）
           │                 ├── PgBouncer（transaction）→ PostgreSQL 15（pgvector）
           │                 ├── Redis 7.2.4（--requirepass）
           │                 ├── MinIO（私有桶 + 预签名）
           │                 ├── Sandbox（预热池 + 休眠；可 Swarm）
           │                 └── SearXNG（profile 按需）
           └── / ─────→ UI 容器（3000）
```

### 1.3 服务与端口

| 服务 | 容器端口 | 开发暴露 | 生产暴露 | 说明 |
|---|---|---|---|---|
| nginx | 80 / 443 | `${API_PORT:-8000}:80` | 80、443、8000、3000 | 统一入口 |
| api | 8000 | 仅容器网络 | 仅容器网络 | FastAPI，多副本 |
| api-migrate | — | 一次性 | 一次性 | Alembic 迁移 + 技能入库 |
| postgres | 5432 | `127.0.0.1:${POSTGRES_PORT:-5432}` | `127.0.0.1:5432` | pgvector/pgvector:pg15 |
| pgbouncer | 5432 | 仅容器网络 | 仅容器网络 | 连接池 |
| redis | 6379 | 仅容器网络 | 仅容器网络 | 缓存/队列/锁 |
| minio | 9000 / 9001 | `127.0.0.1:9000/9001` | 同左 | 对象存储 |
| ui | 3000 | 本地 pnpm dev | 经 nginx | 仅生产覆盖文件提供 |
| searxng | 8080 | profile 启用 | profile 启用 | 未启用时搜索只走 DeepSeek Search 主链（SearXNG 备选不可用） |
| sandbox | 8080 / 9222 / 5900 / 5901 | 动态 | 动态 | API 按需创建 |
| grafana | 3000 | `127.0.0.1:3001` | 可选 | 监控栈独立启动 |
| prometheus / node-exporter | 9090 / 9100 | 仅容器网络 | 仅容器网络 | 监控栈独立启动 |

> 本地示例 `.env`：`API_PORT=8001`、`POSTGRES_PORT=5432`；生产模板按 80/5432 规划。

---

## 二、环境准备

### 2.1 系统要求

| 项目 | 最低 | 推荐 |
|---|---|---|
| 操作系统 | Linux（生产）/ Windows Docker Desktop（开发） | Ubuntu 22.04 LTS |
| CPU | 4 核 | 8 核+ |
| 内存 | 8 GB | 16 GB+（含沙箱预热池） |
| 磁盘 | 30 GB | 50 GB+ SSD |
| Docker | 24+ | 27+ |
| Compose | v2.20+ | v2.24+ |

生产建议 ≥ 3 个 API 副本，并按内存核算沙箱预热池总量：

```
常驻沙箱 ≈ API 副本数 × 每副本 worker 数 × SANDBOX_POOL_MIN_SIZE
```

### 2.2 环境变量模板

| 环境 | 模板 | 复制命令 |
|---|---|---|
| 开发 | `.env.development.example` | `cp .env.development.example .env` |
| 生产 | `.env.production.example` | `cp .env.production.example .env` |

> 仓库根提供 `.env.development.example` / `.env.production.example`；仅在 `api/` 下直接运行 `uvicorn` 不启 Compose 时也可参考 `api/.env.dev.example`。生产 `.env` 必须替换 `SECRET_KEY`、数据库/Redis 密码、SSO 凭据与 `CHANGE_ME_*` 占位；模型 API Key 在启动后通过「系统管理 → 模型供应商」配置并加密落库，不再通过 `.env` 注入。

关键配置分组：

| 分组 | 变量示例 |
|---|---|
| 基础 | `ENV`、`LOG_LEVEL`、`APP_NAME`、`APP_NICKNAME`、`COMPOSE_PROJECT_NAME` |
| 端口 | `API_PORT`、`POSTGRES_PORT`、`MINIO_BIND_IP` |
| 数据库 | `SQLALCHEMY_DATABASE_URI`（生产指向 `pgbouncer:5432`）、`POSTGRES_*` |
| Redis | `REDIS_HOST`、`REDIS_PORT`、`REDIS_PASSWORD` |
| 对象存储 | `OSS_PROVIDER`、`OSS_ENDPOINT`、`OSS_PUBLIC_ENDPOINT`、`OSS_ACCESS_KEY`、`OSS_SECRET_KEY` |
| 沙箱 | `SANDBOX_IMAGE`、`SANDBOX_NETWORK`、`SANDBOX_POOL_*`、`SANDBOX_HIBERNATE_*`、`SANDBOX_SCHEDULER_MODE` |
| 认证 | `SECRET_KEY`、`CORS_ALLOWED_ORIGINS`、`OIDC_*`、`SUPER_ADMIN_PHONE` |
| 权限与能力开关 | `PERMISSION_ENFORCE_MODE`（缺省 `on`）、`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY`、`AUTHZ_REDIS_CACHE_ENABLED`、`AUTHZ_AUDIT_REQUIRED`、`ORGANIZATION_CONSOLE_ENABLED`、`LIBRARY_ENABLED`、`SUBSCRIPTION_PLAN_ENABLED` |
| 监控 | `GRAFANA_ADMIN_PASSWORD`（必填） |
| Nginx | `NGINX_PROD_CONF`、`ALLOW_INSECURE_SSO` |

---

## 三、一键部署

### 3.1 Linux（推荐）

```bash
# 生产（默认）：前后端全容器化
./deploy.sh

# 生产显式写法
./deploy.sh production

# 开发：后端容器化，前端本地 pnpm dev
./deploy.sh development
```

`deploy.sh` 固定从仓库根目录执行，并显式带 `--env-file .env`（Compose 文件在 `docker/` 子目录，否则变量会回落默认值）。

执行阶段（8 步）：

| 阶段 | 动作 |
|---|---|
| 1/8 | 检查 Docker 运行 |
| 2/8 | 检查 `.env`（生产强制校验，不覆盖已修正内容） |
| 3/8 | 停止旧服务（先停 API，阻止预热池继续创建沙箱） |
| 4/8 | 清理残留沙箱容器 |
| 5/8 | 拉取无构建段基础镜像 |
| 6/8 | 构建镜像（沙箱三层：base / runtime / app） |
| 7/8 | 启动全栈（`api-migrate` 先迁移，健康后启动 nginx/ui） |
| 8/8 | 健康检查与对象存储验证 |

### 3.2 Windows（PowerShell）

```powershell
.\deploy.ps1
.\deploy.ps1 -Environment development
.\deploy.ps1 -Environment production
```

`deploy.ps1` 执行 11 个阶段：检查 Docker → 检查 `.env` → 清理沙箱 → 构建 Sandbox → 构建 API → 构建 PgBouncer → 启动服务 → 等待健康 → 验证 PgBouncer → 验证 Nginx/API → 验证辅助服务。

### 3.3 手动 Compose

```bash
# 开发：全部后端服务
docker compose --env-file .env -f docker/docker-compose.yml up -d --scale api=3

# 生产：基础 + 生产覆盖
docker compose --env-file .env \
  -f docker/docker-compose.yml \
  -f docker/docker-compose.prod.yml \
  up -d --scale api=3

# 状态与日志
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml logs -f --tail=100 api
```

### 3.4 初始化超级管理员（仅首次）

新库无可用账号且 OIDC 未配置时，用一次性脚本创建本地超管（需 `api-migrate` 已成功退出）：

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec \
  -e BOOTSTRAP_ADMIN_PASSWORD='<强密码, 至少8位>' api \
  python scripts/bootstrap_admin.py --username admin --phone 139xxxxxxxx
```

脚本幂等：不存在则创建并设 `super_admin`；已存在则提升/启用。默认不覆盖已有密码，需要重置时加 `--reset-password`。

---

## 四、镜像构建

```bash
# 构建全部基础服务镜像并重建容器
./docker/build.sh

# 仅构建并重建某个服务，构建后跟随日志
./docker/build.sh api --logs
./docker/build.sh sandbox
```

说明：

- `build.sh` 基于 `docker/docker-compose.yml`，可构建 `api` / `pgbouncer` / `sandbox` 等；`ui` 只在生产覆盖中定义，用 `./deploy.sh production` 构建。
- 镜像未变化且容器运行中会跳过重建；构建完成后清理悬空镜像。
- `api/config.yaml` 通过 bind mount 挂载，修改后重启 API 容器即可生效。

---

## 五、Nginx 模式

| 模式 | 启用方式 | 行为 |
|---|---|---|
| 开发 HTTP | 默认 `default.conf` | 80 反代 API 与 UI，`/api/metrics` 仅内网 |
| 生产内网 HTTP | `NGINX_PROD_CONF=prod-http.conf`、`ALLOW_INSECURE_SSO=true` | 80 直服，不做 HTTPS 跳转 |
| 生产 HTTPS | `NGINX_PROD_CONF=prod-ssl.conf`（默认） | 80→301，443 终止 TLS |

所有模式共用：

- `upstream api_backend` 使用 `hash $http_authorization$remote_addr consistent`，保证 SSE 会话粘性；
- `/api/` 关闭缓冲、读写超时 86400s、支持 WebSocket（VNC/连接器）；
- 认证接口独立限流，指标端点仅内网网段可访问；
- 上传大小上限 500m。

切换模式或修改证书后需重建 Nginx 容器（单文件挂载，reload 可能仍读旧 inode）：

```bash
docker compose --env-file .env \
  -f docker/docker-compose.yml -f docker/docker-compose.prod.yml \
  up -d --force-recreate nginx
```

---

## 六、数据库、连接池与对象存储

### 6.1 PostgreSQL / PgBouncer

- PostgreSQL 使用 `pgvector/pgvector:pg15`（记忆/知识库向量列依赖 vector 扩展），`max_connections=600`。
- `api-migrate` 在 API 启动前执行 `alembic upgrade head` 与技能入库，避免多副本并发迁移。
- API 的 `SQLALCHEMY_DATABASE_URI` 必须指向 `pgbouncer:5432`，不要直连 `postgres`。
- PgBouncer 默认 `pool_mode=transaction`、`default_pool_size=80`、`reserve_pool_size=30`、`max_client_conn=2000`，可通过 Compose 环境变量调整。

### 6.2 MinIO

- 默认 `OSS_PROVIDER=minio`，私有桶 + 预签名下载。
- 端口 `9000`（API）/ `9001`（控制台），默认仅绑定 `127.0.0.1`。
- 首次初始化：`docker/minio/init-bucket.sh` 幂等创建私有桶并关闭匿名访问；`OSS_AUTO_CREATE_BUCKET=true` 时应用也会自动创建。
- 可选 TLS：`docker/minio/certs/` 放 `public.crt` / `private.key`（已忽略提交）。

---

## 七、可观测性

```bash
# 必须在仓库根目录执行并显式指定根 .env
docker compose --env-file .env -f docker/monitoring/docker-compose.monitoring.yml up -d
```

- Prometheus 通过 Docker DNS 自动发现全部 `api` 副本，抓取 `/api/metrics`。
- Grafana 仅绑定 `127.0.0.1:3001`，提供 agent 效率、治理、Bot 平台、Web 应用等大盘。
- Linux 生产可同时启动 `node-exporter`；Windows Docker Desktop 无法挂载宿主根，按需只启动 `prometheus` 与 `grafana`。
- `GRAFANA_ADMIN_PASSWORD` 必填，未注入会导致监控栈启动失败。

### 7.1 健康检查

| 服务 | 端点 / 命令 | 期望 |
|---|---|---|
| API 存活 | `GET /api/status/live` | 200 `{"code":200,"msg":"healthy"}`；依赖异常返回 503 |
| API 详情 | `GET /api/status`（需 JWT） | 200，含组件状态 |
| UI | `GET /`（经 Nginx） | 200 |
| PostgreSQL | `pg_isready` | accepting connections |
| Redis | `redis-cli ping` | PONG |
| MinIO | `GET /minio/health/live` | 200 |

### 7.2 关键指标与告警

| 指标 | 获取方式 | 参考阈值 |
|---|---|---|
| API 时延 | `/api/status/live` 响应时间 | > 3s |
| 容器 CPU / 内存 | `docker stats` | > 80% / > 85% |
| 磁盘 | `docker system df` | > 85% |
| PostgreSQL 连接 | `pg_stat_activity` | 接近 600 |
| Redis 内存 | `INFO memory` | > 80% maxmemory |
| Sandbox 容器数 | `docker ps --filter label=sandbox` | 超过池上限需排查泄漏 |
| API 错误率 | 日志 / Prometheus | > 5% / 5min |

---

## 八、日常运维

### 8.1 服务管理

```bash
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml restart api
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml logs -f --tail=100 api
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --scale api=5
```

> 修改 `.env` 后必须重建容器（`restart` 不会重读环境变量）：`./deploy.sh production`。

### 8.2 日志

```bash
# 最近 100 行
docker compose ... logs --tail 100 api

# 最近 30 分钟
docker compose ... logs --since 30m api

# 过滤错误
docker compose ... logs api 2>&1 | grep -E "ERROR|Exception"

# 沙箱容器（动态名称/标签）
docker ps -a --filter "label=sandbox" --format '{{.Names}}'
docker logs -f <sandbox-name>
```

生产覆盖已配置日志轮转（50MB × 5）。

### 8.3 数据库维护

```bash
# 进入 psql
docker compose --env-file .env -f docker/docker-compose.yml exec postgres psql -U postgres -d tbdatabase

# 备份
docker exec -t "$(docker compose --env-file .env -f docker/docker-compose.yml ps -q postgres)" \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup_$(date +%F).sql

# 手动迁移（通常不需要）
docker compose --env-file .env -f docker/docker-compose.yml run --rm api-migrate
```

### 8.4 Redis 维护

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec redis redis-cli
INFO memory
DBSIZE
# 谨慎清理会话提示词缓存
redis-cli --scan --pattern "prompt:*" | xargs -r redis-cli DEL
```

### 8.5 沙箱管理

```bash
# 查看沙箱
docker ps -a --filter "label=sandbox" --format 'table {{.Names}}\t{{.Status}}\t{{.RunningFor}}'

# 清理残留（脚本会先停 API，避免预热池继续创建）
./scripts/cleanup-sandbox.sh

# 手动清理
docker ps -a --filter "label=sandbox" --format '{{.Names}}' | xargs -r docker rm -f
```

生命周期：预热池创建 → 空闲休眠（`SANDBOX_HIBERNATE_TTL_SECONDS`，默认 7200s）→ 销毁（`SANDBOX_DESTROY_TTL_SECONDS`，默认 14400s）；会话 TTL `SANDBOX_TTL_MINUTES=60`。API 启动时回收孤儿沙箱。

---

## 九、备份与恢复

### 9.1 备份策略

| 数据 | 方式 | 建议频率 | 保留 |
|---|---|---|---|
| PostgreSQL | `pg_dump` | 每日 | 30 天 |
| Redis | RDB/AOF | 实时 + 快照 | 7 天 |
| MinIO | 桶复制 / 对象存储备份 | 按策略 | 按策略 |
| 配置 | Git（`.env` 不入库） | 每次变更 | 永久 |

### 9.2 恢复流程

```bash
# 1. 停止 API，避免写入冲突
docker compose ... stop api

# 2. 恢复 PostgreSQL
cat backup.sql | docker compose ... exec -T postgres psql -U postgres -d tbdatabase

# 3. 恢复 Redis（如需要）
docker compose ... stop redis
docker cp dump.rdb <redis-container>:/data/dump.rdb
docker compose ... start redis

# 4. 启动 API 并验证
docker compose ... start api
curl -f http://127.0.0.1/api/status/live
```

---

## 十、升级与回滚

### 10.1 升级

```bash
git pull
# 备份数据库
./deploy.sh production      # 内部依次重建镜像、迁移、启动、健康检查
docker compose ... ps
curl -f http://127.0.0.1/api/status/live
```

桌面端发版：`build-exe.ps1` / `build-linux.sh` 打包后，在管理端"桌面版本发布"上传；客户端经 `/api/desktop/latest-release` 检查升级。

### 10.2 回滚

```bash
git reset --hard <previous-commit>
./deploy.sh production
# 如迁移不兼容，按备份恢复数据库
```

---

## 十一、故障排查

### 11.1 API 反复重启

```bash
docker compose ... logs api --tail 100
```

常见原因：数据库迁移失败、Redis 连接失败、`config.yaml` 语法错误、模型目录中的 LLM Key 无效、生产密钥校验未通过。

### 11.2 沙箱创建失败

```bash
# Docker Socket 挂载
docker compose ... exec api ls -la /var/run/docker.sock
# 镜像存在
docker images sandbox:latest
# 网络存在
docker network inspect ${COMPOSE_PROJECT_NAME:-web-app}-network
# 手动测试
docker run --rm --network ${COMPOSE_PROJECT_NAME:-web-app}-network sandbox:latest python3 -c "print('OK')"
```

### 11.3 中文图表乱码

```bash
docker exec -it <sandbox> python3 -c "
import matplotlib.font_manager as fm
print(fm.findfont(fm.FontProperties(family=['WenQuanYi Micro Hei'])))
print(fm.findfont(fm.FontProperties(family=['SimHei'])))
"
# 两者应指向同一字体；异常则重建沙箱镜像
cd docker/sandbox && docker build -t sandbox:latest . --no-cache
```

### 11.4 LLM 超时 / 503

```bash
docker compose ... logs api 2>&1 | grep -E "503|timeout|retry"
```

检查上游可用性、`config.yaml` 的 `max_retries` / `timeout_seconds`、沙箱与 API 的出网代理配置。

### 11.5 数据库连接耗尽

```bash
docker compose ... exec postgres psql -U postgres -d tbdatabase \
  -c "SELECT state, COUNT(*) FROM pg_stat_activity GROUP BY state;"
```

处理：终止长时间 idle 连接、确认 API 指向 PgBouncer、按需调整 `default_pool_size` / `max_client_conn`。

### 11.6 SSE 断流 / VNC 连不上

- 确认 Nginx `/api/` 已关闭缓冲、读写超时足够；
- 确认 upstream 使用一致性哈希（多副本下会话粘性）；
- WebSocket 升级头未被代理剥离；
- 修改 Nginx 配置后重建容器，而非仅 reload。

---

## 十二、安全加固

| 项目 | 措施 |
|---|---|
| 默认密钥 | 生产启动校验默认 `SECRET_KEY`、CORS 通配、OIDC 完整性，失败拒绝启动 |
| 密码 | 数据库/Redis/MinIO/Grafana 使用强密码；`.env` 不入库 |
| SSO | 配置真实 OIDC IdP；`SUPER_ADMIN_PHONE` 绑定管理员；按需关闭不安全 SSO |
| Docker Socket | API 挂载 `/var/run/docker.sock`，限制宿主访问与 API 权限 |
| 网络 | 仅 Nginx 对外；Postgres/MinIO 绑定 `127.0.0.1`；内部服务不暴露公网 |
| HTTPS | 生产优先 `prod-ssl.conf`；内网 HTTP 模式需明确 `ALLOW_INSECURE_SSO=true` |
| 限流 | Nginx 认证接口限流、上传 500m 限制、指标仅内网 |
| 沙箱 | 资源限制（内存/CPU/PID）、可选 API Token、网络隔离 |
| 本机节点 | 目录白名单、命令审批、高危命令拦截、只读模式、审批超时拒绝 |
| 凭证 | 数据库凭证加密；模型 API Key 加密存储在 `llm_models`，仅管理端写入且响应只回末四位提示串 |
| 权限与审计 | 管理端接口由 RBAC 路由策略统一校验动作码 + 作用域；页面码仅控前端入口，前台 `asset.*` 读写码做三态 UI 门控（不替代接口 ACL）；角色/授予/成员变更写 `authz_audit_events`；`PERMISSION_ENFORCE_MODE` 默认 `on`（`shadow` 仅观测，`off` 已退役） |

生产上线前逐项核对 [部署配置指南](../部署配置指南.md) 的检查清单。

---

## 十三、Swarm 多宿主（可选）

```bash
docker swarm init --advertise-addr <MANAGER_IP>
docker network create -d overlay --attachable web-app-overlay
docker stack deploy -c docker/docker-stack.yml web-app
```

前置条件：

- 所有可能运行沙箱的节点已具备 `sandbox:latest` 镜像（或私有仓库）；
- `.env` 设置 `SANDBOX_SCHEDULER_MODE=swarm` 与 `SANDBOX_SWARM_NETWORK=web-app-overlay`。

---

## 十四、常用命令速查

```bash
# 服务
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml down
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps

# 镜像
./docker/build.sh
docker images
docker image prune -f

# 调试
docker compose --env-file .env -f docker/docker-compose.yml exec api bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres psql -U postgres
docker compose --env-file .env -f docker/docker-compose.yml exec redis redis-cli

# 沙箱
./scripts/cleanup-sandbox.sh
docker ps -a --filter "label=sandbox"
```

---

## 十五、相关文档

| 文档 | 角色 | 内容 |
|---|---|---|
| [部署配置指南](../部署配置指南.md) | 运维/架构 | 部署与配置单一事实源 |
| [docker/README.md](../docker/README.md) | 运维 | 容器编排与安装 |
| [01-architecture-overview.md](./01-architecture-overview.md) | 架构师 | 架构总览 |
| [02-backend-development.md](./02-backend-development.md) | Python 工程师 | 后端开发指南 |
| [03-frontend-development.md](./03-frontend-development.md) | 前端工程师 | 前端开发指南 |
| [05-local-debugging.md](./05-local-debugging.md) | 全角色 | 本地调试指南 |
| [06-project-structure.md](./06-project-structure.md) | 全角色 | 项目结构参考 |
| [07-permission-framework.md](./07-permission-framework.md) | 运维/架构 | 权限框架、权限开关与审计排查 |
