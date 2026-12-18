# Alembic 数据库迁移目录

本目录是后端 API（`api/`）的数据库版本管理入口，基于 [Alembic](https://alembic.sqlalchemy.org/) 管理 PostgreSQL 表结构的演进。所有表结构变更都以“迁移脚本”的形式固化在 `versions/` 中，应用启动或部署时按版本链自动升级到最新结构。

> 相邻配置：`../alembic.ini`（运行参数）、`../app/infrastructure/persistence/`（按业务域组织的 SQLAlchemy ORM 模型）。

---

## 1. 目录结构与职责

```
api/
├── alembic.ini                 # 全局配置：脚本位置、数据库 URL、日志
└── alembic/
    ├── README                  # 本文档
    ├── env.py                  # Alembic 运行时入口（连接数据库、注入元数据）
    ├── script.py.mako          # 新迁移脚本的模板
    └── versions/
        ├── <revision>_<slug>.py  # 每个版本一个文件，按 down_revision 串成链
        ├── 0004registration_lifecycle.py  # 已验证联系方式与账户生命周期字段
        ├── 0005account_cleanup.py  # 注销恢复状态与到期清理租约字段
        ├── 0006legacy_email_contacts.py  # 存量邮箱回填为已验证联系方式
        ├── 0015authzconsolidation_authz_consolidation.py  # 权限目录面收敛、组织控制台页面码、退役无消费码
        ├── 0016authzdrivecodes_retire_library_codes.py  # 资料库配额改用 admin.drive.* 后退役 library.read/write
        ├── 0017authzaudit_add_authz_audit_events.py  # 授权审计事件表（append-only）
        ├── 0018authzversion_add_authz_version.py  # 用户授权快照版本列（权限缓存键版本化）
        ├── 0019orgownerfix_transfer_admin_owned_orgs.py  # 属主为管理员/超管的组织自动转移或删除（数据修复，downgrade 空操作）
        ├── 0020permissionsorgread_admin_permissions_org_read.py  # 新增 admin.permissions.org.read（角色管理查看组织角色权限）
        ├── 0021adminmodulepermissions_admin_module_permissions.py  # 新增系统管理模块动作码并重命名 admin.content.write
        ├── 0022modelreleasepermissions_model_release_permissions.py  # 新增 admin.model.* / admin.releases.*（从 admin.settings.* 拆分）
        ├── 0023assetfrontendpermissions_asset_frontend_permissions.py  # 新增前台 asset.* 权限码、恢复 asset.bot.write 并补齐默认角色授予
        ├── 0024plancredits_plan_credits.py  # 积分额度授予/流水表、plans.scope 与 signup_gift 种子计划
        ├── 0025planuuid_plan_uuid.py  # 计划主键改 UUID（plans.uuid / plan_entitlements.plan_uuid / subscriptions.plan_uuid），额度表 plan_key 值同步转换
        ├── 0026creditdecimal_credit_decimal.py  # 积分额度/流水金额字段改为 numeric(14,2)，支持两位小数积分
        └── 0027turnusage_turn_usage.py  # 每轮对话 token 统计与扣费明细表（用户/组织维度、缓存 token、分段扣减明细）
```

| 文件/目录 | 作用 |
| --- | --- |
| `env.py` | 读取配置与数据库地址，绑定 `Base.metadata`，执行离线/在线迁移 |
| `script.py.mako` | `alembic revision` 生成新脚本时套用的模板（含 `upgrade()` / `downgrade()`） |
| `versions/` | 迁移版本库，文件名格式为 `<revision>_<slug>.py`，**只追加、不改写历史** |
| `../alembic.ini` | `script_location`、默认 `sqlalchemy.url`、日志配置 |

---

## 2. 实现方式

### 2.1 配置加载（`alembic.ini`）

- `script_location = %(here)s/alembic`：脚本目录相对 ini 文件定位。
- `prepend_sys_path = .`：把当前工作目录加入 `sys.path`，因此命令需在 `api/` 目录下执行（或容器内的 `/app`）。
- `env.py` 通过 `models_registry.import_all_models()` 按 `.models` 子包自动发现并导入 ORM 模型，新增业务域模型无需手工维护导入清单。
- `sqlalchemy.url` 提供兜底数据库地址；实际运行时通常由环境变量覆盖。

### 2.2 运行时入口（`env.py`）

1. 从 `app.infrastructure.persistence.base` 导入 `Base`，调用 `app.infrastructure.persistence.models_registry.import_all_models()` 注册全部 ORM 模型，并设置 `target_metadata = Base.metadata`，`--autogenerate` 依赖它对比 ORM 模型与真实库结构。
2. 优先读取环境变量 `SQLALCHEMY_DATABASE_URI`；由于 Alembic 使用同步驱动，会把 `+asyncpg` 替换为 `+psycopg2`（应用运行期是 asyncpg，迁移期是 psycopg2）。
3. 未提供环境变量时，退回 `alembic.ini` 中的默认 URL。
4. 调用 `fileConfig(..., disable_existing_loggers=False)` 加载日志配置，避免禁用 `app.*` 已存在的子 logger（否则应用日志/指标快照会被静默丢弃）。
5. 根据 `context.is_offline_mode()` 选择：
   - **online**：真实连接数据库并执行迁移（默认）。
   - **offline**：只生成 SQL 文本（`alembic upgrade head --sql`）。

### 2.3 版本链（`versions/`）

每个脚本包含四个标识：

```python
revision: str = "xxxxxxxxxxxx"        # 当前版本号
down_revision: ... = "yyyyyyyyyyyy"   # 父版本；根版本为 None
branch_labels: ... = None             # 分支标签（本项目未使用）
depends_on: ... = None                # 跨分支依赖（本项目未使用）
```

- 版本之间通过 `down_revision` 形成**单链**，`alembic heads` 只会有一个 head。
- `upgrade()` 负责向前变更，`downgrade()` 负责回滚；新脚本默认由 `script.py.mako` 渲染。
- 本项目版本号采用可读的递增序列（如 `0001baseline`、`0019orgownerfix`），而不是完全随机的哈希，便于人工判断先后顺序；**最终顺序仍以 `down_revision` 链为准**。

### 2.4 脚本编写约定

- **幂等**：建表/加列前用 `sqlalchemy.inspect` 检查是否存在；数据回填使用 `ON CONFLICT DO NOTHING` 等可重跑写法。部署链路会在多个位置执行 `upgrade head`，幂等是硬要求。
- **只追加历史**：已合入的迁移脚本不要修改；结构修复应新增一个 revision。
- **PostgreSQL 特性**：JSONB、`CURRENT_TIMESTAMP`、部分索引等直接使用 `sqlalchemy.dialects.postgresql`。
- **回滚可用**：`downgrade()` 尽量与 `upgrade()` 对称；无法无损回滚的数据变更需在脚本 docstring 中说明。
- **ORM 同步**：迁移脚本对应的模型应位于 `app/infrastructure/persistence/<业务域>/models/`；`models_registry.import_all_models()` 会按 `.models` 包路径自动导入全部模型（`Base.metadata` 只包含已导入的模型，否则 `--autogenerate` 看不到该表）。

---

## 3. 项目中的执行链路

迁移在以下位置被触发，均执行 `alembic upgrade head`（幂等）：

| 触发点 | 位置 | 说明 |
| --- | --- | --- |
| 独立迁移服务 | `docker/docker-compose*.yml` 的 `api-migrate` | 在 API 副本启动前完成迁移，避免多副本并发迁移竞态 |
| 应用生命周期（可选） | `api/app/bootstrap/lifecycle.py` | 仅当 `RUN_DB_MIGRATION_ON_STARTUP=true` 时执行，迁移后重新执行 `setup_logging()` 恢复被 `alembic.ini` 覆盖的日志级别 |
| 本地开发脚本 | `api/dev.sh` | 本地热重载启动 uvicorn 前先执行 `alembic upgrade head` |

> `api/run.sh` 不再执行迁移（容器部署由 `api-migrate` 负责）；MCP/A2A 配置种子化等数据初始化不属于迁移，位于应用启动逻辑中，不在本目录处理。

---

## 4. 常用命令

以下命令均在 `api/` 目录执行（或进入 API 容器执行）。

```bash
# 查看当前数据库版本 / 最新 head / 历史
alembic current
alembic heads
alembic history --verbose

# 升级到最新（幂等，部署链路使用）
alembic upgrade head

# 前进/回退一个版本
alembic upgrade +1
alembic downgrade -1

# 基于 ORM 模型与数据库差异生成迁移脚本（需连得上数据库）
alembic revision --autogenerate -m "add xxx column"

# 生成空脚本，手写复杂变更（数据回填、索引重建等）
alembic revision -m "backfill xxx"

# 只输出 SQL，不执行（离线审查/交付 DBA）
alembic upgrade head --sql

# 指定数据库地址（覆盖 alembic.ini）
SQLALCHEMY_DATABASE_URI=postgresql+asyncpg://user:pass@host:5432/db alembic upgrade head
```

Docker 部署环境：

```bash
# 查看/执行迁移（api 容器内）
docker compose --env-file .env -f docker/docker-compose.yml exec api alembic current
docker compose --env-file .env -f docker/docker-compose.yml exec api alembic upgrade head

# 生成迁移脚本（容器内，需挂载代码或重新构建镜像）
docker compose --env-file .env -f docker/docker-compose.yml exec api \
  alembic revision --autogenerate -m "描述"
```

---

## 5. 新增一次结构变更的标准流程

1. 修改 `api/app/infrastructure/persistence/<业务域>/models/` 下的 SQLAlchemy 模型；新模型需放在 `models` 子包路径下供 `models_registry.import_all_models()` 自动导入。
2. 在 `api/` 下确认 `SQLALCHEMY_DATABASE_URI` 指向可连接的 PostgreSQL。
3. 执行 `alembic revision --autogenerate -m "简明描述"`，生成脚本。
4. **人工审查**脚本：表名/列类型/默认值/索引/约束是否符合预期，删除误检出的无关差异。
5. 补充幂等保护与 `downgrade()`，必要时增加数据回填。
6. 在测试库执行 `alembic upgrade head`，再执行 `alembic downgrade -1` 验证回滚。
7. 提交模型与迁移脚本；部署时由 `api-migrate` 自动升级（本地 `RUN_DB_MIGRATION_ON_STARTUP=true` 或 `dev.sh` 也会执行）。

---

## 6. 注意事项

- 迁移脚本是**生产 schema 的历史记录**，禁止修改已发布的 revision 内容或删除脚本。
- 多个 API 副本同时启动时，依赖 `api-migrate` 先完成迁移；不要在业务代码中并发执行 DDL。
- 生产环境执行 `downgrade` 前必须确认数据可回滚并做好备份。
- `--autogenerate` 只是辅助：它不会识别列重命名、数据迁移、部分索引表达式等，需手工补全。
- 若发现 `alembic heads` 出现多个 head，说明版本链分叉，应新增合并 revision（`alembic merge`）后再升级。
- `0025planuuid` 的 `downgrade` 对已知种子计划还原原始 `key`（`free`/`pro`/`max`/`ultra`/`signup_gift`），其余计划回写 UUID 的 32 位 hex，再次 `upgrade` 时可还原原 UUID；`credit_grants`/`credit_ledger.plan_key` 同步在 UUID 与旧 key 间转换。
