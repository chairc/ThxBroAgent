# interfaces/http/authz

管理端接口的 RBAC 鉴权执行层。把"HTTP 方法 + 路径模板"映射到权限码，
作为管理端唯一授权闸门执行；平台作用域与组织作用域分别计算有效权限。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `policy.py` | `PermissionPolicy` 与 `ROUTE_POLICIES` 策略表；`resolve_policy` 按方法与路由模板查表；`ADMIN_PREFIX_EXEMPTIONS` 声明管理前缀下的用户自助路由；`is_admin_prefixed_path` / `is_admin_route_exempt` 供默认拒绝判定 |
| `enforcer.py` | `enforce_route_permission` 全局依赖：灰度、超管直通、组织作用域、成员校验、有效权限码计算（经 `AuthzSnapshotService` 解析，可选版本化快照）；`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY=on` 时拒绝管理前缀下未分类路由 |

## 关键约定

- 策略表路径不含 `/api` 前缀；运行时由 `resolve_policy` 自动剥离。
- 无策略的路由默认放行；公开路由（auth/status/public/webhook/internal/metrics）不得登记策略。
- 前台业务页面的 `asset.*` 权限码（任务 / 自动化 / 资料库 / 技能 / Bot / MCP / A2A，迁移 0023）按方案 A 仅用于前端 UI 门控，不登记 `ROUTE_POLICIES`；业务接口仍由登录态 + owner / ACL 与服务层不变量校验，详见 `.specs/FRONTEND_GUIDE.md` §3.3.3。
- 管理前缀（`/admin/**`、`/app-config/**`）下的路由必须"有策略"或"在 `ADMIN_PREFIX_EXEMPTIONS` 中"；`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY` 打开后未分类路由按 403 拒绝（`shadow` 只记 `unregistered_admin_route`），超级管理员与豁免路由不受影响。
- `PERMISSION_ENFORCE_MODE` 默认 `on`；`shadow` 保留用于灰度观察；`off` 已退役，配置为 `off` 或非法值时按 `on` 处理（fail-closed）。
- 先执行仍存在的功能开关守卫（`require_subscription_plan_enabled` / `require_drive_admin_enabled` / `require_bot_registry_enabled`），保留"关闭即 404"。
- 超管（`users.role=super_admin`）直接放行；平台管理员必须命中平台角色权限码。
- 不可委派能力按路由声明：`SUPER_ADMIN_ONLY_ROUTES` 中的策略带 `super_admin_only`，非超管即使持有同码也被拒绝；集合与策略标记由覆盖测试断言一致。组织列表（`GET /admin/organizations`）按 `admin.organizations.read` 判定，不在此集合。
- 系统管理模块使用独立平台动作码：`admin.organizations.read`、`admin.skill.*`、`admin.bot.*`、`admin.mcp.*`、`admin.a2a.*`、`admin.server.overview.read`、`admin.tools.read`、`admin.model.*`、`admin.releases.*`、`admin.content.governance.*`、`admin.content.review.*`、`admin.asset.overview.read`、`admin.asset.orphans.*`；MCP / A2A 服务配置与资产总览 / 孤儿资产已移出超管专属名单，由对应读写码委派；模型供应商与桌面版本管理分别从 `admin.settings.*` 拆分为 `admin.model.read/write`、`admin.releases.read/write`（迁移 0022）；`admin.content.write` 已重命名为 `admin.content.governance.write`。
- 平台管理员跨组织只读查看：`platform_admin_readonly` 标记的组织 GET 路由（组织详情/成员/用户/角色列表）对 `role=admin` 免成员关系与组织权限码；声明 `platform_admin_code` 时仍须持有该平台码（组织管理路由要求 `admin.organizations.read`）。写方法不适用，仍按成员关系拒绝。服务层 `require_organization_access` 同步放行平台管理员读取。
- 组织作用域优先取路径 `org_id`，其次查询参数，最后请求头 `X-Org-Id`；并校验 active 成员关系。
- 平台作用域不并入组织内授予，避免组织自定义角色放大平台接口。
- 有效权限码由 `AuthzSnapshotService` 解析：`AUTHZ_REDIS_CACHE_ENABLED=on` 时读取按 `users.authz_version` 版本化的快照（TTL 30 秒），Redis 异常回源数据库；数据库异常仍 fail-closed 返回 503。
- 资料库配额管理（`/admin/drive/*`）使用 `admin.drive.read/write`，不复用业务资料库权限码；平台管理员按码访问（超管直通），全局默认配额与单用户配额使用同一组码。
- 平台角色 CRUD（`POST /admin/roles`、`PUT|DELETE /admin/roles/{role_id}`）按 `admin.roles.write` 判定，非超管写入受自身平台有效权限码子集限制；`super_admin` 角色只读，平台角色授予（`PUT /admin/users/{user_id}/roles`）仍为超管专属。
- 403 不回显所需权限码；日志记录 `required` 与 `reason`，并按 `authz_denials_total{mode,reason}` 计数（shadow 与 on 分开），便于告警与灰度对比。
- 新增管理路由必须同步登记策略；`tests/app/interfaces/endpoints/test_permission_policy_coverage.py` 会断言覆盖。

