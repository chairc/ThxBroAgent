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

import { useMemo, useState, type CSSProperties } from 'react'
import { FileText, Loader2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ChatMessage } from '@/components/chat/chat-message'
import { PlanPanel } from '@/components/chat/plan-panel'
import { FilePreviewPanel } from '@/components/preview/file-preview-panel'
import { EmbeddedVNC } from '@/components/vnc/embedded-vnc'
import { ReplayViewPanel } from '@/components/admin/replay-view-panel'
import { useSessionDetail } from '@/hooks/use-session-detail'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { Session, SessionFile } from '@/lib/api/types'
import {
  eventsToTimeline,
  getLatestPlanFromEvents,
  sessionFileToAttachment,
  type AttachmentFile,
  type TimelineItem,
} from '@/lib/session/session-events'
import { cn, formatFileSize } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'

/** 会话状态标签与样式映射(pending/running/waiting/completed四态) */
export const SESSION_STATUS_META: Record<string, { labelKey: MessageKey; className: string }> = {
  pending: { labelKey: 'admin.users.sessionStatus.pending', className: 'bg-muted text-muted-foreground border-border' },
  running: { labelKey: 'admin.users.sessionStatus.running', className: 'bg-info-50 dark:bg-info-950/40 text-info-700 dark:text-info-300 border-info-200 dark:border-info-800' },
  waiting: { labelKey: 'admin.users.sessionStatus.waiting', className: 'bg-warning-50 dark:bg-warning-950/40 text-warning-700 dark:text-warning-300 border-warning-200 dark:border-warning-800' },
  completed: { labelKey: 'admin.users.sessionStatus.completed', className: 'bg-success-50 dark:bg-success-950/40 text-success-700 dark:text-success-300 border-success-200 dark:border-success-800' },
}

/** 未知状态兜底样式 */
export const SESSION_STATUS_UNKNOWN = {
  labelKey: 'admin.users.sessionStatus.unknown' as MessageKey,
  className: 'bg-muted text-muted-foreground border-border',
}

type SessionTimelineBodyProps = Readonly<{
  loading: boolean
  error: Error | null
  planSteps: ReturnType<typeof getLatestPlanFromEvents>
  timeline: TimelineItem[]
  uniqueFiles: SessionFile[]
}>

/**
 * 时间线主体：加载态、错误态与消息列表
 *
 * Args:
 *   loading: 是否正在加载会话详情
 *   error: 加载失败错误
 *   planSteps: 最近一次计划步骤
 *   timeline: 事件转换后的时间线条目
 *   uniqueFiles: 去重后的会话文件
 */
function SessionTimelineBody({
  loading,
  error,
  planSteps,
  timeline,
  uniqueFiles,
}: SessionTimelineBodyProps) {
  const { t } = useI18n()
  if (loading) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
        <Loader2 className="mr-2 size-4 animate-spin" />
        {t('admin.users.session.loadingContent')}
      </div>
    )
  }
  if (error) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-destructive">
        {error.message || t('admin.users.session.loadDetailFailed')}
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-3">
      <PlanPanel steps={planSteps} />
      {timeline.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">
          {t('admin.users.session.noMessages')}
        </p>
      ) : (
        timeline.map((item, index) => {
          const hasFollowingAction =
            item.kind === 'thought' &&
            timeline.slice(index + 1).some(
              (t) => t.kind === 'step' || t.kind === 'tool' || t.kind === 'assistant',
            )
          return (
            <ChatMessage
              key={item.id}
              item={item}
              hasFollowingAction={hasFollowingAction}
              sessionFiles={uniqueFiles}
            />
          )
        })
      )}
    </div>
  )
}

type SessionDetailMainPaneProps = Readonly<{
  sessionId: string
  loading: boolean
  error: Error | null
  planSteps: ReturnType<typeof getLatestPlanFromEvents>
  timeline: TimelineItem[]
  uniqueFiles: SessionFile[]
}>

/**
 * 左侧主视图：消息时间线 / S2 聚合复盘切换
 *
 * Args:
 *   sessionId: 会话标识
 *   loading: 是否正在加载会话详情
 *   error: 加载失败错误
 *   planSteps: 最近一次计划步骤
 *   timeline: 事件转换后的时间线条目
 *   uniqueFiles: 去重后的会话文件
 */
