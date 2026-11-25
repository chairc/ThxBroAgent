# identity/token

MCP 服务级令牌

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `CachedServiceToken`、`McpServiceTokenService`；函数：`get_mcp_service_token_service` | MCP服务级令牌生命周期服务(service_account策略的凭证保障) |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/admin/services/mcp_admin_service.py`、`app/application/automation/events/mcp_subscriber.py`、`app/bootstrap/wiring/agents.py`、`tests/app/application/identity/test_mcp_service_token_service.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
