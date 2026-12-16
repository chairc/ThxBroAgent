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

import { useCallback, useState } from 'react'
import { useRouter } from 'next/navigation'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { useHydrated } from '@/hooks/use-hydrated'
import { Button } from '@/components/ui/button'
import {
  ChevronDown,
  ChevronRight,
  Download,
  FileSearchCorner,
  FileText,
  GitFork,
  Monitor,
  Pencil,
  Plus,
} from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { ScrollArea } from '@/components/ui/scroll-area'
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from '@/components/ui/item'
import { Avatar, AvatarGroupCount } from '@/components/ui/avatar'
import { RenameSessionDialog } from '@/components/sessions/rename-session-dialog'
import { ForkSessionDialog } from '@/components/sessions/fork-session-dialog'
import { cn, formatFileSize } from '@/lib/utils'
import { fileApi } from '@/lib/api'
import { useI18n } from '@/i18n/provider'
import { toast } from 'sonner'
import type { SessionFile } from '@/lib/api/types'
import { sessionFileToAttachment, isUserUploadFile } from '@/lib/session/session-events'
import type { AttachmentFile } from '@/lib/session/session-events'
import { getSyncBadge, isDownloadable } from '@/lib/files/sync-status'

/** 文件列表项: 状态徽标(P2)+下载守卫(未就绪/丢失禁用)+丢失置灰 */
function FileListItem({
  file,
  downloading,
  onClick,
  onDownload,
}: {
  file: SessionFile
  downloading: boolean
  onClick: () => void
  onDownload: (e: React.MouseEvent) => void
}) {
  const badge = getSyncBadge(file)
  const downloadable = isDownloadable(file)
  const { t } = useI18n()
  return (
    <Item
      variant="default"
      className={cn(
        'p-2 flex-shrink-0 gap-2 cursor-pointer hover:bg-accent',
        file.sync_status === 'LOST' && 'opacity-60'
      )}
      onClick={onClick}
    >
      <ItemMedia>
        <Avatar className="size-8">
          <AvatarGroupCount>
            <FileText />
          </AvatarGroupCount>
        </Avatar>
      </ItemMedia>
      <ItemContent className="gap-0">
        <ItemTitle className="text-sm text-foreground">
          {file.filename}
        </ItemTitle>
        <ItemDescription className="text-xs">
          {file.extension.replace(/^\./, '')} · {formatFileSize(file.size)}
          {badge && (
            <span
              className={cn('ml-2 inline-flex items-center gap-0.5', badge.className)}
              title={badge.title}
            >
              <badge.Icon size={12} className={badge.spin ? 'animate-spin' : ''} />
              {badge.label}
            </span>
          )}
        </ItemDescription>
      </ItemContent>
      <ItemActions>
        <Button
          variant="ghost"
          size="icon-xs"
          className={cn('cursor-pointer', !downloadable && 'cursor-not-allowed opacity-40')}
          onClick={onDownload}
          disabled={downloading || !downloadable}
          aria-label={downloadable
            ? t('sessions.header.downloadFile', { filename: file.filename })
            : t('sessions.header.notDownloadable', { filename: file.filename })}
          title={badge?.title}
        >
          <Download />
        </Button>
      </ItemActions>
    </Item>
  )
}

