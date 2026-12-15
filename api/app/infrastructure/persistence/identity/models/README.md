# infrastructure/persistence/identity/models

用户、组织、角色权限、授权审计与第三方登录 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── authz_audit.py  # 授权审计事件ORM模型（append-only）
├── identity_provider.py  # 第三方平台配置ORM模型
├── organization.py  # 组织与组织成员ORM模型
├── permission.py  # 权限码ORM模型
├── role.py  # 角色、角色权限与用户角色授予ORM模型
├── user_identity.py  # 用户第三方绑定ORM模型
├── user_contact.py  # 已验证联系方式ORM模型
└── user.py  # 用户ORM模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `authz_audit.py` | `authz_audit_events` 表映射与 `AuthzAuditEventModel.to_domain` 转换（只追加、无更新/删除） |
| `identity_provider.py` | `identity_providers` 表映射，secret 密文列 |
| `organization.py` | `organizations` / `organization_members` 表映射与领域转换 |
| `permission.py` | `permissions` 表映射（权限码为 `<resource>.<action>`） |
| `role.py` | `roles` / `role_permissions` / `user_roles` 表映射；`roles.scope` 区分平台身份角色（`platform`，`key` 与 `users.role` 同名）与组织角色/模板（`organization`），系统角色唯一索引为 `(scope, key)`；`user_roles` 为授予唯一权威源，含平台级与组织级部分唯一索引 |
| `user_identity.py` | `user_identities` 表映射与领域转换 |
| `user_contact.py` | `user_contacts` 表映射、唯一所有权约束与领域转换 |
| `user.py` | 用户ORM模型，含认证版本、授权快照版本（`authz_version`，仅由仓储递增）、注销生命周期、清理租约与 `assistant_style` JSONB 偏好列 |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/identity/README.md](../README.md)
