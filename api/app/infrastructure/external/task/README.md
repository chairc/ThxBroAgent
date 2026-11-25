# infrastructure/external/task

Redis 任务注册表（多 Worker 共享）。

## 目录结构

```text
task/
├── __init__.py  # 包入口
└── redis_stream_task.py  # Task Registry Redis 化(多Worker共享)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `redis_stream_task.py` | Task Registry Redis 化(多Worker共享) |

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
