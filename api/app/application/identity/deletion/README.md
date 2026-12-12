# application/identity/deletion

自助账号注销、恢复期撤销与 30 天到期物理清理。

> 目录形态：能力型｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
deletion/
├── __init__.py  # 包入口
├── service.py  # 注销影响预览、再验证、冻结、恢复与管理员复核
└── cleanup.py  # 到期账户清理 worker（原子领取、对象存储优先、有界重试）
```

## 模块与入口

- `AccountDeletionService`：
  - `preview` 汇总资产影响与可用再验证方式；
  - `request_challenge` / `request_recovery_challenge` 发送注销与恢复验证码；
  - `request_deletion` 再验证后处置资产、冻结账户、递增 `auth_version`、写入 30 天期限；
  - `cancel_deletion` / `admin_cancel` 恢复期内撤销；`list_pending` 提供脱敏待注销列表。
- `AccountCleanupService.run_once`：按 `deletion_due_at` 原子领取到期账户，先删对象存储文件，再单事务清理个人数据；失败后保留一个租期的冷却时间，再重试冻结账号。

## 依赖

- 跨业务域：`admin`（资产影响与处置）、`errors`
- 领域层：是（User、UserContact、AccountCleanupRepository）
- 基础设施：经端口注入（UoW、FileStorage）
- 核心配置：无

## 使用方

`app/bootstrap/wiring/identity.py`、`app/bootstrap/lifecycle.py`、`app/interfaces/http/identity/account_deletion_routes.py`、`app/interfaces/http/admin/admin_deletion_routes.py`、`tests/app/application/identity/test_account_deletion_service.py`、`tests/app/application/identity/test_account_cleanup_service.py`

## 扩展指引

- 新增需要清理的用户资产时，同步更新 `domain/identity/repositories/account_cleanup_repository.py` 端口契约与 `infrastructure/persistence/identity/repositories/db_account_cleanup_repository.py` 的删除顺序，并在 spec 偏差记录中说明。
- 对象存储删除必须保持幂等；失败时不要提前删除数据库行。

`service.py` 在暂停自动化之前完成一次性验证，持锁后复核已验证地址是否仍一致，变更时走既有补偿。

`cleanup.py` 合并已删会话文件，先确认注销提交再移除待清理索引。Redis 必须保留这些集合至清理完成。
