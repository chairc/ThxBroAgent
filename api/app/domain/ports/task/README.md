# domain/ports/task

任务、消息队列、回调、异步句柄与变更总线端口。

## 目录结构

```text
task/
├── __init__.py  # 包入口
├── async_handle_registry.py  # 异步句柄注册表端口（跨副本异步任务句柄绑定与认领）。
├── callback.py  # 异步任务回调通知协议()
├── change_bus.py  # 自动化任务排程变更事件总线(领域端口)
├── message_queue.py  # 消息队列端口。
├── poll_stats.py  # MCP 工具轮询统计采集器端口。
└── task.py  # 任务端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `async_handle_registry.py` | 异步句柄注册表端口（跨副本异步任务句柄绑定与认领）。 |
| `callback.py` | 异步任务回调通知协议() |
| `change_bus.py` | 自动化任务排程变更事件总线(领域端口) |
| `message_queue.py` | 消息队列端口。 |
| `poll_stats.py` | MCP 工具轮询统计采集器端口。 |
| `task.py` | 任务端口。 |

## 依赖与边界

- 只定义 Protocol / 数据契约，不引入具体实现；实现位于 `infrastructure/external` 或 `infrastructure/storage`。
- 端口变更属于契约变更，必须同步实现与调用方，并在规格中说明影响面。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/ports/README.md](../README.md)
