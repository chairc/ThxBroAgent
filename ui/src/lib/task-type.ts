import {
  Bot,
  CalendarClock,
  FileText,
  GitFork,
  PenLine,
  Users,
  Workflow,
  type LucideIcon,
} from 'lucide-react'

/**
 * 任务/线索类型的统一展示配置(图标 + 文案)
 *
 * 同一条线索可能出现在多个入口: 左栏会话列表、任务总览(账本)。
 * 两处必须用同一套标签, 否则用户会对"子任务/Bot 委派"产生两套心智。
 *
 * - scheduled/template: 合并任务条目的类型标记(左栏既有)
 * - manual/worker/bot/automation/fork: 账本线索来源(后端派生, 只读)
 */
export const TASK_TYPE_CONFIG: Record<string, { icon: LucideIcon; label: string }> = {
  scheduled: { icon: CalendarClock, label: '定时' },
  template: { icon: FileText, label: '模板' },
  manual: { icon: PenLine, label: '手动创建' },
  worker: { icon: Users, label: '子任务' },
  bot: { icon: Bot, label: 'Bot 委派' },
  automation: { icon: Workflow, label: '自动化' },
  fork: { icon: GitFork, label: '分叉' },
}
