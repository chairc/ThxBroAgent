# infrastructure/persistence/automation/repositories

自动化任务仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_scheduled_task_repository.py  # 定时任务数据库仓储
├── db_template_task_repository.py  # 模板任务数据库仓储
├── db_task_execution_repository.py  # 任务执行记录数据库仓储
└── db_routine_repository.py  # 自动化例程数据库仓储
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_scheduled_task_repository.py` | 定时任务数据库仓储，实现 `ScheduledTaskRepository` |
| `db_template_task_repository.py` | 模板任务数据库仓储，实现 `TemplateTaskRepository` |
| `db_task_execution_repository.py` | 任务执行记录数据库仓储，实现 `TaskExecutionRepository` |
| `db_routine_repository.py` | 自动化例程数据库仓储，由 UoW 聚合使用 |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；SQL 与事务在本层收口。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/automation/README.md](../README.md)

`db_task_execution_repository.py` 自动筛选涵盖所有非手动执行，列表和总数共用条件。

`db_scheduled_task_repository.py` 使用行锁串行化排程编辑与自动消费。
