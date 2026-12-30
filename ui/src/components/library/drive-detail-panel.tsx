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

/**
 * 文件库详情面板: 按视口选择宽屏分栏或窄屏覆盖层, 并切换编辑器与预览
 *
 * 由 DriveManager 消费: 详情内容只定义一次, 宽屏分栏与窄屏覆盖层二选一渲染,
 * 不重复挂载编辑器/预览; 未选中条目时不渲染任何内容。
 */

import { ArrowLeft } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ResizablePanel } from '@/components/preview/resizable-panel'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import type { DriveContentData, DriveEntry } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { useIsWideScreen } from '@/hooks/use-mobile'
import { DriveEditor } from './drive-editor'
import { DrivePreview } from './drive-preview'

/** 详情面板属性 */
export type DriveDetailPanelProps = Readonly<{
  /** 当前选中的条目, 为空时不渲染 */
  selected: DriveEntry | null
  /** 当前条目正文数据 */
  content: DriveContentData | null
  /** 正文是否加载中 */
  contentLoading: boolean
  /** 是否处于编辑态 */
  editing: boolean
  /** 已收藏条目 id 集合 */
  favoriteIds: ReadonlySet<string>
  /** 是否有写权限 */
  canWrite: boolean
  /** 切换编辑态 */
  onEditingChange: (editing: boolean) => void
  /** 窄屏返回或关闭编辑器时清空选中 */
  onCloseSelected: () => void
  /** 编辑器保存成功 */
  onSaved: (entry: DriveEntry) => void
  /** 下载条目 */
  onDownload: (entry: DriveEntry) => void
  /** 加入对话 */
  onAddToChat: (entry: DriveEntry) => void
  /** 打开共享弹窗 */
  onShare: (entry: DriveEntry) => void
  /** 打开 Agent 授权弹窗 */
  onAgent: (entry: DriveEntry) => void
  /** 切换收藏 */
  onToggleFavorite: (entry: DriveEntry) => void
}>

/**
 * 文件库详情面板
 *
 * 有写权限且处于编辑态的非二进制条目渲染编辑器, 其余渲染预览;
 * 宽屏渲染可拖拽分栏, 窄屏渲染带返回按钮的全屏覆盖层。
 */
export function DriveDetailPanel({
  selected,
  content,
  contentLoading,
  editing,
  favoriteIds,
  canWrite,
  onEditingChange,
  onCloseSelected,
  onSaved,
  onDownload,
  onAddToChat,
  onShare,
  onAgent,
  onToggleFavorite,
}: DriveDetailPanelProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  /** 宽屏: 详情以可拖拽分栏呈现; 窄屏: 全屏覆盖层, 避免重复挂载编辑器 */
  const wideScreen = useIsWideScreen()

  if (!selected) return null

  const editorVisible = canWrite && editing && selected.content_kind !== 'binary'
  const detailContent = editorVisible ? (
    <DriveEditor
      entry={selected}
      initialContent={content?.text_content ?? ''}
      initialUpdatedAt={content?.updated_at ?? selected.updated_at}
      onSaved={onSaved}
      onClose={() => {
        // 窄屏关闭编辑器直接回到列表, 宽屏回到同栏预览
        onEditingChange(false)
        if (!wideScreen) onCloseSelected()
      }}
    />
  ) : (
    <DrivePreview
      entry={selected}
      content={content}
      loading={contentLoading}
      favorite={favoriteIds.has(selected.entry_id)}
      onEdit={() => onEditingChange(true)}
      onDownload={() => onDownload(selected)}
      onAddToChat={() => onAddToChat(selected)}
      onShare={() => onShare(selected)}
      onAgent={() => onAgent(selected)}
      onToggleFavorite={() => onToggleFavorite(selected)}
      canWrite={canWrite}
    />
  )

  if (wideScreen) {
    return (
      <ResizablePanel
        key={selected.entry_id}
        storageKey="drive-detail-panel-width"
        defaultWidth={520}
        className={cn('flex flex-col border-l', motionEnabled && 'motion-fade-up')}
      >
        {/* 面板内层是块级容器(非 flex), 这里用 h-full 而非 flex-1 才能拿到确定高度 */}
        <div className="flex h-full min-h-0 flex-col">{detailContent}</div>
      </ResizablePanel>
    )
  }

  return (
    <aside
      key={selected.entry_id}
      className={cn(
        'fixed inset-0 z-40 flex flex-col bg-background',
        motionEnabled && 'motion-fade-up'
      )}
    >
      <div className="flex shrink-0 items-center border-b px-2 py-1.5">
        <Button
          variant="ghost"
          size="sm"
          aria-label={t('library.common.back')}
          onClick={onCloseSelected}
        >
          <ArrowLeft className="size-4" />
          {t('library.common.back')}
        </Button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col">{detailContent}</div>
    </aside>
  )
}
