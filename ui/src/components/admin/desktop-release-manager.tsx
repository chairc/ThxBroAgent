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

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { toast } from 'sonner'
import { MonitorUp, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { DataPagination } from '@/components/ui/data-pagination'
import { Input } from '@/components/ui/input'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { Textarea } from '@/components/ui/textarea'
import { adminApi } from '@/lib/api'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { cn } from '@/lib/utils'
import type { AdminDesktopReleaseItem } from '@/lib/api/types'

/** 版本号格式: x.y.z 三段数字(与后端/桌面端比对逻辑对齐) */
export const VERSION_PATTERN = /^\d+\.\d+\.\d+$/

/** 文件大小格式化(字节→可读) */
export function formatSize(bytes: number): string {
  if (!bytes) return '-'
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/**
 * 桌面端版本管理视图(AV轮): EXE安装包发布与历史治理
 *
 * 上传链路: 安装包经FileService上传OSS(files表登记)+发布记录落库;
 * 桌面端启动时经匿名latest-release端点比对版本, 弹窗引导用户下载升级。
 */
export function DesktopReleaseManager() {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.releases.read')
  const canWrite = can('admin.releases.write')
  const [releases, setReleases] = useState<AdminDesktopReleaseItem[]>([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  // 上传表单
  const [version, setVersion] = useState('')
  const [notes, setNotes] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  // 删除确认
  const [pendingDelete, setPendingDelete] = useState<AdminDesktopReleaseItem | null>(null)
  const [deleting, setDeleting] = useState(false)

  const loadReleases = useCallback(async (targetPage = 1, targetSize = 20) => {
    if (!canRead) return
    try {
      setLoading(true)
      const data = await adminApi.listDesktopReleases({
        page: targetPage,
        page_size: targetSize,
      })
      setReleases(data.releases || [])
      setTotal(data.pagination?.total ?? data.total ?? 0)
      setPage(targetPage)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.release.toast.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canRead, t])

  /** 手动刷新: 数据加载与成功提示分离, 最短展示时长由 useRefresh 按动效开关决定 */
  const refreshReleases = useCallback(async () => {
    await loadReleases(page, pageSize)
    toast.success(t('admin.release.toast.refreshed'))
  }, [loadReleases, page, pageSize, t])

  const { refreshing, refresh } = useRefresh(refreshReleases)

  useEffect(() => {
    if (!canRead) return
    deferTask(() => loadReleases(1, pageSize))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canRead, loadReleases])

  const handleUpload = async () => {
    if (!canWrite) return
    if (!VERSION_PATTERN.test(version.trim())) {
      toast.error(t('admin.release.upload.versionInvalid'))
      return
    }
    if (!file) {
      toast.error(t('admin.release.upload.fileRequired'))
      return
    }
    if (!file.name.toLowerCase().endsWith('.exe')) {
      toast.error(t('admin.release.upload.fileTypeInvalid'))
      return
    }
    try {
      setUploading(true)
      const item = await adminApi.uploadDesktopRelease({
        file,
        version: version.trim(),
        notes: notes.trim(),
      })
      toast.success(t('admin.release.toast.published', { version: item.version }))
      setVersion('')
      setNotes('')
      setFile(null)
      await loadReleases(1, pageSize)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.release.toast.publishFailed'))
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async () => {
    if (!canWrite || !pendingDelete) return
    try {
      setDeleting(true)
      await adminApi.deleteDesktopRelease(pendingDelete.id)
      toast.success(t('admin.release.toast.deleted', { version: pendingDelete.version }))
      setPendingDelete(null)
      await loadReleases(page, pageSize)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.release.toast.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  if (!canRead) {
    return (
      <div className="space-y-4">
        <div>
          <h3 className="text-base font-medium">{t('admin.release.title')}</h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            {t('admin.release.description')}
          </p>
        </div>
        <p className="text-sm text-muted-foreground">{t('admin.release.noReadPermission')}</p>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <div className="flex shrink-0 items-center justify-between">
        <div>
          <h3 className="text-base font-medium">{t('admin.release.title')}</h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            {t('admin.release.description')}
          </p>
          {!canWrite && (
            <p className="text-xs text-muted-foreground mt-0.5">
              {t('admin.release.readonlyHint')}
            </p>
          )}
        </div>
        <Button size="sm" variant="outline" onClick={() => void refresh()} disabled={loading || refreshing}>
          <RefreshIcon spinning={refreshing} className="h-4 w-4 mr-1" />
          {t('admin.release.action.refresh')}
        </Button>
      </div>

      {/* 上传表单 */}
      {canWrite && (
      <section className="flex shrink-0 flex-col gap-3 rounded-lg border bg-card p-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <MonitorUp className="h-4 w-4" />
          {t('admin.release.upload.sectionTitle')}
        </div>
        <div className="flex gap-3">
          <Input
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder={t('admin.release.upload.versionPlaceholder')}
            className="max-w-56"
            maxLength={32}
          />
          <label className="flex-1 flex items-center gap-2 rounded-md border bg-background px-3 py-2 text-sm cursor-pointer overflow-hidden">
            <span className="text-muted-foreground shrink-0">{t('admin.release.upload.fileLabel')}</span>
            <span className="truncate text-foreground">
              {file ? file.name : t('admin.release.upload.fileEmpty')}
            </span>
            <input
              type="file"
              accept=".exe"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
        </div>
        <Textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder={t('admin.release.upload.notesPlaceholder')}
          rows={2}
          maxLength={500}
        />
        <div className="flex justify-end">
          <Button
            size="sm"
            disabled={uploading || !version.trim() || !file}
            onClick={handleUpload}
          >
            {uploading ? t('admin.release.upload.uploading') : t('admin.release.upload.submit')}
          </Button>
        </div>
      </section>
      )}

      {/* 发布历史: 仅表格区域滚动, 分页固定在内容区底部 */}
      <section className="flex min-h-0 flex-1 flex-col">
        <h4 className="mb-2 shrink-0 text-sm font-medium">{t('admin.release.history.title')}</h4>
        <RefreshableContent
          refreshing={refreshing && releases.length > 0}
          className="min-h-0 flex-1"
          contentClassName="h-full overflow-y-auto pb-1 pr-1"
        >
          {loading && releases.length === 0 ? (
          <div className={cn('text-center py-12 text-muted-foreground text-sm', motionEnabled && 'motion-fade-up')}>{t('common.loading')}</div>
        ) : releases.length === 0 ? (
          <div className={cn('text-center py-12 text-muted-foreground text-sm', motionEnabled && 'motion-fade-up')}>
            <p>{t('admin.release.history.emptyTitle')}</p>
            <p className="text-xs mt-1">{t('admin.release.history.emptyHint')}</p>
          </div>
        ) : (
          <div className={cn('rounded-lg border overflow-hidden', motionEnabled && 'motion-fade-up')}>
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-muted-foreground text-xs">
                <tr>
                  <th className="px-4 py-2.5 text-left font-medium">{t('admin.release.history.col.version')}</th>
                  <th className="px-4 py-2.5 text-left font-medium">{t('admin.release.history.col.file')}</th>
                  <th className="px-4 py-2.5 text-left font-medium">{t('admin.release.history.col.size')}</th>
                  <th className="px-4 py-2.5 text-left font-medium">{t('admin.release.history.col.notes')}</th>
                  <th className="px-4 py-2.5 text-left font-medium">{t('admin.release.history.col.publishedAt')}</th>
                  <th className="px-4 py-2.5 text-right font-medium">{t('admin.release.history.col.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {releases.map((r, idx) => (
                  <tr
                    key={r.id}
                    className={cn('border-t bg-card hover:bg-muted/30 transition-colors', motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(idx, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <td className="px-4 py-2.5">
                      <span className="font-mono font-medium">{r.version}</span>
                      {page === 1 && idx === 0 && (
                        <span className="ml-2 text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                          {t('admin.release.history.latest')}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 max-w-48">
                      <span className="block truncate" title={r.filename}>
                        {r.filename}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground whitespace-nowrap">
                      {formatSize(r.file_size)}
                    </td>
                    <td className="px-4 py-2.5 max-w-64">
                      <span className="block truncate text-muted-foreground" title={r.notes}>
                        {r.notes || '-'}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground whitespace-nowrap">
                      {r.created_at ? new Date(r.created_at).toLocaleString('zh-CN') : '-'}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      {canWrite && (
                        <Button
                          variant="ghost"
                          size="sm"
                          className="text-destructive hover:text-destructive"
                          onClick={() => setPendingDelete(r)}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        </RefreshableContent>
        <DataPagination
          page={page}
          pageSize={pageSize}
          total={total}
          loading={loading}
          className="mt-3 shrink-0"
          onPageChange={(nextPage) => void loadReleases(nextPage, pageSize)}
          onPageSizeChange={(nextSize) => {
            setPageSize(nextSize)
            void loadReleases(1, nextSize)
          }}
        />
      </section>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        description={t('admin.release.delete.confirm', {
          version: pendingDelete?.version ?? '',
        })}
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  )
}
