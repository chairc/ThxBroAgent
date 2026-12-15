# application/organization

组织控制台应用层：只承接组织作用域用例（组织信息、成员、组织角色与权限目录）。

## 目录结构

```text
organization/
├── __init__.py  # 包入口
└── service.py  # OrganizationConsoleService
```

## 模块

| 文件 | 职责 |
| --- | --- |
| `service.py` | `OrganizationConsoleService` 门面：复用 `OrganizationAdminService` 与 `AccessAdminService`（同一套领域规则与 UoW），不经过 `AdminService` 门面，不复制 CRUD；候选用户查询透传 `search` 与 `exact`（用户名或手机号精确匹配）查询参数 |

## 边界

- 面向 `/api/organization/**`，与 admin HTTP 契约完全独立。
- 组织权限码只暴露 `org.*` 与业务资源码；平台管理码由服务端白名单剔除。
- 授权判定仍由 `interfaces/http/authz` 的组织作用域策略 + 成员关系承担，本层不重复鉴权。

## 验证

```bash
cd api
python -m pytest tests/app/interfaces/endpoints/test_organization_console_routes.py -q
```
