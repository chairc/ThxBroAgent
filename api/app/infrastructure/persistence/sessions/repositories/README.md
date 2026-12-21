# infrastructure/persistence/sessions/repositories

会话与事件仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_session_queue_repository.py  # 会话排队消息 PostgreSQL 仓库实现
├── session_queue_mapping.py  # 队列状态集合与数据库行映射
├── session_queue_recovery.py  # 队列过期、租约恢复与终态清理
├── db_session_repository.py  # 会话仓储组合入口与生命周期操作
├── session_event_repository.py  # 事件读写、搜索及事件行表适配
├── session_file_repository.py  # 会话文件读写及版本整理
├── session_ledger_repository.py  # 会话账本查询
├── session_memory_repository.py  # 会话记忆读写
└── session_repository_support.py  # 会话仓储共享映射与纯函数
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_session_queue_repository.py` | 会话排队消息 PostgreSQL 仓库实现 |
| `session_queue_mapping.py` | 队列持久化状态集合与领域映射 |
| `session_queue_recovery.py` | 队列过期、租约恢复与终态清理实现 |
| `db_session_repository.py` | 实现 `SessionRepository` 端口，持有共享数据库会话并组合内部职责模块 |
| `session_event_repository.py` | 事件读写、增量读取、搜索与事件行表回退逻辑 |
| `session_file_repository.py` | 会话文件读写、文件版本整理与未完成文件查询 |
| `session_ledger_repository.py` | 会话与 worker 账本查询 |
| `session_memory_repository.py` | 会话记忆读写 |
| `session_repository_support.py` | 事件、时间和文件版本处理的共享纯函数与 schema 单例 |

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
- 上层包：[infrastructure/persistence/sessions/README.md](../README.md)

`db_session_repository.py` 以 DELETE RETURNING 结果清除关联事件并登记文件编号，覆盖单条、空会话和任务批量删除。

`session_ledger_repository.py` 一次查询合并全部活跃主会话和限量历史，保留用户与子任务边界。

`db_session_repository.py` 的 `get_branch_session_ids` 以递归 CTE 沿 `forked_from_session_id` 与 `parent_session_id` 双向边计算分支家族；`session_event_repository.py` 的 `search_events` 支持 `exclude_session_ids` 批量排除同一分支家族会话。
