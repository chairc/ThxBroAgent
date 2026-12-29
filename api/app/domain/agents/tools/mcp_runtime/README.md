# domain/agents/tools/mcp_runtime

MCP 客户端、连接注册表、韧性与工具实现子包

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
auth.py                 # MCP 服务鉴权策略与请求头构建
client_connect.py       # MCPClientManager 连接生命周期 Mixin
client_invoke.py        # MCPClientManager 调用/重连/参数纠正 Mixin
client_manager.py       # MCPClientManager 门面（构造与状态）
connection_owner.py     # 连接 owner 会话束与后台循环
health.py               # per-server 健康与延迟采集
helpers.py              # 共享常量与纯函数辅助
registry.py             # 进程级连接注册表
resilience.py           # 熔断器状态机
search.py               # 搜索结果解析（历史会话数据兼容）
tool.py                 # MCPTool 工具包门面
tool_async.py           # MCPTool 提示/异步回退/沙箱上传 Mixin
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `client_manager.py` | `MCPClientManager` | MCP 客户端管理器门面（经 `tools/mcp.py` 再导出） |
| `client_connect.py` | `MCPClientConnectMixin` | 连接建立、鉴权、预检与清理 |
| `client_invoke.py` | `MCPClientInvokeMixin` | 任务级调用、重连、参数纠正与内容解析 |
| `connection_owner.py` | `_ConnectionOwner`、`_token_fingerprint` | Owner-Task-per-connection 后台循环与会话束 |
| `auth.py` | `build_auth_headers`、`needs_auth_headers` | 按服务鉴权策略构建请求头的单一实现 |
| `health.py` | `MCPServerHealthTracker` | 进程内 per-server 健康与延迟排障视图 |
| `registry.py` | `MCPConnectionRegistry`、`get_mcp_connection_registry` | 连接复用、健康探活、密钥轮换与租户隔离 |
| `resilience.py` | `CircuitBreaker`、`CircuitState` | 熔断器纯状态机（无 IO 依赖） |
| `helpers.py` | `build_openai_tool_schemas`、`_is_auth_expired_response`、`_truncate_tool_response` 等 | 错误码/登录失效判定、工具名前缀、截断、schema 与退避提示 |
| `tool.py` | `MCPTool` | MCP 工具包门面（经 `tools/mcp.py` 再导出） |
| `tool_async.py` | `MCPToolAsyncMixin` | 重复轮询提示、异步轮询回退与沙箱上传 |
| `search.py` | `extract_search_candidates` | 解析历史会话中的 MCP 工具搜索结果 |

> 兼容入口：`app.domain.agents.tools.mcp` 继续再导出历史公开符号（`MCPClientManager`、`MCPTool` 及共享常量/辅助）。

## 依赖

- 跨业务域：无（领域层内部模块）
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/domain/agents/tools/mcp.py`、`app/domain/agents/runtime/agent_task_runner.py`、`app/domain/agents/orchestration/planner_react_flow.py`、`app/application/app_config/service.py`、`app/application/admin/services/usage_admin_service.py`、`app/interfaces/http/admin/admin_mcp_routes.py`、`app/domain/memory/models/memory/compression.py`、`app/domain/memory/models/memory/summary.py`

## 扩展指引

- 新增 MCP 运行时模块放本子包，跨模块依赖直接 import 定义来源，不反向 import `tools/mcp.py` 兼容门面；外部调用方继续经 `tools/mcp.py` 公开入口。
- 不改 `BaseTool`、MCP 工具 schema、连接生命周期、超时、重试、熔断或调用结果语义。
- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
