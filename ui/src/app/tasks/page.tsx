import { TaskLedgerView } from '@/components/tasks/task-ledger-view'

/**
 * 任务总览页(助理层P0)
 *
 * 入口: 左侧边栏「任务总览」(TASK_LEDGER_ENABLED=on 时显示)。
 * 只读聚合进行中/最近完成/工作产物, 每条跳回原会话。
 */
export default function TasksPage() {
  return <TaskLedgerView />
}
