# agents/queued_execution

同会话排队执行

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `EnqueueResult`、`QueuedExecutionService` | 同会话排队执行服务(P1-3) |

## 依赖

- 跨业务域：无
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/queue.py`、`app/interfaces/http/sessions/session_queue_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
