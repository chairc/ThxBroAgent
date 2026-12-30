# automation/scheduling

定时任务调度与执行

> 目录形态：能力子包｜规范：[APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
executor.py
scheduled_tasks.py
scheduler.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `executor.py` | `TaskExecutor` | 自动化任务执行器: 无状态执行管线, 被调度器(自动)与路由(手动触发)共用 |
| `scheduled_tasks.py` | `ScheduledTaskMixin` | 定时任务子域：CRUD、启停、手动触发与调度字段校验 |
| `scheduler.py` | `TaskScheduler` | 定时任务调度器: APScheduler AsyncIOScheduler 封装 |

## 依赖

- 跨业务域：`agents`、`errors`、`sessions`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/application/automation/service.py`、`app/bootstrap/wiring/automation.py`

## 扩展指引

- 新增文件只服务本能力；被其它能力复用时上提到域根的 `base.py` / `constants.py` / `models.py`，不要跨子包直接 import。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../../.specs/APPLICATION_LAYOUT.md) 为准。

`scheduler.py` 统一挂载与对账，回调锁内复核排程并消费一次性任务，超过漏跑宽限只关闭。`executor.py` 使用已认领的任务快照，保留手动和事件执行入口。`scheduled_tasks.py` 编辑和启停在同一事务内复核权限，停用或改事件时清空下次时间。

`scheduler.py` 使用与保存相同的构造函数并隔离历史非法排程。`scheduled_tasks.py` 创建、编辑和启用均先校验，显式空值只允许可空字段；`_apply_task_updates` 采用直接字段表驱动赋值，事件配置收敛与必填校验由 `_converge_task_schedule` 承载。`triggers.py` 统一时间与五段 Cron 的构造和报错。

`executor.py` 按明确结束、等待、异常区分自动执行结果，等待释放租约不终止会话。`executor.py` 的 AgentService 经提供者惰性解析并缓存，未配置可用模型时执行器仍可构建（任务列表/调度不受阻），仅实际触发对话时抛出未配置模型错误。
