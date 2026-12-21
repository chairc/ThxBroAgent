# interfaces/schemas/sessions

会话/事件/排队/任务账本 Schema 与事件→SSE 映射。

## 目录结构

```text
sessions/
├── __init__.py  # 包入口
├── event.py  # 事件到 SSE 映射。
├── session.py  # 会话 HTTP DTO。
├── session_queue.py  # 会话排队执行接口模型(P1-3)
└── task_ledger.py  # 任务账本接口响应模型(只读投影, 不含内部路径/密钥)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `event.py` | 事件到 SSE 映射（含 `message.ask_options` 与 `message.is_heartbeat` 透传）。 |
| `session.py` | 会话 HTTP DTO。 |
| `session_queue.py` | 会话排队执行接口模型(P1-3) |
| `task_ledger.py` | 任务账本接口响应模型(只读投影, 不含内部路径/密钥) |

## 依赖与边界

- 只定义请求/响应 DTO 与事件→SSE 投影；不得包含 IO、业务决策或数据库访问。
- 字段变更遵循契约只增不改：新增字段可选且有默认值，前端对缺字段降级。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/schemas/README.md](../README.md)
