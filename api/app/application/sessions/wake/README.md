# sessions/wake

会话唤醒

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `SessionWakeService`；函数：`spawn_wake_task` | E3会话唤醒服务: 后台任务完成回流唤醒 + 外部事件直通注入(共用基座) |

## 依赖

- 跨业务域：`agents`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/agents/task/factory.py`、`app/application/automation/events/dispatch.py`、`app/bootstrap/wiring/sessions.py`、`app/interfaces/http/sandbox/sandbox_callback_routes.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。
