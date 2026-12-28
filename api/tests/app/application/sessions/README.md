# api/tests/app/application/sessions

会话应用层测试：分支创建隔离与跨会话召回分支隔离。

## 目录内容

| 文件 | 覆盖内容 |
| --- | --- |
| `test_session_branch_isolation.py` | 同源分支家族整体排除、`include_current` 行为、独立会话正常召回、血缘解析失败关闭、错误锚点分叉事件与记忆隔离 |
| `test_task_ledger.py` | 任务账本：空账本零计数、进行中排序与互斥计数、重复行投影一致、上限截断、产物过滤映射、子任务视图开关/限制/未知状态、信号与来源开关、UoW 查询顺序与范围、无候选跳过子任务查询、仓储异常透传 |

## 验证方式

```bash
cd api
python -m pytest tests/app/application/sessions -q
```
