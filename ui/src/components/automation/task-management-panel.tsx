'use client'

import { useState } from 'react'
import { PageHeader } from '@/components/ui/page-header'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { ScheduledTaskList } from './scheduled-task-list'
import { TemplateTaskList } from './template-task-list'
import { ExecutionHistoryList } from './execution-history-list'
import { RoutineList } from './routine-list'

type ViewType = 'scheduled' | 'history' | 'template' | 'routine'

const VIEW_OPTIONS: { value: ViewType; label: string }[] = [
  { value: 'scheduled', label: '已配置' },
  { value: 'history', label: '执行历史' },
  { value: 'template', label: '任务模板' },
  { value: 'routine', label: '例程' },
]

/**
 * 自动化管理面板(主页容器)
 *
 * 视图切换用分段控件实现(§2.6-5: 不引入Tabs依赖)
 * 四视图: 已配置(定时任务) / 执行历史 / 任务模板 / 例程(Q5)
 *
 * 侧边栏折叠时标题区显示展开按钮(与chat-header/session-header一致)
 */
export function TaskManagementPanel() {
  const [view, setView] = useState<ViewType>('scheduled')

  return (
    <div className="flex flex-col h-full">
      <PageHeader
        title="自动化"
        description="配置和管理自动化任务, 让系统按计划执行工作流"
      />

      {/* 视图切换 */}
      <div className="px-6 py-3 border-b bg-background">
        <SegmentedControl
          options={VIEW_OPTIONS}
          value={view}
          onChange={setView}
          ariaLabel="自动化视图"
        />
      </div>

      {/* 内容区 */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {view === 'scheduled' && <ScheduledTaskList />}
        {view === 'history' && <ExecutionHistoryList />}
        {view === 'template' && <TemplateTaskList />}
        {view === 'routine' && <RoutineList />}
      </div>
    </div>
  )
}
