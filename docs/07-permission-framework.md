# 权限框架指南 — 全角色

> **文档角色**: 架构师、后端、前端
> **适用读者**: 后端 / 前端 / 运维 / 权限维护者
> **版本**: 1.1.0 | **更新日期**: 2026-12-17

> 上位硬约束见 [.specs/CONSTITUTION.md](../.specs/CONSTITUTION.md) §2.2 与 [.specs/FRONTEND_GUIDE.md](../.specs/FRONTEND_GUIDE.md) §3。
> 本文是权限框架的实现与维护指南；代码权威来源：
> `api/app/interfaces/http/authz/policy.py`、`api/app/interfaces/http/authz/enforcer.py`、
> `api/app/domain/identity/services/access_resolver.py`、
> `ui/src/components/admin/admin-navigation.ts`、`ui/src/components/admin/user-center-nav.ts`、`ui/src/components/organization/organization-navigation.ts`、
> `ui/src/hooks/use-asset-permission.ts`、`ui/src/lib/access/frontend-route-access.ts`。
> 文档与代码不一致时以代码为准，并同步修订本文。

---

## 一、定位与基本模型

权限框架是管理端接口与页面入口的**唯一授权体系**，回答"能否进入管理页面 / 点击管理按钮 / 调用管理接口"；业务对象归属、分享、服务授权与订阅权益仍由应用服务的 ACL / 业务不变量判定，动作码不能绕过这些检查。

核心模型为 **RBAC + 双作用域（platform / organization）+ 页面码**：

| 概念 | 说明 | 位置 / 示例 |
|---|---|---|
| 平台身份 | `users.role`：`super_admin` / `admin` / `user` | `domain/identity/models/user.py` |
| 动作码 | 资源动作许可，`<resource>.<action>`；如 `admin.users.write`、`org.role.manage` | `permissions` 表 |
| 页面码 | `page.admin.*`（平台管理端）与 `page.organization.*`（组织控制台） | 前端导航配置 |
| 作用域 | `platform` 与 `organization` 隔离 | `access_resolver.py` |
| 角色 | 权限码集合；`roles.scope` 区分平台身份角色与组织角色/模板 | `roles` 表 |
| 授权 | 用户在某个作用域拥有某角色；`org_id` 为空为平台级授予 | `user_roles` 表 |
| 组织成员 | 成员身份与组织内角色分离；组织接口要求 active 成员关系 | `organizations` / `organization_members` |
| 权限作用面 | 按前缀分为 `admin` / `organization` / `business` | `resolve_permission_surface` |

权限码按作用面隔离：

- `page.admin.*`、`admin.*` → `admin` 面（平台管理面）；
- `page.organization.*`、`org.*` → `organization` 面；
- 其余（`asset.*`、`billing.*`、业务资源码等）→ `business` 面。

组织权限目录只返回非 `admin` 面；普通用户（含组织 owner/admin）即使被误授予 `admin` 面权限码也会在解析时被剔除。

---

## 二、数据模型与迁移

权限相关表由迁移 `0010`–`0023` 演进，当前核心表：

| 表 | 说明 |
|---|---|
| `users` | 平台身份 `role`、授权快照版本 `authz_version`、当前组织 `active_org_id` 等 |
| `permissions` | 权限码目录：`code`、`resource`、`action`、`category`、名称/描述、是否内置 |
| `roles` | 角色：`scope`（`platform` / `organization`）、`org_id`、`key`、`name`、`is_system`；系统角色唯一索引 `(scope, key)` |
| `role_permissions` | 角色 → 权限码集合 |
| `user_roles` | 用户角色授予的唯一权威源；含平台级与组织级部分唯一索引；授予变更同事务递增目标用户 `authz_version` |
| `organizations` / `organization_members` | 组织与成员身份；成员状态区分 `active` / `suspended` |
| `authz_audit_events` | 授权审计事件（append-only），记录操作者、目标与脱敏变更摘要 |

相关迁移：

