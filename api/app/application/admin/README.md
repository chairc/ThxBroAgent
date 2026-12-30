# admin

系统管理用例：用户、组织与 RBAC、订阅计划、资产处置、MCP/A2A、权限、用量与系统设置

> 目录形态：资源型｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
base.py
models.py
service.py
dto/
    __init__.py
    access.py
    assets.py
    integrations.py
    organizations.py
    pagination.py
    subscriptions.py
    users.py
services/
    __init__.py
    a2a_admin_service.py
    access_admin_service.py
    asset_admin_service.py
    mcp_admin_service.py
    organization_admin_service.py
    permission_admin_service.py
    subscription_admin_service.py
    subscription_grant_service.py
    credit_service.py
    identity_provider_admin_service.py
    usage_admin_service.py
    user_admin_service.py
settings/
    __init__.py
    service.py
    email_service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `base.py` | `AdminSubService`、`parse_iso_datetime`、`iso_utc`、组织/平台权限子集校验 | 管理端子服务基类：共享 UoW 工厂、提示词缓存、logger、时间序列化与防提权校验工具 |
| `models.py` | `AdminUserItem`、`AdminOrganizationItem`、`AdminRoleItem`、`AdminPermissionListResponse`、`AdminEffectiveAccessResponse`（`entitlements.exempt`）、`AdminPlanItem`、`AdminSubscriptionItem`、`AdminCancelSubscriptionResult`、`PaginationMeta` 等 | 旧 DTO 导入路径的显式兼容导出；定义位于 `dto/` 子包 |
| `dto/` | `users.py`、`assets.py`、`integrations.py`、`organizations.py`、`access.py`、`subscriptions.py`、`pagination.py` | 按资源拆分的请求/响应 DTO；MCP/A2A 列表响应携带可选 `pagination` |
| `service.py` | `AdminService` | 系统管理门面 - 按资源组合用户/组织/RBAC/计划/资产/MCP/A2A/权限/用量子服务 |

- `services/`：按资源拆分的管理端子服务：九个由 `AdminService` 门面装配，第三方登录平台配置（`IdentityProviderAdminService`）由独立依赖工厂装配
- `services/organization_admin_service.py`：组织 CRUD（更新支持标识/名称/描述与属主转移，标识校验格式与唯一性；删除组织仅超管：级联清理成员/组织角色/授权并显式清理订阅，成员授权版本递增）、成员增删、普通用户候选（支持关键词模糊与用户名/手机号精确匹配）、组织订阅
- `services/access_admin_service.py`：角色 CRUD、权限码目录、角色授予与有效访问预览（只读）；`list_roles(scope)` 区分组织角色与平台身份角色；平台角色 CRUD 按 `admin.roles.write` 生效，非超管写入不得超出自身平台有效权限码，`super_admin` 角色只读，平台角色授予仍超管专属；组织内置角色（含 owner/admin）名称与描述只读、权限码可配置，自定义角色可增删改；权限目录项带 `surface`（`admin` / `organization` / `business`）；角色可配置码按作用域校验：平台角色仅 `admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`，组织角色仅 `org.*` / `page.organization.*` / `asset.*`（组织目录同步过滤，平台作用域的组织角色权限目录供角色管理查看组织角色权限，组织角色写入还受操作者权限子集限制）；组织端 `asset.*` 目录按平台内置 `user` 角色已勾选码过滤，写入未启用的 asset 码被拒绝，角色列表/详情过滤历史失效 asset 码；角色权限、授予与成员变更在同一事务递增目标用户的 `authz_version`，使版本化权限快照自然失效；有效访问权益返回 `exempt` 标记（超管/平台管理员豁免套餐）；`update_role` 与 `get_effective_access` 的角色校验/字段权限更新/有效权限与权益解析子步骤分别在 `access_admin_role_mixin.py` 与 `access_admin_effective_mixin.py`，主服务保留入口编排
- `services/subscription_admin_service.py`：计划读取/新建（标识由后端生成 UUID，不再接收手工 key）/更新（名称/描述/类别 scope/状态 active/disabled 与 `models.tier` 枚举校验）、用户/组织订阅分配（触发周期额度发放）、用户订阅取消（同一 UoW 事务内置订阅 canceled、有效期截止、周期额度作废并写 `subscription.cancel` 审计事件）、额度发放/调整/查询、积分定价读写与用户/组织维度 token 用量查询；委托 `CreditService` 与 `SubscriptionGrantService`
- `services/subscription_grant_service.py`：注册赠送积分（默认命中 `signup_gift` 计划 2000 积分/30 天）与套餐周期额度发放/替换/过期（订阅分配、变更、取消、续期与惰性自愈）
- `services/credit_service.py`：积分额度链解析（组织→个人→积分）、对话前预检阻断（49002/49003，倍率 0 免费模型豁免，超管/平台管理员套餐豁免直接放行）、对话后结算扣减（模型 `params.cached_token_weight` 优先、缺省回退全局定价的缓存权重折算；写 `credit_ledger` 与每轮 `llm_turn_usage` 明细/超额记录，豁免角色不扣减但仍记录 token 明细）、惰性过期、管理员发放/回收、定价配置、用户/组织维度用量汇总、用户自助充值入账与套餐升级、摘要返回 `plan_exempt`（链解析与计费分段子步骤在 `credit_billing_mixin.py`，`consume` 入口保留在服务）
- `settings/`：系统设置覆盖项的读写与公开只读视图（`SystemSettingsService`），以及 SMTP 凭据加密读写与超管测试邮件（`EmailConfigurationService`）

## 依赖

- 跨业务域：`errors`、`identity`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/admin.py`、`app/bootstrap/wiring/config.py`、`app/interfaces/http/admin/admin_routes.py`、`app/interfaces/http/admin/organization_routes.py`、`app/interfaces/http/admin/access_routes.py`、`app/interfaces/http/admin/subscription_routes.py`、`app/interfaces/http/admin/identity_provider_routes.py`、`app/interfaces/http/admin/system_settings_routes.py`、`app/interfaces/schemas/admin/admin.py`、`app/interfaces/schemas/admin/identity.py`、`app/interfaces/schemas/admin/identity_provider.py`

## 扩展指引

- 新增资源 → 在 `services/` 新建 `<resource>_admin_service.py` 并在 `service.py` 增加委托方法；共享依赖放 `base.py`，不要在子服务重复声明。
- 新增 DTO → 按资源放入 `dto/` 对应模块，并在 `models.py` 补充显式兼容导出；`dto/__init__.py` 不做聚合导出。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
