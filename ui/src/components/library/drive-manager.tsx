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

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import {
  ArrowLeft,
  Download,
  FilePlus2,
  FileText,
  Folder,
  FolderPlus,
  MessageSquarePlus,
  Pencil,
  RefreshCw,
  Search,
  Share2,
  Star,
  StarOff,
  Trash2,
  Upload,
  UserRoundCog,
  X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ResizablePanel } from '@/components/preview/resizable-panel'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { driveApi } from '@/lib/api/drive'
import { sessionApi } from '@/lib/api/session'
import type {
  DriveContentData,
  DriveEntry,
  DriveEntryFilter,
  DriveUsageData,
  FileInfo,
  Session,
} from '@/lib/api/types'
import { cn, formatFileSize } from '@/lib/utils'
import { useIsWideScreen } from '@/hooks/use-mobile'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import { DriveEditor } from './drive-editor'
import { DrivePreview } from './drive-preview'
import { DriveQuotaBar } from './drive-quota-bar'
import { DriveShareDialog } from './drive-share-dialog'
import { DriveTree } from './drive-tree'

const PENDING_ATTACHMENTS_KEY = 'drive_pending_attachments'

function formatTime(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '-' : date.toLocaleString()
}

/**
 * 文件库管理面板
 *
 * 左侧文件夹树与筛选，中间文件列表，右侧预览/编辑器；顶部承载上传、新建与配额。
 */
