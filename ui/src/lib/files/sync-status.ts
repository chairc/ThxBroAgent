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
      return { label: translate(locale, 'lib.sync.syncing'), title: translate(locale, 'lib.sync.syncingTitle'), Icon: Loader2, className: 'text-info-600 dark:text-info-400', spin: true }
    case 'PENDING':
      return { label: translate(locale, 'lib.sync.pending'), title: translate(locale, 'lib.sync.pendingTitle'), Icon: Clock, className: 'text-warning-600 dark:text-warning-400', spin: false }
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
