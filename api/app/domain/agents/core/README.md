# domain/agents/core

Agent 基类、Token 计数、LLM 档位路由与 MCP 事件总线。

## 目录结构

```text
core/
├── __init__.py  # 包入口
├── agent_base.py  # Agent 公共基类。
├── llm_tier_router.py  # LLM快慢分级路由(E1): 轻量任务的模型档位解析
├── mcp_event_bus.py  # MCP服务端推送事件总线(Q4 mcp_event触发入口)
└── token_counter.py  # 基于 tiktoken 的 token 计数器，用于触发 memory 压缩阈值判定
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `agent_base.py` | Agent 公共基类。 |
| `llm_tier_router.py` | LLM快慢分级路由(E1): 轻量任务的模型档位解析 |
| `mcp_event_bus.py` | MCP服务端推送事件总线(Q4 mcp_event触发入口) |
| `token_counter.py` | 基于 tiktoken 的 token 计数器，用于触发 memory 压缩阈值判定 |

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
- 上层包：[domain/agents/README.md](../README.md)