- `0010userorgrbac`：用户/组织/RBAC 基础表；
- `0011platformrole`：平台角色；
- `0012permissionenforce`：权限执行开关；
- `0014permissionsystem`：权限系统 v2 与权限目录；
- `0015authzconsolidation`：权限目录面收敛、组织控制台页面码、退役无消费码；
- `0016authzdrivecodes`：资料库配额改用 `admin.drive.*` 并退役旧 `library.read/write`；
- `0017authzaudit`：授权审计事件表；
- `0018authzversion`：用户授权快照版本列；
- `0019orgownerfix`：属主为管理员/超管的组织数据修复；
- `0020permissionsorgread`：新增 `admin.permissions.org.read`（角色管理查看组织角色权限目录）；
- `0021adminmodulepermissions`：新增系统管理模块动作码（`admin.organizations.read`、`admin.skill.*`、`admin.bot.*`、`admin.mcp.*`、`admin.a2a.*`、`admin.server.overview.read`、`admin.tools.read`、`admin.asset.*` 等），`admin.content.write` 重命名为 `admin.content.governance.write`；
- `0022modelreleasepermissions`：从 `admin.settings.*` 拆出 `admin.model.read/write` 与 `admin.releases.read/write`；
- `0023assetfrontendpermissions`：新增前台 `asset.*` 读写码（任务/任务总览/自动化/知识库/文件库/技能/Bot），恢复 `asset.bot.write`，补齐平台与组织默认角色授予并递增用户 `authz_version`。

---

## 三、权限解析与作用域隔离

有效权限由领域纯函数 `domain/identity/services/access_resolver.py` 计算，**计划权益不参与权限计算**（计划不是角色）。

### 3.1 解析口径

- **超级管理员**：接口鉴权直接直通；预览用 `resolve_effective_permission_codes` 取全量权限码。
- **平台作用域**：平台身份角色（`roles.scope=platform` 且 `key == users.role`）的权限码 ∪ 平台级授予（`user_roles.org_id IS NULL`）；**不并入任何组织内授予**。
- **组织作用域**：非 `asset.*` 码 = 平台角色码 ∪ 平台级授予 ∪ 目标组织内授予（`user_roles.org_id == 目标组织`），仅合并目标组织；**asset 码** = 目标组织授予的 `asset.*` ∩ 平台内置 `user` 角色勾选的 `asset.*`（平台上限），平台角色/平台级授予的 asset 码不直接并入组织作用域。用户无有效组织时按平台作用域恢复平台级资产权限。
- **普通用户过滤**：`users.role = user`（含组织 owner/admin）恒剔除 `page.admin.*` / `admin.*` 平台管理面权限码。
- **可管理组织**：`resolve_manageable_org_ids` 解析用户以 `owner` / `admin` 角色加入的组织集合。

### 3.2 权限快照缓存

鉴权路径通过 `AuthzSnapshotService.resolve_scoped_codes` 解析权限（cache-aside）：

- 键：`authz:v1:{user_id}:v{authz_version}:{scope}:{org_id|none}`，TTL 30 秒；
- 版本化：角色/权限/授予/成员变更与业务同事务递增目标用户的 `authz_version`，旧快照自然失效；
- 降级：Redis 异常由缓存适配器吞掉并回源数据库；数据库异常向上抛出，由执行器 fail-closed 返回 503；
- 观测：`authz_snapshot_cache_total{result=hit/miss/read_error/write_error}`、`authz_permission_resolve_total{source=cache/database}`。

---

## 四、后端执行链路

### 4.1 唯一授权闸门

`interfaces/http/authz/enforcer.py` 的 `enforce_route_permission` 以 `APIRouter` 级全局依赖挂在所有 HTTP 路由上，**管理端不得新增 `require_admin` / `require_super_admin` 等身份守卫**，也不得绕过该执行器。

执行顺序：

1. 解析策略：`resolve_policy(method, route)` 将路由路径（去掉 `/api` 前缀）与请求方法匹配到 `ROUTE_POLICIES`；`HEAD` 回退匹配 `GET`；WebSocket 连接直接跳过。
2. 无策略路由：
   - 非管理前缀路由（业务接口等）直接放行，由服务层归属 / ACL 判定；
   - `/admin/**`、`/app-config/**` 管理前缀下未登记策略的路由，交给默认拒绝逻辑：`AUTHZ_ADMIN_ROUTE_DEFAULT_DENY=on` 时拒绝（`shadow` 只记录 `unregistered_admin_route`，超管与 `ADMIN_PREFIX_EXEMPTIONS` 豁免路由不受影响）；关闭时保持"未登记即放行"。
