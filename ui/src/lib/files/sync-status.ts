import type { LucideIcon } from 'lucide-react'
import { AlertCircle, Clock, Loader2 } from 'lucide-react'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'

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
  const locale = resolveClientLocale()
  switch (file.sync_status) {
    case 'SYNCING':
      return { label: translate(locale, 'lib.sync.syncing'), title: translate(locale, 'lib.sync.syncingTitle'), Icon: Loader2, className: 'text-blue-600 dark:text-blue-400', spin: true }
    case 'PENDING':
      return { label: translate(locale, 'lib.sync.pending'), title: translate(locale, 'lib.sync.pendingTitle'), Icon: Clock, className: 'text-amber-600 dark:text-amber-400', spin: false }
    case 'LOST':
      return { label: translate(locale, 'lib.sync.lost'), title: file.last_error ? translate(locale, 'lib.sync.lostTitleWithError', { error: file.last_error }) : translate(locale, 'lib.sync.lostTitle'), Icon: AlertCircle, className: 'text-muted-foreground', spin: false }
    case 'FAILED':
      return { label: translate(locale, 'lib.sync.failed'), title: file.last_error || translate(locale, 'lib.sync.failedTitle'), Icon: AlertCircle, className: 'text-destructive', spin: false }
    default:
      return null
  }
}

/** 文件是否可下载: 仅已就绪(或旧数据缺省视为已就绪)状态可下载 */
export function isDownloadable(file: SyncStateFile): boolean {
  return !file.sync_status || file.sync_status === 'SYNCED'
}
