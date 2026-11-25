'use client'

import { cn } from '@/lib/utils'
import { FileText, FolderOpen } from 'lucide-react'
import { toast } from 'sonner'
import { isDesktopClient } from '@/lib/local-scope'
import type { LocalFileRef } from '@/lib/session-events'

export type LocalFilesMessageProps = Readonly<{
  className?: string
  files: LocalFileRef[]
}>

const CARD_WIDTH = 280
const CARD_HEIGHT = 72

/**
 * 桌面会话本机交付文件卡片行(AQ): Agent经local_open_file在用户桌面
 * 打开过的文件, 提供一键快速打开入口(壳侧shell.openPath, 同双击文件)。
 *
 * 浏览器上下文不渲染(本机文件对远程用户无意义); 壳版本过旧无桥接
 * 能力时提示升级(对齐AF pickFolder兜底)。
 */
export function LocalFilesMessage({ className, files }: LocalFilesMessageProps) {
  if (!isDesktopClient() || files.length === 0) return null

  const openLocalFile = async (path: string) => {
    if (!window.appWeb?.openLocalFile) {
      toast.error('当前桌面客户端版本过旧, 请安装/升级 0.3.22+ 后使用"打开本机文件"')
      return
    }
    try {
      const res = await window.appWeb.openLocalFile(path)
      if (!res?.ok) {
        toast.error(res?.error || '文件打开失败, 请确认文件仍在原位置')
      }
    } catch {
      toast.error('文件打开失败, 请重试')
    }
  }

  return (
    <div className={cn('mt-3', className)}>
      <div className="flex items-center gap-3 flex-wrap max-w-[600px]">
        {files.map((f) => (
          <button
            key={f.path}
            type="button"
            onClick={() => void openLocalFile(f.path)}
            title={`${f.path}\n点击用系统默认程序打开`}
            aria-label={`打开本机文件 ${f.filename}`}
            className="flex items-center gap-3 rounded-lg border border-border bg-card p-3 flex-shrink-0 cursor-pointer hover:bg-accent transition-colors text-left"
            style={{ width: CARD_WIDTH, height: CARD_HEIGHT }}
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-blue-100 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400">
              <FileText size={18} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-foreground truncate">{f.filename}</p>
              <p className="text-xs text-muted-foreground mt-0.5 truncate">
                本机文件 · 点击打开
              </p>
            </div>
            <FolderOpen size={16} className="shrink-0 text-muted-foreground" />
          </button>
        ))}
      </div>
    </div>
  )
}
