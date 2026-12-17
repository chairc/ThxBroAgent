# Docker 编排与安装部署

本目录是项目的容器编排与运行期配置中心：开发/生产 Compose、Nginx 网关、PgBouncer 连接池、MinIO 对象存储、SearXNG、监控栈、Swarm 编排与沙箱镜像均在此维护。

> 首次安装请按本文「快速开始」执行；完整的架构、SSO、配置项与故障排查见 [部署配置指南](../部署配置指南.md)。

## 目录结构

```
docker/
├── docker-compose.yml          # 基础编排：PostgreSQL / Redis / PgBouncer / API / api-migrate / Nginx / Sandbox / SearXNG
├── docker-compose.prod.yml     # 生产覆盖：新增 UI 容器、HTTPS 端口、资源限制、日志轮转、Redis 密码
├── docker-stack.yml            # Docker Swarm 多宿主部署编排
├── build.sh / build.ps1        # 构建指定镜像并按需重建容器（bash / PowerShell）
├── nginx/
│   ├── nginx.conf              # 主配置：连接数、gzip、限流、真实 IP、安全响应头
│   ├── conf.d/default.conf     # 开发站点配置（HTTP）
│   ├── conf.d/prod-http.conf   # 生产内网 HTTP 站点配置（80 直服）
│   ├── conf.d/prod-ssl.conf    # 生产 HTTPS 站点配置（80→301 + 443）
│   └── ssl/                    # 证书目录（HTTPS 模式）：fullchain.pem / privkey.pem
├── pgbouncer/
│   ├── Dockerfile              # 非 root 运行
│   ├── entrypoint.sh           # 由环境变量生成 userlist.txt 与 pgbouncer.ini
│   └── pgbouncer.ini.tmpl      # transaction 池模式模板
├── searxng/settings.yml        # SearXNG 引擎配置（profile 启用时挂载）
├── minio/                      # MinIO 对象存储配置说明与私有桶初始化脚本
│   ├── README.md               # 镜像/端口/凭据/预签名/备份说明
│   ├── init-bucket.sh          # 幂等创建私有桶并关闭匿名访问
│   └── certs/                  # 可选 TLS 证书目录(public.crt/private.key, 已忽略提交)
├── monitoring/                 # 可观测性栈（独立启动）：Prometheus + Grafana + node-exporter
└── sandbox/                    # Agent 执行沙箱镜像（FastAPI + Chromium + VNC + 文档工具链）
```

## 服务与端口

| 服务 | 容器端口 | 开发暴露 | 生产暴露 | 说明 |
| --- | --- | --- | --- | --- |
| nginx | 80 / 443 | `${API_PORT:-8000}:80` | 80、443、8000、3000 | 统一入口，token+IP 一致性哈希，SSE/WebSocket |
| api | 8000 | 仅容器网络 | 仅容器网络 | FastAPI，多副本（`deploy.sh` 默认 3） |
| api-migrate | — | 一次性 | 一次性 | Alembic 迁移 + 技能入库，成功后退出 |
| postgres | 5432 | `127.0.0.1:${POSTGRES_PORT:-5432}` | `127.0.0.1:5432` | pgvector/pgvector:pg15，数据卷 `postgres_data` |
| pgbouncer | 5432 | 仅容器网络 | 仅容器网络 | API 数据库连接统一经此代理 |
| redis | 6379 | 仅容器网络 | 仅容器网络 | 数据卷 `redis_data`，生产启用 `--requirepass` |
| minio | 9000 / 9001 | `${MINIO_BIND_IP:-127.0.0.1}:9000/9001` | 同左（按需限制来源） | 对象存储，私有桶+预签名；配置见 [minio/README.md](minio/README.md) |
| ui | 3000 | 本地 pnpm dev（:3000） | 经 nginx（宿主 3000） | 仅生产覆盖文件提供 |
| searxng | 8080 | profile 启用 | profile 启用 | 未启用时搜索仅走 DeepSeek Search（SearXNG 备选不可用） |
| sandbox | 8080 / 9222 / 5900 / 5901 | 动态 | 动态 | 由 API 按需创建会话级沙箱容器（镜像由 Compose `sandbox` 服务构建；可选 `SANDBOX_ADDRESS` 固定容器模式） |
| grafana | 3000 | `127.0.0.1:3001` | 可选 | 监控栈独立启动 |
| prometheus / node-exporter | 9090 / 9100 | 仅容器网络 | 仅容器网络 | 监控栈独立启动 |

> **环境端口对照**：开发 UI `3000`（本地 pnpm dev）/ API `8000` / PostgreSQL `5432`；生产 UI `3000` / API `8000` / PostgreSQL `5432`。

## 前置要求

