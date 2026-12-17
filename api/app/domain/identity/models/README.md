# domain/identity/models

用户与 OIDC 令牌、第三方账号、授权审计领域模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── assistant_style.py  # 助理回复语气与人设模型
├── authz_audit.py  # 授权审计事件模型（append-only）
├── oidc.py  # OIDC 用户信息与令牌模型
├── organization.py  # 组织与组织成员模型
├── permission.py  # 权限码模型
├── role.py  # 角色、用户角色授予与授予聚合模型
├── third_party.py  # 第三方平台配置、外部资料与绑定模型
├── user_contact.py  # 已验证手机号/邮箱模型
└── user.py  # 用户领域模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `assistant_style.py` | `AssistantTone` / `AssistantPersonaPreset` / `AssistantStyle`，以及读侧归一化 `normalize_assistant_style`、`is_blank_style`、`sanitize_persona_text` |
| `authz_audit.py` | `AuthzAuditEvent` 与作用域常量（`platform` / `organization`）：记录操作者、目标与脱敏变更摘要，不保存联系方式、密钥或对象内容 |
| `oidc.py` | OIDC 用户信息与令牌模型 |
| `organization.py` | `Organization` / `OrganizationMember` 及状态枚举：成员身份与组织内角色分离 |
| `permission.py` | `Permission` 与分类枚举：动作级权限码，不直接授予用户；`resolve_permission_surface` 按前缀判定 `admin` / `organization` / `business` 作用面；`is_asset_permission_code` 识别前台 `asset.*` 码；`is_platform_role_configurable_code`（`admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`）与 `is_organization_configurable_code`（`org.*` / `page.organization.*` / `asset.*`）界定两类角色的可配置码范围 |
| `role.py` | `Role`（权限码集合）/ `UserRoleGrant` / `UserRoleAssignment`：`user_roles` 是授予的唯一权威源 |
| `third_party.py` | `IdentityProvider` / `ExternalProfile` / `UserIdentity` / `OAuthTokenResult` / `ThirdPartyIntent` |
| `user_contact.py` | 已验证手机号/邮箱及其规范化值、地区和验证时间 |
| `user.py` | 用户领域模型及认证版本、授权快照版本、注销生命周期、恢复状态与清理租约字段 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/identity/README.md](../README.md)