export function DriveManager({
  shareLinkEnabled,
}: Readonly<{ shareLinkEnabled: boolean }>) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  /** 宽屏: 详情以可拖拽分栏呈现; 窄屏: 全屏覆盖层, 避免重复挂载编辑器 */
  const wideScreen = useIsWideScreen()
  const { canRead, canWrite } = useAssetPermission(
    'asset.library.drive.read',
    'asset.library.drive.write',
  )
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [filter, setFilter] = useState<DriveEntryFilter>('all')
  const [currentFolder, setCurrentFolder] = useState<DriveEntry | null>(null)
  /** 根到当前文件夹的完整路径(含当前), 驱动左侧树自动展开到对应节点 */
  const [currentPath, setCurrentPath] = useState<DriveEntry[]>([])
  const [entries, setEntries] = useState<DriveEntry[]>([])
  const [usage, setUsage] = useState<DriveUsageData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshKey, setRefreshKey] = useState(0)
  const [favoriteIds, setFavoriteIds] = useState<Set<string>>(new Set())

  const [search, setSearch] = useState('')
  const [searchResults, setSearchResults] = useState<DriveEntry[] | null>(null)

  const [selected, setSelected] = useState<DriveEntry | null>(null)
  const [content, setContent] = useState<DriveContentData | null>(null)
  const [contentLoading, setContentLoading] = useState(false)
  const [editing, setEditing] = useState(false)

  const [folderDialogOpen, setFolderDialogOpen] = useState(false)
  const [folderName, setFolderName] = useState('')
  const [fileDialogOpen, setFileDialogOpen] = useState(false)
  const [fileName, setFileName] = useState('')
  const [fileFormat, setFileFormat] = useState<'markdown' | 'html' | 'text'>('markdown')
  const [fileContent, setFileContent] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<DriveEntry | null>(null)
  const [shareOpen, setShareOpen] = useState(false)
  const [agentOpen, setAgentOpen] = useState(false)
  const [sessions, setSessions] = useState<Session[]>([])
  const [sessionId, setSessionId] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(() => setRefreshKey((value) => value + 1), [])

  useEffect(() => {
    if (!canRead) return
    let alive = true
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 目录/筛选变化时拉取列表并显示加载态
    setLoading(true)
    driveApi
      .listEntries({
        parent_id: currentFolder?.entry_id ?? null,
        filter,
      })
      .then((data) => {
        if (alive) setEntries(data.entries)
      })
      .catch(() => {
        if (alive) setEntries([])
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [canRead, currentFolder, filter, refreshKey])

  useEffect(() => {
    if (!canRead) return
    let alive = true
    Promise.all([driveApi.getUsage(), driveApi.listEntries({ filter: 'favorite' })])
      .then(([usageData, favorites]) => {
        if (!alive) return
        setUsage(usageData)
        setFavoriteIds(new Set(favorites.entries.map((entry) => entry.entry_id)))
      })
      .catch(() => {
        if (!alive) return
        setUsage(null)
      })
    return () => {
      alive = false
    }
  }, [canRead, refreshKey])

  const openEntry = useCallback(
    (entry: DriveEntry) => {
      if (entry.entry_type === 'folder') {
        // 列表内进入子文件夹时补齐路径；从搜索结果跳转无法回溯祖先时退回单层
        const nextPath = (() => {
          if (!currentFolder) return [entry]
          if (entry.parent_id === currentFolder.entry_id) return [...currentPath, entry]
          const parentIndex = currentPath.findIndex(
            (item) => item.entry_id === entry.parent_id
          )
          if (parentIndex >= 0) return [...currentPath.slice(0, parentIndex + 1), entry]
          return [entry]
        })()
        setCurrentFolder(entry)
        setCurrentPath(nextPath)
        setSearchResults(null)
        setSelected(null)
        setEditing(false)
        return
      }
      setSelected(entry)
      setEditing(false)
      setContentLoading(true)
      driveApi
        .getContent(entry.entry_id)
        .then(setContent)
        .catch(() => setContent(null))
        .finally(() => setContentLoading(false))
    },
    [currentFolder, currentPath]
  )

  const handleUpload = async (files: FileList | File[]) => {
    if (!canWrite) return
    const list = Array.from(files)
    if (list.length === 0) return
    setBusy(true)
    let uploaded = 0
    for (const file of list) {
      try {
        await driveApi.uploadFile({
          file,
          parent_id: currentFolder?.entry_id ?? null,
        })
        uploaded += 1
      } catch (error) {
        toast.error(
          t('library.toast.error', {
            detail: error instanceof Error ? error.message : String(error),
          })
        )
      }
    }
    setBusy(false)
    if (uploaded > 0) {
      toast.success(t('library.toast.uploaded'))
      refresh()
    }
  }

  const createFolder = async () => {
    if (!canWrite || !folderName.trim()) return
    setBusy(true)
    try {
      await driveApi.createFolder({
        name: folderName.trim(),
        parent_id: currentFolder?.entry_id ?? null,
      })
      setFolderName('')
      setFolderDialogOpen(false)
      toast.success(t('library.toast.created'))
      refresh()
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusy(false)
    }
  }

  const createFile = async () => {
    if (!canWrite || !fileName.trim()) return
    setBusy(true)
    try {
      const created = await driveApi.createTextFile({
        name: fileName.trim(),
        format: fileFormat,
        parent_id: currentFolder?.entry_id ?? null,
        content: fileContent,
      })
      setFileName('')
      setFileContent('')
      setFileDialogOpen(false)
      toast.success(t('library.toast.created'))
      refresh()
      openEntry(created)
      setEditing(true)
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusy(false)
    }
  }

  const removeEntry = async () => {
    if (!canWrite || !deleteTarget) return
    setBusy(true)
    try {
      await driveApi.deleteEntry(deleteTarget.entry_id)
      if (selected?.entry_id === deleteTarget.entry_id) {
        setSelected(null)
        setEditing(false)
      }
      setDeleteTarget(null)
      toast.success(t('library.toast.deleted'))
      refresh()
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusy(false)
    }
  }

  const toggleFavorite = async (entry: DriveEntry) => {
    if (!canWrite) return
    const favorite = !favoriteIds.has(entry.entry_id)
    try {
      await driveApi.setFavorite(entry.entry_id, favorite)
      setFavoriteIds((current) => {
        const next = new Set(current)
        if (favorite) next.add(entry.entry_id)
        else next.delete(entry.entry_id)
        return next
      })
      if (filter === 'favorite') refresh()
    } catch {
      toast.error(t('library.common.error'))
    }
  }

  const download = async (entry: DriveEntry) => {
    try {
      const url = await driveApi.getDownloadUrl(entry.entry_id)
      window.open(url, '_blank', 'noopener')
    } catch {
      window.open(driveApi.getProxyDownloadUrl(entry.entry_id), '_blank', 'noopener')
    }
  }

  const addToChat = async (entry: DriveEntry) => {
    try {
      const attachment = await driveApi.createAttachment(entry.entry_id)
      // 会话附件链路按 FileInfo 渲染与发送(attachments 传文件 id), 在此完成字段映射
      const file: FileInfo = {
        id: attachment.file_id,
        filename: attachment.filename,
        filepath: '',
        key: '',
        extension: attachment.extension,
        content_type: attachment.mime_type,
        size: attachment.size,
      }
      try {
        const pending = JSON.parse(
          sessionStorage.getItem(PENDING_ATTACHMENTS_KEY) || '[]'
        ) as unknown[]
        sessionStorage.setItem(
          PENDING_ATTACHMENTS_KEY,
          JSON.stringify([...pending, file])
        )
      } catch {
        sessionStorage.setItem(PENDING_ATTACHMENTS_KEY, JSON.stringify([file]))
      }
      window.dispatchEvent(
        new CustomEvent('drive:attach', { detail: file })
      )
      toast.success(t('library.toast.addedToChat'))
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    }
  }

  const openAgentDialog = async () => {
    if (!canWrite) return
    setAgentOpen(true)
    try {
      const data = await sessionApi.getSessions()
      setSessions(data.sessions)
      if (data.sessions[0]) setSessionId(data.sessions[0].session_id)
    } catch {
      setSessions([])
    }
  }

  const grantAgent = async () => {
    if (!canWrite || !selected || !sessionId) return
    setBusy(true)
    try {
      await driveApi.grantAgentWrite(selected.entry_id, sessionId)
      toast.success(t('library.agent.granted'))
      setAgentOpen(false)
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusy(false)
    }
  }

  const runSearch = async () => {
    const keyword = search.trim()
    if (!keyword) {
      setSearchResults(null)
      return
    }
    try {
      const data = await driveApi.search(keyword, 100)
      setSearchResults(data.entries)
    } catch {
      setSearchResults([])
    }
  }

  const visibleEntries = searchResults ?? entries

  if (!canRead) {
    return <AssetNoPermission />
  }

  // 详情内容只定义一次, 宽屏分栏与窄屏覆盖层二选一渲染, 不重复挂载编辑器/预览
  const detailContent = selected ? (
    canWrite && editing && selected.content_kind !== 'binary' ? (
      <DriveEditor
        entry={selected}
        initialContent={content?.text_content ?? ''}
        initialUpdatedAt={content?.updated_at ?? selected.updated_at}
        onSaved={(updated) => {
          setSelected(updated)
          setContent((current) =>
            current ? { ...current, updated_at: updated.updated_at } : current
          )
          refresh()
        }}
        onClose={() => {
          // 窄屏关闭编辑器直接回到列表, 宽屏回到同栏预览
          setEditing(false)
          if (!wideScreen) setSelected(null)
        }}
      />
    ) : (
      <DrivePreview
        entry={selected}
        content={content}
        loading={contentLoading}
        favorite={favoriteIds.has(selected.entry_id)}
        onEdit={() => setEditing(true)}
        onDownload={() => void download(selected)}
        onAddToChat={() => void addToChat(selected)}
        onShare={() => setShareOpen(true)}
        onAgent={() => void openAgentDialog()}
        onToggleFavorite={() => void toggleFavorite(selected)}
        canWrite={canWrite}
      />
    )
  ) : null

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          {canWrite && (
            <>
              <Button size="sm" onClick={() => fileInputRef.current?.click()} disabled={busy}>
                <Upload className="size-4" />
                {t('library.actions.upload')}
              </Button>
              <Button variant="outline" size="sm" onClick={() => setFolderDialogOpen(true)}>
                <FolderPlus className="size-4" />
                {t('library.actions.newFolder')}
              </Button>
              <Button variant="outline" size="sm" onClick={() => setFileDialogOpen(true)}>
                <FilePlus2 className="size-4" />
                {t('library.actions.newFile')}
              </Button>
            </>
          )}
          <Button variant="ghost" size="icon-sm" onClick={refresh} aria-label={t('library.common.refresh')}>
            <RefreshCw className="size-4" />
          </Button>
        </div>
        <div className="flex w-full min-w-0 flex-wrap items-center gap-2 sm:w-auto sm:min-w-64">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') void runSearch()
              }}
              placeholder={t('library.common.search')}
              className="pl-8"
            />
          </div>
          {searchResults !== null && (
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={t('library.common.close')}
              onClick={() => {
                setSearch('')
                setSearchResults(null)
              }}
            >
              <X className="size-4" />
            </Button>
          )}
          <DriveQuotaBar usage={usage} />
        </div>
      </div>

      {!canWrite && <AssetReadonlyHint className="mx-4 mt-3" />}

      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-44 shrink-0 flex-col gap-2 overflow-y-auto border-r p-2 md:flex">
          <div className="flex flex-col gap-1">
            {(['all', 'favorite', 'shared'] as DriveEntryFilter[]).map((value) => (
              <button
                key={value}
                type="button"
                className={cn(
                  'cursor-pointer rounded-md px-2 py-1.5 text-left text-sm transition-colors',
                  filter === value ? 'bg-primary/10 text-primary' : 'hover:bg-muted'
                )}
                onClick={() => {
                  setFilter(value)
                  setCurrentFolder(null)
                  setCurrentPath([])
                  setSearchResults(null)
                }}
              >
                {t(`library.filters.${value}`)}
              </button>
            ))}
          </div>
          <div className="border-t pt-2">
            <p className="mb-1 px-2 text-xs font-medium text-muted-foreground">
              {t('library.tree.title')}
            </p>
            <DriveTree
              currentFolderId={currentFolder?.entry_id ?? null}
              currentPathIds={currentPath.map((folder) => folder.entry_id)}
              onSelectRoot={() => {
                setCurrentFolder(null)
                setCurrentPath([])
                setSearchResults(null)
              }}
              onSelectFolder={(folder, ancestors) => {
                setCurrentFolder(folder)
                setCurrentPath([...ancestors, folder])
                setSearchResults(null)
              }}
              refreshKey={refreshKey}
            />
          </div>
        </aside>

        <section className="min-w-0 flex-1 overflow-y-auto">
          <div className="flex items-center gap-2 px-4 py-2 text-sm">
            <button
              type="button"
              className="cursor-pointer text-muted-foreground transition-colors hover:text-foreground"
              onClick={() => {
                setCurrentFolder(null)
                setCurrentPath([])
                setSearchResults(null)
              }}
            >
              {t('library.common.root')}
            </button>
            {currentFolder && (
              <>
                <span className="text-muted-foreground">/</span>
                <span className="truncate font-medium">{currentFolder.name}</span>
              </>
            )}
          </div>

          {loading && (
            <p className="px-4 py-6 text-sm text-muted-foreground">{t('library.common.loading')}</p>
          )}
          {!loading && visibleEntries.length === 0 && (
            <p
              className={cn(
                'px-4 py-10 text-center text-sm text-muted-foreground',
                motionEnabled && 'motion-fade-up'
              )}
            >
              {t('library.common.empty')}
            </p>
          )}

          <div className="divide-y">
            {!loading &&
              visibleEntries.map((entry, index) => (
                <div
                  key={entry.entry_id}
                  className={cn(
                    'group flex items-center gap-3 px-4 py-2.5 text-sm transition-colors',
                    selected?.entry_id === entry.entry_id ? 'bg-muted/60' : 'hover:bg-muted/40',
                    motionEnabled && 'motion-list-item'
                  )}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <button
                    type="button"
                    className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 text-left"
                    onClick={() => openEntry(entry)}
                  >
                    {entry.entry_type === 'folder' ? (
                      <Folder className="size-4 shrink-0 text-primary" />
                    ) : (
                      <FileText className="size-4 shrink-0 text-muted-foreground" />
                    )}
                    <span className="truncate">{entry.name}</span>
                    <span className="hidden shrink-0 text-xs text-muted-foreground sm:inline">
                      {entry.entry_type === 'folder'
                        ? t('library.common.folder')
                        : formatFileSize(entry.size_bytes)}
                    </span>
                    <span className="hidden shrink-0 text-xs text-muted-foreground lg:inline">
                      {formatTime(entry.updated_at)}
                    </span>
                  </button>

                  {entry.entry_type === 'file' && (
                    <div className="flex shrink-0 items-center gap-0.5 opacity-70 transition-opacity group-hover:opacity-100">
                      {canWrite && (
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          aria-label={
                            favoriteIds.has(entry.entry_id)
                              ? t('library.actions.unfavorite')
                              : t('library.actions.favorite')
                          }
                          onClick={() => void toggleFavorite(entry)}
                        >
                          {favoriteIds.has(entry.entry_id) ? (
                            <Star className="size-4 fill-current" />
                          ) : (
                            <StarOff className="size-4" />
                          )}
                        </Button>
                      )}
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={t('library.actions.download')}
                        onClick={() => void download(entry)}
                      >
                        <Download className="size-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={t('library.actions.addToChat')}
                        onClick={() => void addToChat(entry)}
                      >
                        <MessageSquarePlus className="size-4" />
                      </Button>
                      {canWrite && (
                        <>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label={t('library.actions.share')}
                            onClick={() => {
                              setSelected(entry)
                              setShareOpen(true)
                            }}
                          >
                            <Share2 className="size-4" />
                          </Button>
                          {entry.content_kind !== 'binary' && (
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              aria-label={t('library.actions.open')}
                              onClick={() => {
                                openEntry(entry)
                                setEditing(true)
                              }}
                            >
                              <Pencil className="size-4" />
                            </Button>
                          )}
                        </>
                      )}
                    </div>
                  )}

                  {canWrite && (
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={t('library.common.delete')}
                      onClick={() => setDeleteTarget(entry)}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  )}
                </div>
              ))}
          </div>
        </section>

        {(selected || editing) && selected && (
          wideScreen ? (
            <ResizablePanel
              key={selected.entry_id}
              storageKey="drive-detail-panel-width"
              defaultWidth={520}
              className={cn(
                'flex flex-col border-l',
                motionEnabled && 'motion-fade-up'
              )}
            >
              {/* 面板内层是块级容器(非 flex), 这里用 h-full 而非 flex-1 才能拿到确定高度 */}
              <div className="flex h-full min-h-0 flex-col">{detailContent}</div>
            </ResizablePanel>
          ) : (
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
                  onClick={() => {
                    setSelected(null)
                    setEditing(false)
                  }}
                >
                  <ArrowLeft className="size-4" />
                  {t('library.common.back')}
                </Button>
              </div>
              <div className="flex min-h-0 flex-1 flex-col">{detailContent}</div>
            </aside>
          )
        )}
      </div>

      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(event) => {
          if (event.target.files) void handleUpload(event.target.files)
          event.target.value = ''
        }}
      />

      <Dialog open={canWrite && folderDialogOpen} onOpenChange={setFolderDialogOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{t('library.create.folderTitle')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="drive-folder-name">{t('library.create.namePlaceholder')}</Label>
            <Input
              id="drive-folder-name"
              value={folderName}
              onChange={(event) => setFolderName(event.target.value)}
              placeholder={t('library.create.namePlaceholder')}
            />
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setFolderDialogOpen(false)}>
              {t('library.common.cancel')}
            </Button>
            <Button onClick={() => void createFolder()} disabled={busy || !folderName.trim()}>
              {t('library.common.create')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={canWrite && fileDialogOpen} onOpenChange={setFileDialogOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{t('library.create.fileTitle')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="drive-file-name">{t('library.create.namePlaceholder')}</Label>
              <Input
                id="drive-file-name"
                value={fileName}
                onChange={(event) => setFileName(event.target.value)}
                placeholder={t('library.create.namePlaceholder')}
              />
            </div>
            <div className="space-y-1.5">
              <Label>{t('library.create.format')}</Label>
              <Select
                value={fileFormat}
                onValueChange={(value) => setFileFormat(value as typeof fileFormat)}
              >
                <SelectTrigger className="w-full">
                  <SelectValue placeholder={t(`library.create.format.${fileFormat}`)} />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="markdown" onClick={() => setFileFormat('markdown')}>
                    {t('library.create.format.markdown')}
                  </SelectItem>
                  <SelectItem value="html" onClick={() => setFileFormat('html')}>
                    {t('library.create.format.html')}
                  </SelectItem>
                  <SelectItem value="text" onClick={() => setFileFormat('text')}>
                    {t('library.create.format.text')}
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="drive-file-content">{t('library.create.contentPlaceholder')}</Label>
              <Textarea
                id="drive-file-content"
                value={fileContent}
                onChange={(event) => setFileContent(event.target.value)}
                placeholder={t('library.create.contentPlaceholder')}
                className="min-h-32"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setFileDialogOpen(false)}>
              {t('library.common.cancel')}
            </Button>
            <Button onClick={() => void createFile()} disabled={busy || !fileName.trim()}>
              {t('library.common.create')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={canWrite && deleteTarget !== null}
        onOpenChange={(open) => (!open ? setDeleteTarget(null) : undefined)}
        description={t('library.confirm.delete', { name: deleteTarget?.name ?? '' })}
        loading={busy}
        onConfirm={() => void removeEntry()}
      />

      <DriveShareDialog
        entry={canWrite ? selected : null}
        open={canWrite && shareOpen}
        onClose={() => setShareOpen(false)}
        shareLinkEnabled={shareLinkEnabled}
      />

      <Dialog open={canWrite && agentOpen} onOpenChange={setAgentOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{t('library.agent.title')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-1.5">
            <Label>{t('library.agent.session')}</Label>
            <Select value={sessionId} onValueChange={setSessionId}>
              <SelectTrigger className="w-full">
                <SelectValue placeholder={t('library.agent.sessionPlaceholder')} />
              </SelectTrigger>
              <SelectContent>
                {sessions.map((session) => (
                  <SelectItem
                    key={session.session_id}
                    value={session.session_id}
                    onClick={() => setSessionId(session.session_id)}
                  >
                    {session.title || session.session_id}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setAgentOpen(false)}>
              {t('library.common.cancel')}
            </Button>
            <Button onClick={() => void grantAgent()} disabled={busy || !sessionId}>
              <UserRoundCog className="size-4" />
              {t('library.agent.grant')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
