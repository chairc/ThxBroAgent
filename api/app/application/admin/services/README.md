# admin/services

按资源拆分的十个管理端子服务：其中九个由 AdminService 门面装配，第三方登录平台配置（IdentityProviderAdminService）由独立依赖工厂装配

## 目录结构

```text
__init__.py
a2a_admin_service.py
access_admin_service.py
access_admin_role_mixin.py
access_admin_effective_mixin.py
asset_admin_service.py
credit_service.py
credit_billing_mixin.py
identity_provider_admin_service.py
mcp_admin_service.py
organization_admin_service.py
permission_admin_service.py
subscription_admin_service.py
subscription_grant_service.py
usage_admin_service.py
user_admin_service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `access_admin_role_mixin.py` | `AccessRoleUpdateMixin` | 角色更新子步骤：平台/组织范围校验、字段与权限码更新、持有者版本递增及更新后统计 |
| `access_admin_effective_mixin.py` | `AccessEffectiveAccessMixin` | 有效访问预览子步骤：用户/组织加载、平台与组织权限码合并、订阅权益计划解析 |
| `a2a_admin_service.py` | `A2AAdminService` | A2A 管理子服务：列表与卡片元数据、卡片失效、增删改与启停 |
| `access_admin_service.py` | `AccessAdminService` | 平台/组织角色 CRUD、权限目录（含平台作用域组织角色权限目录 `list_organization_role_permissions`）、角色授予、有效访问预览与防提权校验；角色可配置码按作用域限制（平台：`admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`；组织：`org.*` / `page.organization.*` / `asset.*`），组织端 `asset.*` 目录与授权受平台内置 `user` 角色已勾选码限制（未勾选不展示、不可授予，角色响应过滤历史失效 asset 码），非超管平台角色写入受自身平台权限子集限制，平台授予仍超管专属；有效访问权益返回 `plan_name` 与 `exempt`（超管/平台管理员套餐豁免）；`update_role`/`get_effective_access` 入口保留，复杂校验与解析由下述两个 Mixin 承载 |
| `asset_admin_service.py` | `AssetAdminService` | 资产处置子服务：影响面预检、处置计划、资产总览、转移与孤儿资产归档 |
| `credit_service.py` | `CreditService` | 积分额度编排：链解析/预检（免费模型与超管/平台管理员豁免）/结算（按链序逐段扣减并写每轮 token 明细、溢出记录；豁免角色不扣减）/发放/调整/汇总（返回 `plan_exempt`）/流水/定价；用户维度 token 用量查询；用户自助充值入账与套餐升级；`consume` 与链解析入口保留，内部计费与分段扣减由 `credit_billing_mixin.py` 承载 |
| `credit_billing_mixin.py` | `CreditBillingMixin` | 积分链解析与计费子步骤：定价/模型倍率读取、活跃组织解析、个人/组织/积分段构建与惰性过期、`consume` 的分段扣减与流水落账 |
| `identity_provider_admin_service.py` | `IdentityProviderAdminService` | 第三方登录平台配置 CRUD 与连通性测试 |
| `mcp_admin_service.py` | `MCPAdminService` | MCP 管理子服务：列表、工具探测、凭证校验、增删改与启停 |
| `organization_admin_service.py` | `OrganizationAdminService` | 组织目录与组织自助：组织 CRUD（更新支持标识/名称/描述与属主转移；删除仅超管并显式清理订阅）、成员/用户 CRUD、组织角色归属校验、普通用户候选（支持 `search` 关键词模糊与 `exact` 用户名/手机号精确匹配）、组织订阅（响应附带计划名称 `plan_name`） |
| `permission_admin_service.py` | `PermissionAdminService` | 权限子服务：用户 MCP/A2A 权限读写与运行配置构建；平台管理员写入时为仅密钥模式 |
| `subscription_admin_service.py` | `SubscriptionAdminService` | 订阅计划列表/新建/更新/删除、订阅分配与用户订阅取消（事务内同步状态/有效期/周期额度/审计）、额度发放/调整/查询、定价读写与用户/组织维度 token 用量查询 |
| `subscription_grant_service.py` | `SubscriptionGrantService` | 注册赠送、订阅周期额度发放/替换/过期（`expire_cycle_grants`）、计划可分配校验 |
| `usage_admin_service.py` | `UsageAdminService` | 用量子服务：全平台用户服务用量列表与逐用户 MCP/A2A 启停 |
| `user_admin_service.py` | `UserAdminService` | 用户管理子服务：手动创建、列表（生效计划同时返回 `plan_key` 与 `plan_name`）、角色/状态/资料/密码、删除、会话列表；超管账户受保护（不可改角色/状态/密码/删除），非超管不可查看超管会话列表 |

## 依赖

- 跨业务域：`errors`、`identity`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/admin/service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
