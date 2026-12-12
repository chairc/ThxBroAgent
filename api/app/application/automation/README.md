# automation

自动化任务：定时/模板任务、Webhook 与 MCP 事件触发、例程与执行历史

> 目录形态：能力型｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
base.py
constants.py
events/
    __init__.py
    dispatch.py
    mcp_events.py
    mcp_subscriber.py
    webhook.py
executions/
    __init__.py
    queries.py
routines/
    __init__.py
    service.py
scheduling/
    __init__.py
    executor.py
    scheduled_tasks.py
    scheduler.py
service.py
templates/
    __init__.py
    template_tasks.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `base.py` | `AutomationBaseMixin` | 自动化子域共享基类：依赖注入与归属校验 |
| `constants.py` | — | 自动化子域共享常量 |
| `service.py` | `AutomationService` | 自动化任务应用服务门面 |

- `events/`：MCP 事件订阅与 Webhook/MCP 事件触发
- `executions/`：自动化执行历史查询
- `routines/`：例程服务
- `scheduling/`：定时任务调度与执行
- `templates/`：模板任务

## 依赖

- 跨业务域：`agents`、`errors`、`identity`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/bootstrap/wiring/automation.py`、`app/interfaces/http/automation/routine_routes.py`、`app/interfaces/http/automation/scheduled_task_routes.py`、`app/interfaces/http/automation/task_execution_routes.py`、`app/interfaces/http/automation/template_task_routes.py`、`app/interfaces/http/automation/webhook_routes.py`

## 扩展指引

- 新增能力 → 新建能力子包并保留一个可独立构造的主类；两个能力共用时上提到 `base.py` / `constants.py` / `models.py`。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`base.py` 写操作复用调用方事务锁定并检查任务归属。