export type SessionHeaderProps = Readonly<{
  /** 任务/会话标题 */
  title?: string
  /** 此任务下的文件列表（用于「此任务中所有文件」弹窗） */
  files?: SessionFile[]
  /** 受控：文件列表弹窗是否打开（用于从页面其他处打开，如「查看此任务中所有的文件」） */
  fileListOpen?: boolean
  /** 受控：文件列表弹窗打开状态变更 */
  onFileListOpenChange?: (open: boolean) => void
  /** 当文件列表对话框打开时的回调，用于刷新文件列表 */
  onFetchFiles?: () => void | Promise<void>
  /** 点击文件时的预览回调 */
  onFileClick?: (file: AttachmentFile) => void
  /** 打开远程桌面回调(会话活跃时显示VNC入口,便于用户手动操作如选择登录方式) */
  onOpenVNC?: () => void
  /** 会话是否活跃(running或waiting状态,控制VNC入口可见性)
   *  waiting状态下用户可能需要手动操作浏览器(如选择登录方式),VNC必须可用 */
  isActive?: boolean
  /** 沙箱是否仍存在(TTL内未销毁): 会话结束后沙箱仍保留,用户可通过VNC查看操作结果 */
  hasSandbox?: boolean
  /** 重命名回调: 返回是否成功(失败时弹窗保持打开, 便于用户重试) */
  onRename: (title: string) => Promise<boolean>
  /** 确认分叉回调(S2): 传入续跑消息(空串=不续跑), 返回是否成功(成功后弹窗关闭) */
  onFork?: (resumeMessage: string) => Promise<boolean>
  /** 是否显示分叉入口(存在至少一轮用户消息时才有分叉意义) */
  canFork?: boolean
}>