- Linux 服务器（生产）或 Docker Desktop（开发），Docker Engine ≥ 27，Compose v2
- 仓库根目录存在 `.env`（Compose 在 `docker/` 子目录运行，**必须显式 `--env-file .env`**）
- 首次构建沙箱镜像较慢（镜像较大，依赖 Chromium/LibreOffice 等）
- 生产建议 ≥ 3 个 API 副本，并按实际内存核算沙箱预热池总量

## 快速开始

### 1. 准备环境变量

```bash
# 仓库根目录执行
cp .env.production.example .env   # 生产
# 或开发环境
cp .env.development.example .env
```

生产环境必须替换模板中的 `SECRET_KEY`、数据库/Redis 密码、SSO 凭据，并按实际域名修改 CORS、SSO 回调与 `COMPOSE_PROJECT_NAME`；模型密钥在管理端「模型供应商」录入并加密落库。`deploy.sh` 会在启动前校验默认密钥与必填项。

### 2. 开发环境（后端容器化，前端本地运行）

```bash
# 启动全部后端服务，3 个 API 副本
docker compose --env-file .env -f docker/docker-compose.yml up -d --scale api=3

# 或使用一键脚本（Windows / Linux）
./deploy.sh development
```

访问 `http://<host>:${API_PORT:-8000}/docs`，存活探针 `http://<host>:${API_PORT:-8000}/api/status/live`。

### 3. 生产环境（全栈容器化）

```bash
./deploy.sh production
# 等价于：
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --scale api=3
```

生产覆盖会：

- 新增 `ui` 容器（Next.js standalone），构建期注入 `NEXT_PUBLIC_API_BASE_URL=/api`
- Nginx 按 `NGINX_PROD_CONF` 挂载 `prod-http.conf` 或 `prod-ssl.conf`
- 所有服务 `restart: always`，日志轮转 50MB × 5，配置内存上限
- Redis 追加 `--requirepass`（密码取自 `.env`）

### 4. 验证

```bash
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps
curl -f http://127.0.0.1/api/status/live
curl -s http://127.0.0.1/api/auth/sso/config
```

HTTPS 模式下 80 端口应返回 301，443 可正常访问。

### 5. 初始化超级管理员（仅首次）

新库没有可用账号，且 OIDC 未配置时无法登录，需要先用一次性脚本创建本地超管（需先完成 `alembic upgrade head`，即 `api-migrate` 已成功退出）：

```bash
# 仓库根目录执行; --phone 可省略(默认取 SUPER_ADMIN_PHONE), 传空字符串表示不绑定手机号
docker compose --env-file .env -f docker/docker-compose.yml exec \
  -e BOOTSTRAP_ADMIN_PASSWORD='<强密码, 至少8位>' api \
  python scripts/bootstrap_admin.py --username admin --phone 139xxxxxxxx
```

说明：

- 脚本幂等：账号不存在则创建并设为 `super_admin` 且启用；已存在则提升/启用，重复执行不会报错。
- 默认不覆盖已有密码，需要重置时追加 `--reset-password`。
- 输出仅包含用户 id/用户名/角色，不包含密码或哈希；脚本不写入任何配置文件。
- 若手机号与用户名已分属两个账号，脚本会报错退出，需用 `--username`/`--phone` 指向同一账号。
- 生产环境创建完成后，建议在管理后台修改初始密码并配置真实 OIDC IdP。

## 镜像构建

```bash
# 构建全部基础服务镜像并重建容器
./docker/build.sh

# 仅构建并重建某个服务，构建后跟随日志
./docker/build.sh api --logs
./docker/build.sh sandbox
```

说明：

- `build.sh` 基于 `docker/docker-compose.yml`，可构建 `api` / `pgbouncer` / `sandbox` 等基础服务；`ui` 只在生产覆盖文件中定义，请用 `./deploy.sh production` 或 prod Compose 构建。
- 镜像内容未变化且容器运行中时会跳过重建；构建完成后自动清理悬空镜像。
- 容器通过 compose 标签（project / service / oneoff=False）解析实际容器 ID，不依赖固定容器名，避免重建期间出现临时名（`<旧容器短ID>_<原名称>`）时健康检查误判。
- `api/config.yaml` 通过 bind mount 挂载，修改后重启 API 容器即可生效，无需重建镜像。

## Nginx 模式

| 模式 | 启用方式 | 行为 |
| --- | --- | --- |
| 开发 HTTP | 默认 `default.conf` | 80 端口反代 API 与 UI，`/api/metrics` 仅内网 |
| 生产内网 HTTP | `.env` 设 `NGINX_PROD_CONF=prod-http.conf`、`ALLOW_INSECURE_SSO=true` | 80 直服，不做 HTTPS 跳转 |
| 生产 HTTPS | `NGINX_PROD_CONF=prod-ssl.conf`（默认） | 80→301，443 终止 TLS |