3. 先执行仍存在的功能开关守卫（`require_subscription_plan_enabled` / `require_drive_admin_enabled` / `require_bot_registry_enabled`），保留"关闭即 404"，避免权限判定先返回 403 泄露路由存在性。
4. 加载当前用户；未认证返回 401。
5. `super_admin` 直接放行。
6. 命中 `super_admin_only` 策略的非超管被拒绝（失败原因 `super_admin_only`）。
7. 组织路由带 `platform_admin_readonly` 且请求者为 `admin` 时放行（仅组织只读 GET 路由使用，写方法不适用）。
8. 组织作用域解析目标组织：路径参数 `org_id` > 查询参数 `org_id` > 请求头 `X-Org-Id`；缺失时按模式返回 400（`shadow` 记录后放行）。
9. `membership=True` 时校验当前用户在该组织为 `active` 成员；否则拒绝（`not_member`）。
10. 解析用户在该作用域的权限码；缺少策略要求的动作码时拒绝（`missing_code`）；内部异常（如数据库不可用）返回 503 fail-closed。

### 4.2 拒绝语义

- 拒绝响应**不回显所需权限码**，统一文案（按请求语言渲染）；组织作用域缺失返回 400；未认证返回 401；未授权/非成员/非超管返回 403（策略可配置 `deny_status=404` 的对外接口返回 404）；权限服务不可用返回 503。
- 日志记录 `user/role/org/method/path/required/reason`；指标 `authz_denials_total{mode,reason}` 按 `on` / `shadow` 分开计数。
- `PERMISSION_ENFORCE_MODE` 缺省 `on`；`shadow` 记录 would-deny 日志后放行（同一用户 + 方法 + 路径 + 权限码做日志去重）；`off` 已退役，配置为 `off` 或非法值时按 `on` 处理（fail-closed）。

### 4.3 策略表与特殊名单

| 结构 | 作用 | 维护要求 |
|---|---|---|
| `ROUTE_POLICIES` | `(method, path 模板) → PermissionPolicy(code, scope, membership, deny_status, super_admin_only, platform_admin_readonly)` | 路径不含 `/api` 前缀；新增管理路由必须登记（或显式豁免） |
| `ADMIN_PREFIX_EXEMPTIONS` | 管理前缀下仍需登录但不绑定管理权限码的用户自助路由，如 `/app-config/features`、`/app-config/ui`、`/app-config/chat-models`、`/app-config/my-models*` | 仅放真正自助路由；`HEAD` 自动视为 `GET` |
| `ORGANIZATION_SELF_SERVICE_ROUTES` | 无目标组织可解析的组织自助路由：`GET /organization/organizations` | 登录即可访问，服务端只返回可管理组织 |
| `SUPER_ADMIN_ONLY_ROUTES` | 按**路由**声明的不可委派能力（而非按码），策略会被自动标记 `super_admin_only` | 同一动作码可能同时覆盖可委派与超管专属路由；可委派接口不得加入 |

当前 `SUPER_ADMIN_ONLY_ROUTES` 覆盖的主要类别：

- 高敏平台配置：`system-settings` 读写、`email-config` 写 / 测试、`identity-providers` 全部、登录方式 `POST /app-config/auth`；
- 平台治理：计划读写与分配、平台角色授予（`PUT /admin/users/{user_id}/roles`）、用户注销处置、用户 A2A 权限、组织创建 / 删除 / 组织订阅；
- 服务与资产不可委派写：`/admin/mcp-servers`、`/admin/a2a-servers` 的创建 / 编辑 / 删除，Bot / 用户服务转移，资产总览 / 孤儿资产 / 技能归档。

**组织路由特殊规则**：

- 组织 owner/admin 走组织作用域权限码（`org.read` / `org.write` / `org.member.invite` / `org.user.write` / `org.member.remove` / `org.role.manage` / `org.audit.read` / `org.plan.manage`）；
- 平台管理员对标记 `platform_admin_readonly` 的组织 GET 路由（组织列表/详情/成员/用户/角色）可跨组织只读，写路由仍按成员关系与组织权限码拒绝；
- `GET /admin/organizations` 按平台动作码 `admin.users.read` 判定，不属超管专属。

### 4.4 功能开关守卫顺序

管理路由上的三个功能开关守卫由执行器先于权限判定执行，关闭时直接返回 404：

- `require_subscription_plan_enabled`：`SUBSCRIPTION_PLAN_ENABLED=off` 时计划/订阅接口 404；
- `require_drive_admin_enabled`：资料库配额接口受资料库开关约束；
- `require_bot_registry_enabled`：Bot 目录接口受 `BOT_REGISTRY_MODE=off` 约束。

