# admin/dto

管理端请求/响应 DTO：按资源拆分的 Pydantic 模型

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
access.py
assets.py
integrations.py
organizations.py
pagination.py
subscriptions.py
users.py
```

## 模块与入口

| 文件 | 主要内容 | 说明 |
| --- | --- | --- |
| `users.py` | `AdminUserItem`、`AdminUserListResponse`、`UpdateUserRoleRequest`、`UpdateUserStatusRequest`、`SetUserPasswordRequest`、`UpdateUserProfileRequest`、`AdminUserSessionsResponse` | 用户条目/列表、角色与状态更新、密码与资料请求、用户会话响应 |
| `assets.py` | `AdminAssetImpactResponse`、`AdminAssetOverviewResponse`、`AdminOwnershipTransferRequest`、`AdminOwnershipTransferResponse`、`AdminOrphanAssetsResponse`、`AdminArchiveOrphanSkillsResponse` 等 | 资产影响面、资产总览、所有权转移、孤儿资产与技能归档 |
| `integrations.py` | `AdminMCPServerItem`、`AdminMCPServerListResponse`、`AdminA2AServerListResponse`、用户 MCP/A2A 权限 DTO、工具包 DTO、`UserServiceUsageItem`、`AdminUserServiceEnabledResponse` | MCP/A2A 服务、用户权限、工具包与用户服务用量 |
| `organizations.py` | `AdminOrganizationItem`、`AdminOrganizationListResponse`、`AdminOrgMemberItem`、`CreateOrganizationRequest`、`AdminOrgUserCandidate` 等 | 组织、成员、候选用户及其请求/响应 |
| `access.py` | `AdminRoleItem`、`AdminPermissionListResponse`、`AdminEffectiveAccessResponse`、`UpdateUserRolesRequest`、`CreateRoleRequest`、`UpdateRoleRequest` | 角色、权限目录、有效访问与角色授予 |
| `subscriptions.py` | `AdminPlanItem`、`AdminSubscriptionItem`、`AdminCancelSubscriptionResult`、`GrantCreditsRequest`、`AdjustCreditsRequest`、`CreditGrantListResponse`、`CreditPricingResponse`、`AssignSubscriptionRequest` | 计划、订阅、积分发放/调整/定价与订阅分配 |
| `pagination.py` | `PaginationMeta` | 跨资源分页元数据 |

> 兼容入口：`app.application.admin.models` 继续显式再导出上述全部 DTO 名称；`dto/__init__.py` 不做聚合导出。

## 依赖

- 跨业务域：`sessions`（`ListSessionItem`）
- 领域层：无
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/admin/models.py`、`app/application/admin/service.py`、`app/application/admin/services/*`、`app/interfaces/schemas/admin/*`、`app/interfaces/http/admin/*`

## 扩展指引

- 新增 DTO 按其资源归属放入对应模块；跨模块引用直接 import 定义来源（如 `pagination.PaginationMeta`），不要经由 `dto/__init__.py` 聚合。
- `models.py` 只保留兼容导出；`interfaces/schemas/admin/` 的 HTTP Schema 不与应用 DTO 合并。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
