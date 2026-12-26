# 后端单元测试（tests/app）

默认 `pytest` 收集范围（`pytest.ini` 的 `testpaths = tests/app`），不依赖真实 PostgreSQL / Redis / 对象存储。按 `app/` 的分层与业务域组织，并在子目录内维护各自的 README。

## 目录内容

| 路径 | 覆盖内容 |
| --- | --- |
| `application/` | 应用层用例编排（各业务域子目录） |
| `domain/` | 领域模型、纯函数与提示词门禁 |
| `infrastructure/` | 外部适配器、持久化仓储与存储 |
| `interfaces/` | HTTP 端点契约、权限执行器、中间件与 i18n |
| `bootstrap/` | 部署相关配置模型、运行期配置来源读取（config.yaml/环境变量/experiments.yaml） |
| `core/` | 进程配置、i18n 目录、功能开关模式 |
| `test_architecture_boundaries.py` | 架构边界守护：反向依赖、核心层依赖约束（仅允许经 domain.ports 访问端口）、领域框架导入与接口层基础设施导入只减不增 |
| `test_authz_migration_contract.py` | 权限相关迁移契约（权限码 / 角色授予 / downgrade 一致性） |

## 约束

- 新逻辑必须有单测；契约相关改动需有开关开/关或旧载荷兼容断言。
- 不跳过、不删除既有测试来让门禁通过。
- 需要真实 PostgreSQL 的用例放 `tests/integration/`，不纳入默认收集。

## 验证

```bash
cd api
python -m pytest -q
```
