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
 * 管理端列表工具栏：导出当前页与刷新按钮
 *
 * 用户/权限/组织列表共用同一交互骨架，导出与刷新回调由调用方注入；
 * 当前页提示(title/aria-label)按需开启，保持权限面板既有可访问性输出不变。
 */
import { Download } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { useI18n } from '@/i18n/provider'

type AdminExportRefreshActionsProps = Readonly<{
  /** 导出当前页回调 */
  onExport: () => void
  /** 刷新回调 */
  onRefresh: () => void
  /** 刷新中(禁用刷新按钮并显示旋转图标) */
  refreshing: boolean
  /** 是否给导出按钮附加当前页提示(默认开启) */
  exportCurrentPageHint?: boolean
}>

export function AdminExportRefreshActions({
  onExport,
  onRefresh,
  refreshing,
  exportCurrentPageHint = true,
}: AdminExportRefreshActionsProps) {
  const { t } = useI18n()
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        onClick={onExport}
        title={exportCurrentPageHint ? t('admin.identity.export.currentPage') : undefined}
        aria-label={exportCurrentPageHint ? t('admin.identity.export.currentPage') : undefined}
      >
        <Download className="mr-1 h-4 w-4" />
        {t('admin.identity.export')}
      </Button>
      <Button
        variant="outline"
        size="sm"
        onClick={onRefresh}
        disabled={refreshing}
      >
        <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
        {t('admin.identity.refresh')}
      </Button>
    </>
  )
}
