# infrastructure/external/task_callback

Redis Stream 异步任务回调实现。

## 目录结构

```text
task_callback/
├── __init__.py  # 包入口
└── redis_stream_task_callback.py  # 基于 Redis Stream 的异步任务回调通知实现()
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `redis_stream_task_callback.py` | 基于 Redis Stream 的异步任务回调通知实现() |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