所有模式共用：

- `upstream api_backend` 使用 `hash $http_authorization$remote_addr consistent`，保证 SSE 会话粘性
- `/api/` 关闭缓冲、读写超时 86400s、支持 WebSocket（VNC/连接器）
- 认证接口独立限流，指标端点仅内网网段可访问
- 上传大小上限 500m

切换模式或修改证书后需重建 Nginx 容器（文件挂载为单文件，reload 可能仍读旧 inode）：

```bash
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --force-recreate nginx
```

## 数据库与连接池

- PostgreSQL 使用 `pgvector/pgvector:pg15`（记忆/知识库向量列依赖 vector 扩展），`max_connections=600`。
- `api-migrate` 在 API 启动前执行 `alembic upgrade head` 与 `python scripts/migrate_skills_to_db.py --drop-legacy-user-skills`，多副本下避免并发迁移。
- API 的 `SQLALCHEMY_DATABASE_URI` 必须指向 `pgbouncer:5432`，不要直连 `postgres`。
- PgBouncer 默认 `pool_mode=transaction`、`default_pool_size=80`、`reserve_pool_size=30`、`max_client_conn=2000`，均可通过 Compose 环境变量调整。

## 网络与 DNS

- 网络名随项目名变化：`${COMPOSE_PROJECT_NAME:-web-app}-network`，同一宿主机可并行部署多套实例。
- `api` / `api-migrate` 显式配置公网 DNS 与分流域名 `extra_hosts`，规避公司 DNS 污染和 SSO/OSS 域名解析漂移；修改后必须**重建 API 容器**才生效。
- 沙箱通过 Docker Socket 由 API 动态创建，需挂载 `/var/run/docker.sock`。

## 可观测性

```bash
# 必须在仓库根目录执行并显式指定根 .env
docker compose --env-file .env -f docker/monitoring/docker-compose.monitoring.yml up -d
```

- Prometheus 通过 Docker DNS 自动发现全部 `api` 副本，抓取 `/api/metrics`
- Grafana 仅绑定 `127.0.0.1:3001`，默认提供 agent 效率、治理、Bot 平台、Web 应用等大盘
- Linux 生产可同时启动 `node-exporter` 采集宿主机指标；Windows Docker Desktop 无法挂载宿主根，按需只启动 `prometheus` 与 `grafana`
- `GRAFANA_ADMIN_PASSWORD` 为必填项，未通过 `--env-file` 注入会导致启动失败

## Swarm 多宿主（可选）

```bash
docker swarm init --advertise-addr <MANAGER_IP>
docker network create -d overlay --attachable web-app-overlay
docker stack deploy -c docker/docker-stack.yml web-app
```

前置条件：所有可能运行沙箱的节点已具备 `sandbox:latest` 镜像（或私有仓库），`.env` 设置 `SANDBOX_SCHEDULER_MODE=swarm` 与 `SANDBOX_SWARM_NETWORK=web-app-overlay`。

## 常用运维

```bash
# 服务状态与日志
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml ps
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml logs -f --tail=100 api

# 扩缩容
docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d --scale api=5

# 修改 .env 后重建（restart 不会重读环境变量）
./deploy.sh production

# 手动执行迁移（通常不需要）
docker compose --env-file .env -f docker/docker-compose.yml run --rm api-migrate

# 清理沙箱
docker ps -a --filter "label=sandbox" --format '{{.Names}}' | xargs -r docker rm -f

# 数据备份（示例）
docker exec -t "$(docker compose --env-file .env -f docker/docker-compose.yml ps -q postgres)" \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup_$(date +%F).sql
```

## 注意事项

- 所有 `docker compose` 命令都应在仓库根目录执行，并带 `--env-file .env`；否则 `REDIS_PASSWORD`、`NGINX_PROD_CONF`、`API_PORT` 等会回落到默认值。
- 修改 `COMPOSE_PROJECT_NAME` 会改变容器、网络与卷名；沿用旧数据时请显式设为旧名称，并同步 `SANDBOX_NETWORK`、`SANDBOX_LABEL_PREFIX`。
- 停止服务前给 API 留出清理时间（`stop_grace_period: 30s`），避免预热沙箱成为孤儿容器。
- 生产 `.env` 包含数据库、SSO、LLM 等敏感信息，不要提交到版本库。
- 更多部署细节：[部署配置指南](../部署配置指南.md)；后端与前端说明见 [api/README.md](../api/README.md)、[ui/README.md](../ui/README.md)。