---

## 五、角色、授予与不变量

### 5.1 角色模型

- **平台角色**：`roles.scope=platform`，`key` 与 `users.role` 同名（`super_admin` / `admin` / `user`），用于描述平台身份的权限码集合；
- **组织角色 / 模板**：`roles.scope=organization`，`org_id` 为空时为系统模板（如内置 `owner` / `admin` / `member`），非空时为组织自定义角色；
- 内置角色名称与描述只读；组织内置角色（含 `owner` / `admin`）的权限码可配置；自定义角色可增删改。

### 5.2 写入边界

- **角色 CRUD**：`POST /admin/roles`、`PUT|DELETE /admin/roles/{role_id}` 按 `admin.roles.write` 生效；非超管写入的权限码不得超出自身平台有效权限码子集（`ensure_platform_permission_subset`）；`super_admin` 角色只读；
- **平台角色授予**：`PUT /admin/users/{user_id}/roles` 仍为超管专属（`SUPER_ADMIN_ONLY_ROUTES`）；
- **组织角色**：只能持有组织面 / 业务面权限码，保存时拒绝 `admin.*` / `page.admin.*`，且不得超出操作者自身组织权限子集；
- **角色授予变更**：`AdminService` 在同一事务内递增目标用户 `authz_version`，并写入授权审计事件；
- **平台 / 组织作用域隔离**：组织内自定义角色不能放大平台接口权限；平台角色 CRUD 不能跨作用域修改组织角色。

### 5.3 服务层不变量

RBAC 只负责动作许可，下列不变量由服务层独立执行，不得因动作码或页面码放松：

- 超管账户保护：非超管不可修改超管角色 / 状态 / 密码 / 删除，也不可查看超管会话；
- 对象归属与 ACL：本人资源、组织资产归属、共享范围；
- 组织 active 成员关系与组织角色作用域隔离；
- 订阅权益独立解析（计划不是角色，不产出权限码）；
- 高敏配置超管专属与平台管理员写入限制仍由服务层 / 路由策略双重保证。

---

## 六、授权审计

- **事件模型**：`domain/identity/models/authz_audit.py` 的 `AuthzAuditEvent`，表 `authz_audit_events`（append-only，无更新/删除）；记录 `scope`、`org_id`、`actor_user_id`、`actor_role`、`action`、`target_type`、`target_id`、`target_user_id`、`detail`（脱敏摘要）、`occurred_at`；不保存联系方式、密钥或对象内容。
- **写入**：`record_authz_event` 在业务同一个 UoW 事务内追加：
  - `AUTHZ_AUDIT_REQUIRED=off`（默认）：用 savepoint 隔离，写失败仅记结构化日志，不阻断业务（best-effort）；
  - `AUTHZ_AUDIT_REQUIRED=on`：写失败向上抛出并回滚业务变更。
- **触发点**：角色创建/更新/删除、角色授予、组织成员与角色变更、组织创建/更新/删除、订阅分配、组织属主转移等授权变更与业务同事务记录。
- **查询**：
  - 平台：`GET /api/admin/authz-audit`（需 `admin.audit.read`），只读分页，支持动作 / 操作者 / 目标用户 / 时间筛选；
  - 组织：`GET /api/organization/organizations/{org_id}/authz-audit`（需 `org.audit.read`），强制按当前组织过滤并校验访问权限。
- **Schema**：`interfaces/schemas/authz_audit.py`（平台与组织控制台共用）。

---

## 七、组织控制台

- 独立前缀 `/api/organization/**`，独立于 `/admin/**`；`ORGANIZATION_CONSOLE_ENABLED` 默认关闭，关闭时该前缀全部 404。
- 14 个端点：可管理组织列表、组织详情/更新、成员列表/新增/改角色/移除、普通用户候选、组织角色 CRUD、组织权限目录、组织授权审计；请求/响应 Schema 独立定义在 `interfaces/http/organization/schemas.py`，不复用 admin schema。
- 除 `GET /organization/organizations` 为登录自助外，其余全部登记组织作用域策略，要求 active 成员关系与对应 `org.*` 权限码。
- 权限目录由服务端白名单过滤，永不返回 `admin.*` / `page.admin.*`。
- 前端 `/organization` 由 `organization-entry.tsx` 按身份与开关装配：
  - 功能开关关闭时，组织管理员回退既有 `UserCenter` 组织管理界面；平台管理员进入控制台时展示禁用说明；
  - 功能开关开启时进入独立组织控制台（`/organization/**` 请求层只用 `@/lib/api/organization`）。

