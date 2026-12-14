'use client'

import { useState } from 'react'
import { PageHeader } from '@/components/ui/page-header'
import { useI18n } from '@/i18n/provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useMotion } from '@/providers/motion-provider'
import { KnowledgeManager } from '@/components/knowledge/knowledge-manager'
import { DriveManager } from './drive-manager'
import { cn } from '@/lib/utils'

type LibraryTab = 'knowledge' | 'files'

/**
 * 资料库外壳
 *
 * 单入口双标签：知识库复用现有管理面板，文件库为新增能力。
 * 开关关闭时退化为原知识库页面，行为与改造前一致。
 */
export function LibraryShell() {
  const { t } = useI18n()
  const features = useUiFeatures()
  const { enabled: motionEnabled } = useMotion()
  const [tab, setTab] = useState<LibraryTab>('knowledge')

  if (!features.library) {
    return <KnowledgeManager />
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        title={t('library.title')}
        description={t('library.description')}
        actions={
          <div className="flex items-center gap-1 rounded-md border p-0.5" role="tablist">
            {(['knowledge', 'files'] as LibraryTab[]).map((value) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={tab === value}
                className={cn(
                  'cursor-pointer rounded px-3 py-1 text-sm transition-colors',
                  tab === value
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
        <div
          className={cn(
            'h-full',
            tab !== 'knowledge' && 'hidden',
            motionEnabled && tab === 'knowledge' && 'motion-fade-up'
          )}
        >
          <KnowledgeManager />
        </div>
        <div
          className={cn(
            'h-full',
            tab !== 'files' && 'hidden',
            motionEnabled && tab === 'files' && 'motion-fade-up'
          )}
        >
          <DriveManager shareLinkEnabled={features.library_share_link} />
        </div>
      </div>
    </div>
  )
}
