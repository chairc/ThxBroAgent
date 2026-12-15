# interfaces/http/organization

组织控制台 HTTP 层（独立于 admin 体系）。

## 目录结构

```text
organization/
├── __init__.py  # 包入口
├── router.py  # /api/organization 路由（14 个端点，含授权审计）与功能开关 404 守卫
└── schemas.py  # 组织控制台请求 / 响应模型（不引用 admin schema）
```

## 关键约定

- 路由前缀 `/organization`；`ORGANIZATION_CONSOLE_ENABLED=off`（默认）时全部 404。
- 除 `GET /organization/organizations`（自助列出可管理组织）外，全部登记组织作用域策略：
  `org.read` / `org.write` / `org.member.invite` / `org.user.write` / `org.member.remove` / `org.role.manage` / `org.audit.read`。
- `GET /organization/organizations/{org_id}/authz-audit` 强制按当前组织过滤，查询动作写安全日志。
- `GET /organization/organizations/{org_id}/candidates` 支持 `search` 关键词模糊搜索与 `exact` 用户名/手机号精确匹配。
- 请求 / 响应模型独立定义在 `schemas.py`；字段语义与 `/admin/organizations/**` 对齐，但类型不复用 admin schema。
- 权限目录由服务端白名单过滤，永不返回 `admin.*` / `page.admin.*` 平台码。

## 验证

```bash
cd api
python -m pytest tests/app/interfaces/endpoints/test_organization_console_routes.py -q
```