---

## 八、前端权限门控

前端权限判定统一使用 `useAuth().can(code, orgId?)`；`super_admin` 的 `can()` 恒真；单动作按钮可用 `PermissionGate`（`code` / `orgId` / `fallback`）包裹。

### 8.1 页面码与导航

- **平台管理端**（`/admin`）：导航模型 `admin-navigation.ts`（`ADMIN_NAV_GROUPS` / `ADMIN_VIEW_PERMISSION_CODES`）与 `user-center-nav.ts` 定义视图与页面码，例如 `page.admin.users` / `roles` / `permissions` / `assets` / `orphans` / `services` / `skills` / `content` / `reviews` / `bots` / `model` / `toolpacks` / `releases` / `drivequota` / `config`。
- **组织控制台**（`/organization`）：`organization-navigation.ts` 定义 `overview` / `members` / `roles` / `permissions` / `audit` 与 `page.organization.*` 一一对应。
- 页面码**只控入口**（导航、分区、布局可见性），叠加功能开关（如资料库关闭时隐藏配额视图）；**不得替代接口动作码**。

### 8.2 三态门控

1. **无读码**：不发起对应读取请求，显示无权限提示；
2. **仅有读码**：只读展示数据，禁用输入，隐藏保存 / 删除 / 重算等写入口，并显示只读提示；
3. **读写码齐备**：允许提交；服务端仍按同一动作码校验，前端隐藏不构成安全边界。

典型依赖：权限目录需 `admin.permissions.read`；角色分配需要 `admin.roles.write` 且 `admin.roles.read` 加载角色列表；资料库配额按 `admin.drive.read/write`；通用配置 Agent 标签按 `admin.settings.read/write`；桌面发布、模型目录同理。

### 8.3 身份布尔边界

`isSuperAdmin` / 局部 `isPlatformAdmin` 判断只用于超管专属路由（如计划与订阅、待注销处置、A2A 权限、平台角色授予、组织创建/删除、服务与资产转移、高敏配置分区）或既有服务层不变量，**不得用来替代可委派动作码**。`PERMISSION_ENFORCE_MODE=shadow` 仅用于后端观测，不构成前端放宽门控的理由。

### 8.4 路由守卫与入口

- `/admin` 仅平台管理员；组织 owner/admin 访问时重定向 `/organization`（保留查询参数），普通用户回 `/`；
- `/organization` 仅组织 owner/admin；平台管理员重定向 `/admin`，普通用户回 `/`；
- 页面文案、无权限提示与只读提示全部来自 `@/i18n` 中英字典；权限码展示名由后端种子 + 前端 `permission-label.ts` / `permission-category.ts` 映射。

### 8.5 前台资产权限（asset.*，迁移 0023）

前台业务页面（任务、任务总览、自动化、知识库/文件库、技能、Bot 群聊、我的服务）接入 `asset.*` 读写码，通过 `useAssetPermission` + `AssetPermissionGate` / `AssetReadonlyHint` 按三态门控；任务对话内的知识库挂载与技能选择/提炼同样按 `asset.library.knowledge.read/write` 与 `asset.skill.read/write` 门控（无读码不请求列表且隐藏入口，仅读码只读展示并禁用写操作，读写码齐备才可挂载知识库、选择技能或提炼技能）。导航入口按读码显隐，布局层 `FrontendRouteGuard` 按路由 → asset 读码规则表统一拦截直接访问并展示无权限提示，导航快捷键按同一规则过滤。按方案 A 仅作 UI 门控，业务接口不登记 `ROUTE_POLICIES`，仍由登录 + owner/ACL 校验。

权限码矩阵（`category=asset`）：

| 域 | 读码 | 写码 |
| --- | --- | --- |
| 任务 | `asset.task.read` | `asset.task.write` |
| 任务总览 | `asset.task.overview.read` | —（只读） |
| 自动化 | `asset.automation.read` | `asset.automation.write` |
| 知识库 | `asset.library.knowledge.read` | `asset.library.knowledge.write` |
| 文件库 | `asset.library.drive.read` | `asset.library.drive.write` |
| 技能 | `asset.skill.read` | `asset.skill.write` |
| Bot | `asset.bot.read` | `asset.bot.write` |
| 我的服务（MCP / A2A） | `asset.mcp.read` / `asset.a2a.read` | `asset.mcp.write` / `asset.a2a.write` |

