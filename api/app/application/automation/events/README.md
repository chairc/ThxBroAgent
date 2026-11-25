# automation/events

MCP 事件订阅与 Webhook/MCP 事件触发

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
dispatch.py
mcp_events.py
mcp_subscriber.py
webhook.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `dispatch.py` | `EventDispatchMixin` | 事件触发共享辅助：静默时段、直投会话与例程渲染 |
| `mcp_events.py` | `MCPEventMixin` | MCP 事件触发子域：事件分发、频控与执行分流 |
| `mcp_subscriber.py` | `MCPEventSubscriber` | Q4 mcp_event常驻订阅器: 为存在启用mcp_event任务的MCP服务维持长连接 |
| `webhook.py` | `WebhookEventMixin` | Webhook 事件触发子域：来源校验、静默时段与直投/执行分流 |

## 依赖

- 跨业务域：`errors`、`identity`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/automation/service.py`、`app/bootstrap/wiring/automation.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
