# 集成测试（tests/integration）

需要真实 PostgreSQL 的集成用例，**不纳入默认 `pytest` 收集**（`pytest.ini` 的 `testpaths = tests/app`），
因此 `python -m pytest -q` 仍是纯单测基线；本目录用例需显式指定路径运行。

## 目录内容

| 文件 | 职责 |
|---|---|
| `test_drive_search_permissions.py` | 文件库搜索 SQL 的权限过滤：本人节点 / 直接共享 / 共享文件夹后代继承 / 未共享与他人节点不可见 / 正文 FTS 分支同样受权限约束 / 撤销共享即时失权 / limit 生效 |
| `test_org_rbac_flow.py` | 组织 / RBAC / 订阅链路：组织父行先于成员行落库、角色行先于角色权限行落库、组织订阅优先且权益不进入权限码；带随机后缀并在结束后按外键顺序清理 |

## 运行方式

用例从环境变量 `TEST_POSTGRES_URL` 读取连接串（SQLAlchemy asyncpg 方言）；未设置时跳过。

```bash
# 在 api/ 下（本地 docker 栈已启动 postgres，端口映射 127.0.0.1:5434）
TEST_POSTGRES_URL="postgresql+asyncpg://postgres:<POSTGRES_PASSWORD>@127.0.0.1:5434/tbdatabase" \
  .venv/bin/python -m pytest tests/integration/test_drive_search_permissions.py -q
```

- 连接串中的 `<POSTGRES_PASSWORD>` 取仓库根 `.env` 的 `POSTGRES_PASSWORD`，不要把真实密码写入任何文件。
- 用例启动时会 `create_all` 缺失的表（`checkfirst`），并在结束时回滚全部种子数据，不污染现有库。
- 固定使用 `it-owner` / `it-viewer` / `it-other-owner` 三个虚拟属主 id，节点 id 与名称带随机后缀，重复运行互不冲突。

## 依赖边界

- 只依赖 `app.infrastructure.persistence.*` 的 ORM/仓储实现与 SQLAlchemy，不启动 FastAPI、不访问对象存储。
- 不得把本目录用例移入 `tests/app`：默认基线要求零外部依赖。

## 验证

```bash
cd api
python -m pytest -q                                   # 单测基线
TEST_POSTGRES_URL=... python -m pytest tests/integration -q   # 集成用例
```
