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
import { useI18n } from '@/i18n/provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useMotion } from '@/providers/motion-provider'
import { KnowledgeManager } from '@/components/knowledge/knowledge-manager'
import { AssetNoPermission } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { DriveManager } from './drive-manager'
import { cn } from '@/lib/utils'

type LibraryTab = 'knowledge' | 'files'

/**
 * 资料库外壳
 *
 * 单入口双标签：知识库复用现有管理面板，文件库为新增能力。
 * 开关关闭时退化为原知识库页面，行为与改造前一致；
 * 按 asset.library.knowledge.read / asset.library.drive.read 分别显示标签与挂载面板。
 */
export function LibraryShell() {
  const { t } = useI18n()
  const features = useUiFeatures()
  const { enabled: motionEnabled } = useMotion()
  const { canRead: canReadKnowledge } = useAssetPermission('asset.library.knowledge.read')
  const { canRead: canReadDrive } = useAssetPermission('asset.library.drive.read')
  const [tab, setTab] = useState<LibraryTab>('knowledge')

  if (!features.library) {
    return canReadKnowledge ? <KnowledgeManager /> : <AssetNoPermission />
  }

  const allowedTabs: LibraryTab[] = [
    ...(canReadKnowledge ? (['knowledge'] as const) : []),
    ...(canReadDrive ? (['files'] as const) : []),
  ]
  if (allowedTabs.length === 0) {
    return <AssetNoPermission />
  }
  const activeTab: LibraryTab = allowedTabs.includes(tab) ? tab : allowedTabs[0]

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        title={t('library.title')}
        description={t('library.description')}
        actions={
          <div className="flex items-center gap-1 rounded-md border p-0.5" role="tablist">
            {allowedTabs.map((value) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={activeTab === value}
                className={cn(
                  'cursor-pointer rounded px-3 py-1 text-sm transition-colors',
                  activeTab === value
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-muted'
                )}
                onClick={() => setTab(value)}
              >
                {t(value === 'knowledge' ? 'library.tab.knowledge' : 'library.tab.files')}
              </button>
            ))}
          </div>
        }
      />
      <div className="min-h-0 flex-1">
        {canReadKnowledge && (
          <div
            className={cn(
              'h-full',
              activeTab !== 'knowledge' && 'hidden',
              motionEnabled && activeTab === 'knowledge' && 'motion-fade-up'
            )}
          >
            <KnowledgeManager />
          </div>
        )}
        {canReadDrive && (
          <div
            className={cn(
              'h-full',
              activeTab !== 'files' && 'hidden',
              motionEnabled && activeTab === 'files' && 'motion-fade-up'
            )}
          >
            <DriveManager shareLinkEnabled={features.library_share_link} />
          </div>
        )}
      </div>
    </div>
  )
}
