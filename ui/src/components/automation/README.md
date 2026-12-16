# ui/src/components/automation

`execution-history-list.tsx` 搜索、分页使用同一查询结果。`task-session-history.tsx` 按任务查询使用服务端 page_size 限制。`history-options.ts` 统一两个视图的筛选与展示。

`history-options.ts` 支持展示和筛选等待中。

## 资产权限门控

- `task-management-panel.tsx` 按 `asset.automation.read` 门控：无读码不挂载四个子视图（零请求）并提示无权限；无 `asset.automation.write` 时展示只读提示并向子视图传入 `canWrite=false`。
- `scheduled-task-list.tsx` / `template-task-list.tsx` / `execution-history-list.tsx` / `routine-list.tsx` 仅读码时隐藏新建、启停、触发、编辑、删除入口。
- `task-management-panel.test.tsx` 与 `scheduled-task-list.test.tsx` 覆盖三态门控断言。