function SessionDetailMainPane({
  sessionId,
  loading,
  error,
  planSteps,
  timeline,
  uniqueFiles,
}: SessionDetailMainPaneProps) {
  const { t } = useI18n()
  /** 左侧主视图: 消息时间线 / S2聚合复盘(审计) */
  const [mainTab, setMainTab] = useState<'timeline' | 'replay'>('timeline')
  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <div className="flex shrink-0 items-center gap-1 border-b px-4 py-2">
        <Button
          size="sm"
          variant={mainTab === 'timeline' ? 'secondary' : 'ghost'}
          onClick={() => setMainTab('timeline')}
          className="cursor-pointer"
        >
          {t('admin.users.session.timeline')}
        </Button>
        <Button
          size="sm"
          variant={mainTab === 'replay' ? 'secondary' : 'ghost'}
          onClick={() => setMainTab('replay')}
          className="cursor-pointer"
        >
          {t('admin.users.session.replay')}
        </Button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
        {mainTab === 'replay' ? (
          <ReplayViewPanel sessionId={sessionId} />
        ) : (
          <SessionTimelineBody
            loading={loading}
            error={error}
            planSteps={planSteps}
            timeline={timeline}
            uniqueFiles={uniqueFiles}
          />
        )}
      </div>
    </div>
  )
}

type SessionFileListProps = Readonly<{
  uniqueFiles: SessionFile[]
  onPreviewFile: (file: AttachmentFile) => void
}>

/**
 * 会话文件列表
 *
 * Args:
 *   uniqueFiles: 去重后的会话文件
 *   onPreviewFile: 点击文件后打开预览
 */
