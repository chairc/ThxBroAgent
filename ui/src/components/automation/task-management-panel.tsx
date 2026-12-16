// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

'use client'

import { useState } from 'react'
import { PageHeader } from '@/components/ui/page-header'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { ScheduledTaskList } from './scheduled-task-list'
import { TemplateTaskList } from './template-task-list'
import { ExecutionHistoryList } from './execution-history-list'
import { RoutineList } from './routine-list'

type ViewType = 'scheduled' | 'history' | 'template' | 'routine'

const VIEW_OPTIONS: { value: ViewType; key: MessageKey }[] = [
  { value: 'scheduled', key: 'automation.panel.scheduled' },
  { value: 'history', key: 'automation.panel.history' },
  { value: 'template', key: 'automation.panel.template' },
  { value: 'routine', key: 'automation.panel.routine' },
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
  const { t } = useI18n()
  const [view, setView] = useState<ViewType>('scheduled')
  const { canRead, canWrite } = useAssetPermission(
    'asset.automation.read',
    'asset.automation.write',
  )

  if (!canRead) {
    return <AssetNoPermission />
  }

  return (
    <div className="flex flex-col h-full">
      <PageHeader
        title={t('automation.panel.title')}
        description={t('automation.panel.description')}
      />

      {/* 视图切换 */}
      <div className="px-6 py-3 border-b bg-background">
        <SegmentedControl
          options={VIEW_OPTIONS.map((option) => ({ value: option.value, label: t(option.key) }))}
          value={view}
          onChange={setView}
          ariaLabel={t('automation.panel.ariaLabel')}
        />
      </div>

      {!canWrite && <AssetReadonlyHint className="mx-6 mt-3" />}

      {/* 内容区 */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {view === 'scheduled' && <ScheduledTaskList canWrite={canWrite} />}
        {view === 'history' && <ExecutionHistoryList canWrite={canWrite} />}
        {view === 'template' && <TemplateTaskList canWrite={canWrite} />}
        {view === 'routine' && <RoutineList canWrite={canWrite} />}
      </div>
    </div>
  )
}