## 权限架构总览

- **职责边界**：本层只回答"能否进入管理页面 / 点击管理按钮 / 调用管理接口"；业务对象归属、分享、服务授权与配额仍由应用服务的 ACL / 订阅判定，动作码不能绕过。
- **码体系**：动作码 `<resource>.<action>`；页面码 `page.admin.*`（平台）与 `page.organization.*`（组织）。目录元数据带 `surface`（`admin` / `organization` / `business` / `retired`），组织目录服务端白名单剔除平台码；退役码不再出现在目录、模板与前端。
- **执行链路**：`AuthMiddleware`（JWT / `auth_version` / 单请求用户复用）→ 功能开关守卫（关闭即 404）→ 本层策略校验 → 路由处理器（业务不变量 + 审计）。
- **组织控制台**：`/api/organization/**` 独立于 `/admin/**`，仅组织作用域权限码 + active 成员校验；`ORGANIZATION_CONSOLE_ENABLED` 关闭时全部 404。
- **授权审计**：角色 / 授予 / 成员变更与订阅取消（`subscription.cancel`）与业务同事务写 `authz_audit_events`；平台 `GET /admin/authz-audit` 按 `admin.audit.read`（只读分页查询，超管直通，当前无独立前端页面），组织 `GET /organization/organizations/{org_id}/authz-audit` 按 `org.audit.read` 并强制按组织过滤。
- **权限快照**：`users.authz_version` 随授权变更同事务递增；快照键版本化、TTL 30 秒；`AUTHZ_REDIS_CACHE_ENABLED` 默认关闭，Redis 异常回源，数据库异常 503。
- **运维开关**：`PERMISSION_ENFORCE_MODE`、`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY`、`ORGANIZATION_CONSOLE_ENABLED`、`AUTHZ_REDIS_CACHE_ENABLED`、`AUTHZ_AUDIT_REQUIRED`；关闭态均有与现状一致的断言测试。

## 依赖与边界

- 只依赖 `core`、`domain` 与既有 UoW/依赖；不直接访问数据库会话或外部客户端。
- 管理端已无旧身份守卫：`users.role` 只用于超管直通与业务不变量（如超管账户保护），动作许可全部由本层判定；组织路由由组织权限码 + 成员关系校验。
- 不在此层做业务归属判断（本人资源、组织资产归属仍由应用服务负责）。

## 验证

```bash
cd api
python -m pytest tests/app/interfaces/endpoints/test_permission_policy_coverage.py -q
python -m pytest tests/app/interfaces/endpoints/test_permission_enforcer_modes.py -q
```