作用域规则：平台内置 `user` 角色勾选的 `asset.*` 码为平台上限与组织端可配置范围——未勾选时组织端权限目录不展示且历史组织勾选不生效；用户处于组织作用域时 `asset.*` 仅取组织角色勾选且属于平台 `user` 角色已勾选的部分；未加入/退出组织时恢复平台级权限。组织端无独立启用开关，由组织角色权限勾选决定；非 asset 码规则不变。完整矩阵见 [.specs/FRONTEND_GUIDE.md](../.specs/FRONTEND_GUIDE.md) §3.3.3。

---

## 九、配置开关与环境变量

| 变量 | 缺省 | 说明 |
|---|---|---|
| `PERMISSION_ENFORCE_MODE` | `on` | `on` 未命中权限码即拒绝；`shadow` 只记录 would-deny 日志并放行；`off` 已退役，非法值按 `on` 处理（fail-closed） |
| `AUTHZ_ADMIN_ROUTE_DEFAULT_DENY` | `off` | 开启时 `/admin/**`、`/app-config/**` 下未登记策略且未豁免的路由按 403 拒绝（`shadow` 只记 `unregistered_admin_route`）；建议灰度后开启 |
| `ORGANIZATION_CONSOLE_ENABLED` | `off` | 开启 `/api/organization/**` 独立组织控制台与前端 `/organization` 入口 |
| `AUTHZ_REDIS_CACHE_ENABLED` | `off` | 开启按 `authz_version` 版本化的权限快照缓存（TTL 30 秒，Redis 异常回源） |
| `AUTHZ_AUDIT_REQUIRED` | `off` | 开启后授权审计写入失败将回滚业务变更；关闭时 best-effort |

注意：仓库模板中 `.env.development.example` 当前为 `PERMISSION_ENFORCE_MODE=shadow`、`.env.production.example` 为 `on`；部署前请确认环境实际取值，生产应与目标治理状态一致。

---

## 十、扩展与变更清单

### 10.1 新增 / 调整动作码或页面码

1. 明确所属作用面（`admin` / `organization` / `business`）与分类（`PermissionCategory`），按 `<resource>.<action>` 或 `page.*` 命名；
2. 新增迁移 / 种子写入 `permissions`（幂等、单一 head、可 `downgrade`），退役码需清理目录、模板、角色授予与前端引用；
3. 同步中英文案（`core/i18n/locales/zh-CN.json` 与前端 `permission-label.ts` / `admin-identity` 字典）与权限目录标签；
4. 检查组织角色模板 / 平台角色权限集合与前端页面矩阵；
5. 更新 `.specs/FRONTEND_GUIDE.md` §3.3、本文与相关目录 README。

### 10.2 新增 / 修改管理路由

1. 在 `api/app/interfaces/http/authz/policy.py` 的 `ROUTE_POLICIES` 登记 `(method, path 模板)` 与动作码 / 作用域 / `membership` / `deny_status`（路径不含 `/api`）；
2. 不可委派能力加入 `SUPER_ADMIN_ONLY_ROUTES`（按路由），不要只靠换码；可委派接口不得加入；
3. 管理前缀下的用户自助路由加入 `ADMIN_PREFIX_EXEMPTIONS`；组织自助路由登记到 `ORGANIZATION_SELF_SERVICE_ROUTES` 并同步策略；
4. 禁止新增 `require_admin` / `require_super_admin` 身份守卫或绕过 `enforce_route_permission`；
5. 服务层补齐作用域隔离、目标保护、权限子集校验与审计记录；
6. 跑策略覆盖与执行器测试（见 §10.4）。

### 10.3 前端新增页面 / 操作

1. 导航配置登记页面码（平台 `admin-navigation.ts` / `user-center-nav.ts`，组织 `organization-navigation.ts`）；
2. 按三态门控实现读码加载、写码操作与无权限 / 只读提示；必要时用 `PermissionGate`；
3. 动作码与后端策略保持一致，身份布尔仅用于超管专属路由；
4. 同步中英文案与组件测试；更新 `.specs/FRONTEND_GUIDE.md` §3.3 矩阵与相关目录 README。

