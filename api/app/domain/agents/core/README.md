# domain/agents/core

Agent 基类、Token 计数、LLM 档位路由与 MCP 事件总线。

## 目录结构

```text
core/
├── __init__.py  # 包入口
├── agent_base.py  # Agent 公共基类门面（构造、提示词、工具装配与 invoke 主编排）。
├── agent_llm.py  # LLM 非流式/流式调用、分片累积与降级 Mixin。
├── agent_streaming.py  # 最终答案与思考内容切片推送 Mixin。
├── agent_tool.py  # 工具缓存/去重、重试、双层失败熔断与归档预截断 Mixin。
├── agent_tool_messages.py  # tool_call 解析与工具消息组装 Mixin。
├── agent_invoke.py  # 串行/并行工具批次执行与最终答案发射 Mixin。
├── agent_memory_ops.py  # 记忆持久化、压缩与消息修复 Mixin。
├── agent_budget_guidance.py  # 预算观测、会话超时与 shell 频次引导 Mixin。
├── llm_tier_router.py  # LLM快慢分级路由(E1): 轻量任务的模型档位解析
├── mcp_event_bus.py  # MCP服务端推送事件总线(Q4 mcp_event触发入口)
└── token_counter.py  # 基于 tiktoken 的 token 计数器，用于触发 memory 压缩阈值判定
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `agent_base.py` | Agent 公共基类门面。 |
| `agent_llm.py` | LLM 调用与流式累积/降级 Mixin。 |
| `agent_streaming.py` | 最终答案/思考切片推送 Mixin。 |
| `agent_tool.py` | 工具执行、熔断与结果治理 Mixin。 |
| `agent_tool_messages.py` | tool_call 解析与工具消息组装 Mixin。 |
| `agent_invoke.py` | invoke 工具批次与最终答案 Mixin。 |
| `agent_memory_ops.py` | 记忆压缩、刷盘与消息修复 Mixin。 |
| `agent_budget_guidance.py` | 预算与会话超时引导 Mixin。 |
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
