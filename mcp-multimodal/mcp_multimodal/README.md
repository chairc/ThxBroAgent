# mcp_multimodal 包结构

多模态 MCP 服务的 Python 包，按「入口 / 横切 / 基础设施 / 工具」四块组织：

| 目录 | 职责 |
|---|---|
| `app.py` | 应用工厂：FastMCP 创建、工具注册、生命周期、`/health`、鉴权中间件 |
| `server.py` | 进程入口：日志 + 加载配置 + uvicorn（`python -m mcp_multimodal.server`） |
| `config.py` | 配置模型与 YAML / 环境变量加载 |
| `core/` | 异常类型、请求级 API Key 上下文、统一工具错误响应 |
| `infrastructure/` | HTTP 传输、BigModel API、URL 文件来源、Playwright 截图 |
| `tools/` | 8 个 MCP 工具及统一注册表 |

依赖方向：

```text
server → app → tools → infrastructure → core
                              ↘ config
```

- `core` 不依赖业务与工具。
- `infrastructure` 只依赖 `core` 与 `config`。
- `tools` 依赖 `infrastructure` 与 `core`，不直接管理 HTTP 连接。
- `app` 负责把具体实现装配给工具；`server` 只做进程启动。

## 验证

```bash
cd mcp-multimodal
python -m pytest -q
```