export function SessionHeader({
  title = '',
  files,
  fileListOpen,
  onFileListOpenChange,
  onFetchFiles,
  onFileClick,
  onOpenVNC,
  isActive = false,
  hasSandbox = false,
  onRename,
  onFork,
  canFork = false,
}: SessionHeaderProps) {
  const router = useRouter()
  const { t } = useI18n()
  // 守护Dialog等仅浏览器可用分支: 水合完成前不渲染(useSyncExternalStore实现,无渲染级联)
  const mounted = useHydrated()
  const [internalOpen, setInternalOpen] = useState(false)
  const isControlled = fileListOpen !== undefined
  const openState = isControlled ? fileListOpen : internalOpen
  const setOpenState = useCallback((v: boolean) => {
    if (isControlled) {
      onFileListOpenChange?.(v)
    } else {
      setInternalOpen(v)
    }
    // 当对话框打开时，触发文件列表刷新
    if (v && onFetchFiles) {
      onFetchFiles()
    }
  }, [isControlled, onFileListOpenChange, onFetchFiles])

  const fileList = Array.isArray(files) ? files : []
  
  // 同一文件记录的重复项去重，保留最新的（数组中最后一个）
  // 去重键用 id 而非 filepath：后端同路径跨轮交付物按版本共存返回（旧版本带 (vN)
  // 后缀、id 各不相同），按 filepath 去重会把多版本合并成一条，导致列表少显示文件
  const uniqueFileList = fileList.reduce((acc, file) => {
    const key = file.id || file.filepath || file.filename
    const existingIndex = acc.findIndex(f => (f.id || f.filepath || f.filename) === key)
    
    if (existingIndex >= 0) {
      // 如果已存在，替换为当前文件（保留最新的）
      acc[existingIndex] = file
    } else {
      // 如果不存在，添加到结果中
      acc.push(file)
    }
    
    return acc
  }, [] as SessionFile[])

  // P5交付物语义分类: is_final=false为过程文件(默认折叠),旧数据缺省视为最终交付物
  // 交付范围友好展示: 上传原件(沙箱upload/目录)与AI生成交付物分组,
  // 用户打开文件列表的诉求是获取任务成果,交付物优先展示、原件折叠(4f041f0b实锤:
  // 原件混在交付列表中,干扰"用户需要哪些文件"的识别)
  const finalFiles = uniqueFileList.filter((f) => f.is_final !== false)
  const processFiles = uniqueFileList.filter((f) => f.is_final === false)
  const deliverableFiles = finalFiles.filter((f) => !isUserUploadFile(f))
  const uploadedFiles = finalFiles.filter((f) => isUserUploadFile(f))
  const [showProcessFiles, setShowProcessFiles] = useState(false)
  const [showUploadedFiles, setShowUploadedFiles] = useState(false)

  const [downloadingId, setDownloadingId] = useState<string | null>(null)

  const handleDownload = useCallback(async (file: SessionFile, e: React.MouseEvent) => {
    e.stopPropagation()
    if (downloadingId) return
    setDownloadingId(file.id)
    try {
      // 优先OSS直链: 浏览器直连下载,绕开API中转(根治大文件代理下载超时504)
      try {
        const directUrl = await fileApi.getDirectDownloadUrl(file.id)
        const a = document.createElement('a')
        a.href = directUrl
        // 同源时download属性生效;跨域由直链内置的response-content-disposition参数兜底
        a.download = file.filename || `file-${file.id}`
        document.body.appendChild(a)
        a.click()
        document.body.removeChild(a)
        toast.success(t('sessions.header.downloaded', { filename: file.filename }))
        return
      } catch {
        // 直链不可用(同步中/URL乱码): 回退代理下载
      }

      const blob = await fileApi.downloadFile(file.id)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = file.filename || `file-${file.id}`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      toast.success(t('sessions.header.downloaded', { filename: file.filename }))
    } catch (err) {
      const msg = err instanceof Error ? err.message : t('sessions.header.downloadFailed')
      toast.error(t('sessions.header.downloadFileFailed', { filename: file.filename, msg }))
    } finally {
      setDownloadingId(null)
    }
  }, [downloadingId, t])

  const handleFileItemClick = useCallback((file: SessionFile) => {
    if (onFileClick) {
      onFileClick(sessionFileToAttachment(file))
      setOpenState(false)
    }
  }, [onFileClick, setOpenState])

  // ---- 标题重命名(弹窗) ----
  const [renameOpen, setRenameOpen] = useState(false)
  // 草稿放本组件: 每次打开时用当前标题初始化, 因此无需 effect 去同步初值
  const [renameDraft, setRenameDraft] = useState('')

  const openRename = useCallback(() => {
    setRenameDraft(title)
    setRenameOpen(true)
  }, [title])

  const confirmRename = useCallback(async () => {
    const next = renameDraft.trim()
    if (!next || next === title) return
    // 失败(如网络异常)时保持弹窗打开: 调用方已 toast 提示, 用户可直接改完重试
    const ok = await onRename(next)
    if (ok) setRenameOpen(false)
  }, [renameDraft, title, onRename])

  // ---- 任务分叉(S2: 从最后一轮用户消息前分叉重跑) ----
  const [forkOpen, setForkOpen] = useState(false)

  return (
    <header className="bg-background grid grid-cols-[1fr_minmax(0,auto)_1fr] items-center gap-2 w-full px-4 py-4 sticky top-0 z-10 flex-shrink-0">
      <div className="flex min-h-7 items-center justify-start gap-1">
        <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
        {/* 新建任务: 跳转新建任务页 */}
        <Button
          variant="ghost"
          size="icon"
          className="size-7 cursor-pointer flex-shrink-0"
          title={t('sessions.header.newTask')}
          aria-label={t('sessions.header.newTask')}
          onClick={() => router.push('/')}
        >
          <Plus />
        </Button>
      </div>
      <div className="flex flex-col items-center min-w-0">
        <button
          type="button"
          onClick={openRename}
          title={t('sessions.header.editTitle')}
          className="group/title flex max-w-full min-w-0 cursor-pointer items-center justify-center gap-1.5 rounded-md text-center outline-none"
        >
          <span className="text-foreground text-lg whitespace-nowrap text-ellipsis overflow-hidden min-w-0">
            {title || t('sessions.header.untitled')}
          </span>
          <Pencil className="text-muted-foreground size-3.5 shrink-0 opacity-0 transition-opacity group-hover/title:opacity-100" />
        </button>

      </div>

      <RenameSessionDialog
        open={renameOpen}
        onOpenChange={setRenameOpen}
        value={renameDraft}
        onValueChange={setRenameDraft}
        canSubmit={renameDraft.trim().length > 0 && renameDraft.trim() !== title}
        onConfirm={confirmRename}
      />
      <div className="flex items-center gap-1 flex-shrink-0 justify-self-end">
        {/* 分叉入口(S2): 存在用户消息轮次时可见,失败任务从最后一轮前重跑 */}
        {canFork && onFork && (
          <>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => setForkOpen(true)}
              aria-label={t('sessions.header.fork')}
              title={t('sessions.header.forkTitle')}
              className="cursor-pointer"
            >
              <GitFork size={16} />
            </Button>
            <ForkSessionDialog
              open={forkOpen}
              onOpenChange={setForkOpen}
              onConfirm={onFork}
            />
          </>
        )}
        {/* 远程桌面入口: 会话活跃时(running/waiting)或沙箱仍存在时可见。
            会话结束后沙箱在TTL内仍保留,用户可通过VNC查看操作结果。
            waiting状态下用户需通过VNC手动操作(如选择登录方式),必须可用。 */}
        {(isActive || hasSandbox) && onOpenVNC && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onOpenVNC}
            aria-label={t('sessions.header.openRemote')}
            title={t('sessions.header.openRemote')}
            className="cursor-pointer"
          >
            <Monitor size={16} />
          </Button>
        )}
        {mounted ? (
          <Dialog open={openState} onOpenChange={setOpenState}>
            <DialogTrigger asChild>
              <Button variant="ghost" size="icon-sm" className="cursor-pointer flex-shrink-0">
                <FileSearchCorner />
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{t('sessions.header.filesTitle')}</DialogTitle>
              </DialogHeader>
              <ScrollArea className="h-[500px]">
                <div className="flex flex-col gap-1">
                  {uniqueFileList.length === 0 ? (
                    <p className="text-sm text-muted-foreground py-4">{t('sessions.header.noFiles')}</p>
                  ) : (
                    <>
                      {deliverableFiles.map((file) => (
                        <FileListItem
                          key={file.id}
                          file={file}
                          downloading={downloadingId === file.id}
                          onClick={() => handleFileItemClick(file)}
                          onDownload={(e) => handleDownload(file, e)}
                        />
                      ))}
                      {uploadedFiles.length > 0 && (
                        <div className="mt-1">
                          <button
                            type="button"
                            className="flex items-center gap-1 px-2 py-1.5 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
                            onClick={() => setShowUploadedFiles((v) => !v)}
                          >
                            {showUploadedFiles ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                            {t('sessions.header.uploadedFiles', { count: uploadedFiles.length })}
                          </button>
                          {showUploadedFiles && uploadedFiles.map((file) => (
                            <FileListItem
                              key={file.id}
                              file={file}
                              downloading={downloadingId === file.id}
                              onClick={() => handleFileItemClick(file)}
                              onDownload={(e) => handleDownload(file, e)}
                            />
                          ))}
                        </div>
                      )}
                      {processFiles.length > 0 && (
                        <div className="mt-1">
                          <button
                            type="button"
                            className="flex items-center gap-1 px-2 py-1.5 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
                            onClick={() => setShowProcessFiles((v) => !v)}
                          >
                            {showProcessFiles ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                            {t('sessions.header.processFiles', { count: processFiles.length })}
                          </button>
                          {showProcessFiles && processFiles.map((file) => (
                            <FileListItem
                              key={file.id}
                              file={file}
                              downloading={downloadingId === file.id}
                              onClick={() => handleFileItemClick(file)}
                              onDownload={(e) => handleDownload(file, e)}
                            />
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </ScrollArea>
          </DialogContent>
        </Dialog>
      ) : (
        <Button variant="ghost" size="icon-sm" className="cursor-pointer flex-shrink-0">
          <FileSearchCorner />
        </Button>
      )}
      </div>
    </header>
  )
}