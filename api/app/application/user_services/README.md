# user_services

用户级外部服务配置的读写与校验

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
models.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `models.py` | `UserMCPServerItem`、`UserMCPServerListResponse`、`CreateUserMCPServerRequest`、`UpdateUserMCPServerRequest`、`UserA2AServerItem`、`UserA2AServerListResponse`、`CreateUserA2AServerRequest`、`UpdateUserA2AServerRequest` | 用户自建服务应用层模型（被 interfaces/schemas/user_services/ 重导出） |
| `service.py` | `UserServiceConfigService`；函数：`mask_secret`、`mask_headers`、`mask_auth_config`、`merge_masked_headers`、`merge_masked_auth_config` | 用户自建MCP/A2A服务配置服务 |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/user_services.py`、`app/interfaces/http/user_services/user_service_config_routes.py`、`app/interfaces/schemas/user_services/user_service_config.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；请求/响应模型放 `models.py`；文件超过 600 行时按读写与外部调用拆分内部文件，不新建平行服务。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