function SessionFileList({ uniqueFiles, onPreviewFile }: SessionFileListProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  return (
    <div className="h-full overflow-y-auto p-3">
      <div className={cn('flex flex-col gap-1.5', motionEnabled && 'motion-fade-up')}>
        {uniqueFiles.map((file, index) => (
          <button
            key={file.id}
            type="button"
            onClick={() => onPreviewFile(sessionFileToAttachment(file))}
            className={cn(
              'flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 cursor-pointer',
              motionEnabled && 'motion-list-item',
            )}
            style={
              motionEnabled
                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                : undefined
            }
            title={t('admin.users.session.preview', { name: file.filename })}
          >
            <FileText className="size-4 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate text-xs">{file.filename}</span>
            <span className="shrink-0 text-xs text-muted-foreground">
              {formatFileSize(file.size)}
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}

type SessionSideContentProps = Readonly<{
  sideTab: 'files' | 'vnc'
  previewFile: AttachmentFile | null
  loading: boolean
  uniqueFiles: SessionFile[]
  hasSandbox: boolean
  sessionId: string
  onPreviewFileChange: (file: AttachmentFile | null) => void
}>

/**
 * 右侧资源面板内容：文件预览 / 文件列表 / 沙箱远程桌面
 *
 * Args:
 *   sideTab: 当前右侧标签
 *   previewFile: 当前预览文件
 *   loading: 是否正在加载会话详情
 *   uniqueFiles: 去重后的会话文件
 *   hasSandbox: 会话是否具备沙箱
 *   sessionId: 会话标识
 *   onPreviewFileChange: 切换预览文件
 */
function SessionSideContent({
  sideTab,
  previewFile,
  loading,
  uniqueFiles,
  hasSandbox,
  sessionId,
  onPreviewFileChange,
}: SessionSideContentProps) {
  const { t } = useI18n()
  if (sideTab !== 'files') {
    return hasSandbox ? (
      <EmbeddedVNC sessionId={sessionId} />
    ) : (
      <div className="flex h-full items-center justify-center px-4 text-center text-xs text-muted-foreground">
        {t('admin.users.session.noSandbox')}
      </div>
    )
  }
  if (previewFile) {
    return <FilePreviewPanel file={previewFile} onClose={() => onPreviewFileChange(null)} />
  }
  if (loading) {
    return (
      <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
        {t('admin.users.session.loadingFiles')}
      </div>
    )
  }
  if (uniqueFiles.length === 0) {
    return (
      <div className="flex h-full items-center justify-center px-4 text-center text-xs text-muted-foreground">
        {t('admin.users.session.noFiles')}
      </div>
    )
  }
  return <SessionFileList uniqueFiles={uniqueFiles} onPreviewFile={onPreviewFileChange} />
}

type SessionDetailSidePaneProps = Readonly<{
  sessionId: string
  loading: boolean
  uniqueFiles: SessionFile[]
  hasSandbox: boolean
}>

/**
 * 右侧资源面板：文件 / 虚拟机标签与内容
 *
 * Args:
 *   sessionId: 会话标识
 *   loading: 是否正在加载会话详情
 *   uniqueFiles: 去重后的会话文件
 *   hasSandbox: 会话是否具备沙箱
 */
function SessionDetailSidePane({
  sessionId,
  loading,
  uniqueFiles,
  hasSandbox,
}: SessionDetailSidePaneProps) {
  const { t } = useI18n()
  /** 右侧资源面板: 文件预览 / 沙箱远程桌面 */
  const [sideTab, setSideTab] = useState<'files' | 'vnc'>('files')
  const [previewFile, setPreviewFile] = useState<AttachmentFile | null>(null)

  /** 切换右侧标签时关闭文件预览，避免残留上一文件 */
  const switchSideTab = (tab: 'files' | 'vnc') => {
    setSideTab(tab)
    setPreviewFile(null)
  }

  return (
    <aside className="flex h-64 shrink-0 flex-col border-t md:h-auto md:w-80 md:border-l md:border-t-0 lg:w-96">
      <div className="flex shrink-0 items-center gap-1 border-b px-3 py-2">
        <Button
          size="sm"
          variant={sideTab === 'files' ? 'secondary' : 'ghost'}
          onClick={() => switchSideTab('files')}
        >
          {t('admin.users.session.files')}{uniqueFiles.length > 0 ? ` (${uniqueFiles.length})` : ''}
        </Button>
        <Button
          size="sm"
          variant={sideTab === 'vnc' ? 'secondary' : 'ghost'}
          onClick={() => switchSideTab('vnc')}
        >
          {t('admin.users.session.vnc')}
        </Button>
      </div>

      <div className="min-h-0 flex-1">
        <SessionSideContent
          sideTab={sideTab}
          previewFile={previewFile}
          loading={loading}
          uniqueFiles={uniqueFiles}
          hasSandbox={hasSandbox}
          sessionId={sessionId}
          onPreviewFileChange={setPreviewFile}
        />
      </div>
    </aside>
  )
}

/**
 * 用户会话详情弹窗内容(只读)
 *
 * 复用会话详情页的消息时间线与计划面板样式, 在用户管理内直接查看,
 * 关闭后回到会话列表继续查看其他会话, 不离开系统管理页。
 */
export function UserSessionDetailContent({
  session,
  onClose,
}: {
  session: Session
  onClose: () => void
}) {
  // skipEmptyStream=true: 只读快照, 不打开 chat 空流(他人会话会被归属校验拒绝)
  const { t } = useI18n()
  const { session: detail, files, events, loading, error } = useSessionDetail(session.session_id, true)
  const timeline = useMemo(() => eventsToTimeline(events), [events])
  const planSteps = useMemo(() => getLatestPlanFromEvents(events), [events])
  const meta = SESSION_STATUS_META[detail?.status ?? session.status] || SESSION_STATUS_UNKNOWN
  const title = detail?.title || session.title || t('admin.users.session.untitled')
  const hasSandbox = !!detail?.sandbox_id
  /**
   * 文件去重: 会话文件接口可能同时返回同一物理文件的重复记录
   * (事件回显等), 按 id 保留最后一条, 与会话详情页 SessionHeader 的去重口径一致。
   * 不能按 filepath 去重: 后端同路径跨轮交付物按版本共存返回(旧版本带 (vN)
   * 后缀、id 不同), 按 filepath 会把多版本合并成一条。
   */
  const uniqueFiles = useMemo(() => {
    const byKey = new Map<string, SessionFile>()
    for (const file of files) {
      byKey.set(file.id || file.filepath || file.filename, file)
    }
    return Array.from(byKey.values())
  }, [files])

  return (
    <>
      <DialogHeader className="shrink-0 border-b px-6 py-4 pr-12">
        <div className="flex min-w-0 items-center gap-2">
          <DialogTitle className="truncate" title={title}>
            {title}
          </DialogTitle>
          <Badge variant="outline" className={`px-1.5 py-0 text-xs flex-shrink-0 ${meta.className}`}>
            {t(meta.labelKey)}
          </Badge>
        </div>
        <DialogDescription>
          {t('admin.users.session.readonlyHeader')}{' '}
          <span className="font-mono">{session.session_id}</span>
        </DialogDescription>
      </DialogHeader>

      <div className="flex min-h-0 min-w-0 flex-1 flex-col md:flex-row">
        {/* 左侧: 消息时间线 / 聚合复盘(S2审计) */}
        <SessionDetailMainPane
          sessionId={session.session_id}
          loading={loading}
          error={error}
          planSteps={planSteps}
          timeline={timeline}
          uniqueFiles={uniqueFiles}
        />

        {/* 右侧: 文件 / 虚拟机 */}
        <SessionDetailSidePane
          sessionId={session.session_id}
          loading={loading}
          uniqueFiles={uniqueFiles}
          hasSandbox={hasSandbox}
        />
      </div>

      <DialogFooter className="shrink-0 border-t px-6 py-3 sm:justify-between">
        <span className="text-xs text-muted-foreground">
          {t('admin.users.session.readonlyFooter')}
        </span>
        <Button variant="outline" onClick={onClose}>
          {t('admin.users.session.close')}
        </Button>
      </DialogFooter>
    </>
  )
}
