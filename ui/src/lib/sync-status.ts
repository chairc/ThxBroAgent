import type { LucideIcon } from 'lucide-react'
import { AlertCircle, Clock, Loader2 } from 'lucide-react'

/** 同步状态徽标(P2元数据先行): session-header与attachments-message共享单一定义 */
export interface SyncBadge {
  label: string
  title: string
  Icon: LucideIcon
  className: string
  spin: boolean
}

/** 参与同步状态渲染的最小文件形状(SessionFile/AttachmentFile均兼容) */
export type SyncStateFile = {
  /** 同步状态(缺省视为SYNCED) */
  sync_status?: string
  /** 同步失败原因(LOST/FAILED时提示) */
  last_error?: string
}

/** 文件同步状态徽标: 缺省/已就绪不展示 */
export function getSyncBadge(file: SyncStateFile): SyncBadge | null {
  switch (file.sync_status) {
    case 'SYNCING':
      return { label: '同步中', title: '正在上传到存储,完成后可下载', Icon: Loader2, className: 'text-blue-600 dark:text-blue-400', spin: true }
    case 'PENDING':
      return { label: '待重试', title: '上传暂未成功,系统将自动重试', Icon: Clock, className: 'text-amber-600 dark:text-amber-400', spin: false }
    case 'LOST':
      return { label: '已丢失', title: file.last_error ? `文件已随环境回收: ${file.last_error}` : '文件已随环境回收,无法恢复', Icon: AlertCircle, className: 'text-muted-foreground', spin: false }
    case 'FAILED':
      return { label: '同步失败', title: file.last_error || '上传失败', Icon: AlertCircle, className: 'text-destructive', spin: false }
    default:
      return null
  }
}

/** 文件是否可下载: 仅已就绪(或旧数据缺省视为已就绪)状态可下载 */
export function isDownloadable(file: SyncStateFile): boolean {
  return !file.sync_status || file.sync_status === 'SYNCED'
}