### 10.4 验证命令与测试

```bash
# 后端（在 api/ 下）
python -m pytest tests/app/interfaces/endpoints/test_permission_policy_coverage.py -q
python -m pytest tests/app/interfaces/endpoints/test_permission_enforcer_modes.py -q
python -m pytest tests/app/interfaces/endpoints/test_permission_boundary.py -q
python -m pytest tests/app/interfaces/endpoints/test_organization_console_routes.py -q
python -m pytest tests/app/interfaces/endpoints/test_admin_platform_scope.py -q
python -m pytest tests/app/application/identity/test_authz_audit.py tests/app/application/identity/test_authz_cache.py -q
python -m pytest tests/app/domain/identity -q
python -m pytest tests/app/application/admin -q

# 前端（在 ui/ 下）
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```

测试覆盖要点：策略表覆盖（受守卫路由必有策略、无孤儿条目、公开路由无策略、重复键与 `/api` 前缀归一）；执行器模式（`on` / `shadow`、超管直通、组织作用域与成员校验、404 策略、503 fail-closed、平台管理员只读组织、默认拒绝与超管专属名单）；权限边界与退役码收口；组织控制台路由与策略；前端页面码与读写门控、超管保护、只读态隐藏写入口。

---

## 十一、排障

| 现象 | 排查方向 |
|---|---|
| 调用管理接口 403 | 查看 API 日志 `permission denied ... required=... reason=...`（`missing_code` / `not_member` / `super_admin_only` / `unregistered_admin_route`）；核对用户平台身份、平台/组织授予与目标作用域；确认路由已在 `ROUTE_POLICIES` 登记 |
| 调用管理接口 400 | 组织作用域缺失：请求路径 / 查询参数 / `X-Org-Id` 未提供目标组织 |
| 调用管理接口 404 | 功能开关关闭（订阅计划 / Bot / 资料库等）或策略 `deny_status=404`；先确认功能开关守卫 |
| 调用管理接口 503 | 权限服务不可用（数据库异常等）fail-closed；查看 API 日志 `permission check failed` |
| 页面无入口或无数据 | 检查页面码 `page.admin.*` / `page.organization.*` 与功能开关；再检查读码门控 |
| 按钮 / 写入口缺失 | 检查写码（`PermissionGate` / `useAuth().can`）；确认是否误用身份布尔替代动作码 |
| 灰度观察 | 将 `PERMISSION_ENFORCE_MODE=shadow` 后观察日志与 `authz_denials_total{mode="shadow",reason=...}`，不要在生产长期使用 |
| 权限修改不生效 | 检查事务是否递增 `authz_version`；如开启 `AUTHZ_REDIS_CACHE_ENABLED` 检查 Redis `authz:v1:*` 键与 TTL 30s；确认请求作用域正确 |
| 审计查不到 | 平台按 `admin.audit.read` 查询 `/api/admin/authz-audit`；组织按 `org.audit.read` 查询 `/api/organization/organizations/{org_id}/authz-audit`；确认审计写入模式（`AUTHZ_AUDIT_REQUIRED`） |

---

## 十二、相关文档

| 文档 | 内容 |
|---|---|
| [.specs/CONSTITUTION.md](../.specs/CONSTITUTION.md) §2.2 | 权限与授权硬约束 |
| [.specs/FRONTEND_GUIDE.md](../.specs/FRONTEND_GUIDE.md) §3 | 权限规范、页面/动作码矩阵与前端门控规则 |
| [01-architecture-overview.md](./01-architecture-overview.md) | 整体架构与安全设计 |
| [02-backend-development.md](./02-backend-development.md) §7.5 | 后端路由策略与权限执行 |
| [03-frontend-development.md](./03-frontend-development.md) §5.4 | 前端权限门控与组织控制台 |
| [04-deployment-operations.md](./04-deployment-operations.md) | 部署与权限开关配置 |
| [05-local-debugging.md](./05-local-debugging.md) §5.5 | 权限 / 403 排查 |
| [06-project-structure.md](./06-project-structure.md) | 目录结构与相关模块位置 |
| [api/app/interfaces/http/authz/README.md](../api/app/interfaces/http/authz/README.md) | 授权执行层实现说明 |
| [api/app/interfaces/http/organization/README.md](../api/app/interfaces/http/organization/README.md) | 组织控制台 HTTP 层说明 |
