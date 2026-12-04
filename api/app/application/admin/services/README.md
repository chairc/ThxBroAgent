# admin/services

按资源拆分的六个管理端子服务，由 AdminService 门面装配

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
a2a_admin_service.py
asset_admin_service.py
mcp_admin_service.py
permission_admin_service.py
usage_admin_service.py
user_admin_service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `a2a_admin_service.py` | `A2AAdminService` | A2A 管理子服务：列表与卡片元数据、卡片失效、增删改与启停 |
| `asset_admin_service.py` | `AssetAdminService` | 资产处置子服务：影响面预检、处置计划、资产总览、转移与孤儿资产归档 |
| `mcp_admin_service.py` | `MCPAdminService` | MCP 管理子服务：列表、工具探测、凭证校验、增删改与启停 |
| `permission_admin_service.py` | `PermissionAdminService` | 权限子服务：用户 MCP/A2A 权限读写与运行配置构建 |
| `usage_admin_service.py` | `UsageAdminService` | 用量子服务：服务用量列表与逐用户 MCP/A2A 启停 |
| `user_admin_service.py` | `UserAdminService` | 用户管理子服务：手动创建、列表、角色/状态/资料/密码、删除、会话列表 |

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
