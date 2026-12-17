# PgBouncer 连接池

API 与 PostgreSQL 之间的连接池代理，以 transaction 模式复用后端连接，避免多副本并发打爆 PostgreSQL `max_connections`。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `Dockerfile` | 非 root 运行 PgBouncer 镜像 |
| `entrypoint.sh` | 由环境变量生成 `userlist.txt` 与 `pgbouncer.ini` 后启动 PgBouncer |
| `pgbouncer.ini.tmpl` | 配置模板（`pool_mode=transaction`、连接池与认证参数） |

## 环境变量

- 连接信息：`DB_HOST` / `DB_USER` / `DB_PASSWORD` / `DB_NAME`
- 连接池：`POOL_MODE`（默认 `transaction`）、`DEFAULT_POOL_SIZE`（默认 50，Compose 可覆盖为 80）、`RESERVE_POOL_SIZE`（默认 20，Compose 可覆盖为 30）、`RESERVE_POOL_TIMEOUT`、`MAX_CLIENT_CONN`（默认 2000）
- 认证：`AUTH_TYPE`（默认 `plain`，配合 `userlist.txt`）

## 依赖边界

- 仅由 `docker/docker-compose.yml` 的 `pgbouncer` 服务使用；API 的 `SQLALCHEMY_DATABASE_URI` 应指向 `pgbouncer:5432`，不要直连 `postgres`。
- 生产必须替换默认数据库密码；`entrypoint.sh` 不在日志中输出明文凭据。

## 验证

```bash
docker compose --env-file .env -f docker/docker-compose.yml ps pgbouncer
docker compose --env-file .env -f docker/docker-compose.yml logs pgbouncer
```
