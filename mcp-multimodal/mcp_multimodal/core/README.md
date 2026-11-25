# core

横切能力，供基础设施、工具与应用工厂复用。

| 文件 | 职责 |
|---|---|
| `errors.py` | `BigModelAPIError` / `FileLoadError` 与 HTTP 状态错误映射 |
| `request_context.py` | 请求级 API Key ContextVar 与纯 ASGI 中间件 |
| `tool_response.py` | 工具层统一错误响应 `{"error": message}` |

依赖边界：`core` 不依赖 `infrastructure`、`tools`、`app`、`server`。
