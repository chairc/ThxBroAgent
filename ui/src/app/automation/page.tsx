import { TaskManagementPanel } from '@/components/automation/task-management-panel'

/**
 * 自动化任务管理页
 *
 * 三视图: 已配置(定时任务) / 执行历史 / 任务模板
 * 入口: 左侧边栏「自动化」导航项
 */
export default function AutomationPage() {
  return <TaskManagementPanel />
}
