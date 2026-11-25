'use client'

import { useCallback, useEffect, useState } from 'react'
import { deferTask } from '@/lib/defer'
import { toast } from 'sonner'
import { MonitorUp, RefreshCw, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Input } from '@/components/ui/input'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { Textarea } from '@/components/ui/textarea'
import { adminApi } from '@/lib/api'
import { withMinDuration } from '@/lib/utils'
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
  const [releases, setReleases] = useState<AdminDesktopReleaseItem[]>([])
  const [loading, setLoading] = useState(true)
  // 上传表单
  const [version, setVersion] = useState('')
  const [notes, setNotes] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  // 删除确认
  const [pendingDelete, setPendingDelete] = useState<AdminDesktopReleaseItem | null>(null)
  const [deleting, setDeleting] = useState(false)

  const loadReleases = useCallback(async (withFeedback = false) => {
    try {
      setLoading(true)
      const request = adminApi.listDesktopReleases()
      const data = withFeedback ? await withMinDuration(request) : await request
      setReleases(data.releases || [])
      if (withFeedback) toast.success('已刷新')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '加载发布历史失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(loadReleases)
  }, [loadReleases])

  const handleUpload = async () => {
    if (!VERSION_PATTERN.test(version.trim())) {
      toast.error('版本号格式须为 x.y.z 三段数字（如 0.3.24）')
      return
    }
    if (!file) {
      toast.error('请选择 EXE 安装包文件')
      return
    }
    if (!file.name.toLowerCase().endsWith('.exe')) {
      toast.error('仅支持上传 .exe 安装包')
      return
    }
    try {
      setUploading(true)
      const item = await adminApi.uploadDesktopRelease({
        file,
        version: version.trim(),
        notes: notes.trim(),
      })
      toast.success(`版本 ${item.version} 发布成功，桌面端下次启动时将提示升级`)
      setVersion('')
      setNotes('')
      setFile(null)
      await loadReleases()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '发布失败')
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async () => {
    if (!pendingDelete) return
    try {
      setDeleting(true)
      await adminApi.deleteDesktopRelease(pendingDelete.id)
      toast.success(`已删除版本 ${pendingDelete.version} 的发布记录`)
      setPendingDelete(null)
      await loadReleases()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '删除失败')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-base font-medium">桌面端版本管理</h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            上传 EXE 安装包发布新版本：桌面端启动时自动比对并引导用户下载升级
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={() => void loadReleases(true)} disabled={loading}>
          <RefreshCw className={`h-4 w-4 mr-1 ${loading ? 'animate-spin motion-reduce:animate-none' : ''}`} />
          刷新
        </Button>
      </div>

      {/* 上传表单 */}
      <section className="rounded-lg border bg-card p-4 flex flex-col gap-3">
        <div className="flex items-center gap-2 text-sm font-medium">
          <MonitorUp className="h-4 w-4" />
          发布新版本
        </div>
        <div className="flex gap-3">
          <Input
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder="版本号（与安装包一致，如 0.3.24）"
            className="max-w-56"
            maxLength={32}
          />
          <label className="flex-1 flex items-center gap-2 rounded-md border bg-background px-3 py-2 text-sm cursor-pointer overflow-hidden">
            <span className="text-muted-foreground shrink-0">安装包</span>
            <span className="truncate text-foreground">
              {file ? file.name : '选择 .exe 文件（未选择）'}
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
          placeholder="发布说明（升级引导时展示给用户，可留空）"
          rows={2}
          maxLength={500}
        />
        <div className="flex justify-end">
          <Button
            size="sm"
            disabled={uploading || !version.trim() || !file}
            onClick={handleUpload}
          >
            {uploading ? '上传中…' : '发布版本'}
          </Button>
        </div>
      </section>

      {/* 发布历史 */}
      <section>
        <h4 className="text-sm font-medium mb-2">发布历史</h4>
        <RefreshableContent refreshing={loading && releases.length > 0}>
          {loading && releases.length === 0 ? (
          <div className="text-center py-12 text-muted-foreground text-sm">加载中...</div>
        ) : releases.length === 0 ? (
          <div className="text-center py-12 text-muted-foreground text-sm">
            <p>尚未发布任何版本</p>
            <p className="text-xs mt-1">上传 EXE 安装包后，桌面端用户将收到升级引导</p>
          </div>
        ) : (
          <div className="rounded-lg border overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-muted-foreground text-xs">
                <tr>
                  <th className="px-4 py-2.5 text-left font-medium">版本</th>
                  <th className="px-4 py-2.5 text-left font-medium">安装包</th>
                  <th className="px-4 py-2.5 text-left font-medium">大小</th>
                  <th className="px-4 py-2.5 text-left font-medium">发布说明</th>
                  <th className="px-4 py-2.5 text-left font-medium">发布时间</th>
                  <th className="px-4 py-2.5 text-right font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {releases.map((r, idx) => (
                  <tr key={r.id} className="border-t bg-card hover:bg-muted/30 transition-colors">
                    <td className="px-4 py-2.5">
                      <span className="font-mono font-medium">{r.version}</span>
                      {idx === 0 && (
                        <span className="ml-2 text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                          最新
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
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-destructive hover:text-destructive"
                        onClick={() => setPendingDelete(r)}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        </RefreshableContent>
      </section>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        description={
          <>
            确定删除版本 <span className="font-mono">{pendingDelete?.version}</span>{' '}
            的发布记录吗？删除后桌面端不再提示该版本升级（OSS 安装包保留）。
          </>
        }
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  )
}
