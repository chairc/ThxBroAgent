# admin

系统管理用例：用户、资产处置、MCP/A2A、权限、用量与系统设置

> 目录形态：资源型｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
base.py
models.py
service.py
services/
    __init__.py
    a2a_admin_service.py
    asset_admin_service.py
    mcp_admin_service.py
    permission_admin_service.py
    identity_provider_admin_service.py
    usage_admin_service.py
    user_admin_service.py
settings/
    __init__.py
    service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `base.py` | `AdminSubService` | 管理端子服务基类：共享 UoW 工厂、提示词缓存与 logger |
| `models.py` | `AdminUserItem`、`PaginationMeta`、`AdminUserListResponse`、`UpdateUserRoleRequest`、`UpdateUserStatusRequest`、`SetUserPasswordRequest`、`UpdateUserProfileRequest`、`AdminUserSessionsResponse` 等 42 个 | 管理端请求/响应 DTO |
| `service.py` | `AdminService` | 系统管理门面 - 按资源组合用户创建/用户管理、资产/MCP/A2A/权限/用量子服务 |

- `services/`：按资源拆分的七个管理端子服务，由 AdminService 门面装配（含第三方登录平台配置）
- `settings/`：系统设置覆盖项的读写与公开只读视图

## 依赖

- 跨业务域：`errors`、`identity`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/admin.py`、`app/bootstrap/wiring/config.py`、`app/interfaces/http/admin/admin_routes.py`、`app/interfaces/http/admin/identity_provider_routes.py`、`app/interfaces/http/admin/system_settings_routes.py`、`app/interfaces/schemas/admin/admin.py`、`app/interfaces/schemas/admin/identity_provider.py`

## 扩展指引

- 新增资源 → 在 `services/` 新建 `<resource>_admin_service.py` 并在 `service.py` 增加委托方法；共享依赖放 `base.py`，不要在子服务重复声明。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
