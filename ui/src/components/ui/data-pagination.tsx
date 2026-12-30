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

import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'

export type DataPaginationProps = Readonly<{
  /** 当前页码(从 1 开始) */
  page: number
  /** 每页展示条数 */
  pageSize: number
  /** 后台返回的总条数 */
  total: number
  /** 页码变化回调(已夹取到有效范围) */
  onPageChange: (page: number) => void
  /** 每页条数变化回调(已夹取到有效范围) */
  onPageSizeChange?: (pageSize: number) => void
  /** 可选的每页条数列表 */
  pageSizeOptions?: readonly number[]
  /** 加载中时禁用交互 */
  loading?: boolean
  /** 导航区域 aria-label */
  ariaLabel?: string
  className?: string
}>

const DEFAULT_PAGE_SIZE_OPTIONS = [10, 20, 50, 100] as const

/**
 * 通用后台分页导航
 *
 * 提供总条数展示、每页条数切换、上一页/下一页与页码跳转。
 */
export function DataPagination({
  page,
  pageSize,
  total,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = DEFAULT_PAGE_SIZE_OPTIONS,
  loading = false,
  ariaLabel,
  className,
}: DataPaginationProps) {
  const { t } = useI18n()
  const safePageSize = Math.max(1, pageSize)
  const totalPages = Math.max(1, Math.ceil(total / safePageSize))
  const currentPage = Math.min(Math.max(1, page), totalPages)
  /** 跳转输入草稿(绑定页码; 页码变化后旧草稿自动失效, 输入框回落到当前页码) */
  const [jumpDraft, setJumpDraft] = useState<{ page: number; value: string } | null>(null)
  const jumpValue = jumpDraft && jumpDraft.page === currentPage
    ? jumpDraft.value
    : String(currentPage)
  const updateJumpValue = (value: string) => setJumpDraft({ page: currentPage, value })

  if (total <= 0) return null

  const options = pageSizeOptions.includes(safePageSize)
    ? pageSizeOptions
    : [...pageSizeOptions, safePageSize].sort((a, b) => a - b)

  const commitJump = () => {
    if (loading) return
    const parsed = Number.parseInt(jumpValue.trim(), 10)
    if (Number.isNaN(parsed)) {
      updateJumpValue(String(currentPage))
      return
    }
    const nextPage = Math.min(Math.max(1, parsed), totalPages)
    updateJumpValue(String(nextPage))
    if (nextPage !== currentPage) onPageChange(nextPage)
  }

  return (
    <nav
      aria-label={ariaLabel ?? t('common.pagination.ariaLabel')}
      className={cn(
        'flex shrink-0 flex-wrap items-center justify-between gap-3 border-t pt-3 text-sm',
        className,
      )}
    >
      <div className="flex flex-wrap items-center gap-3 text-muted-foreground">
        <span>{t('common.pagination.total', { total })}</span>
        {onPageSizeChange && (
          <div className="flex items-center gap-1.5">
            <span>{t('common.pagination.pageSize')}</span>
            <Select
              value={String(safePageSize)}
              onValueChange={(value) => {
                if (loading) return
                const nextSize = Number.parseInt(value, 10)
                if (!Number.isNaN(nextSize) && nextSize > 0) onPageSizeChange(nextSize)
              }}
            >
              <SelectTrigger className="h-8 w-20" disabled={loading}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {options.map((size) => (
                  <SelectItem key={size} value={String(size)}>
                    {t('common.pagination.pageSizeOption', { count: size })}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={loading || currentPage <= 1}
          onClick={() => onPageChange(Math.max(1, currentPage - 1))}
        >
          {t('common.pagination.prev')}
        </Button>
        <span className="text-muted-foreground">
          {t('common.pagination.page', { page: currentPage, totalPages })}
        </span>
        <Button
          variant="outline"
          size="sm"
          disabled={loading || currentPage >= totalPages}
          onClick={() => onPageChange(Math.min(totalPages, currentPage + 1))}
        >
          {t('common.pagination.next')}
        </Button>
        <div className="flex items-center gap-1.5">
          <Input
            className="h-8 w-16 text-center"
            inputMode="numeric"
            aria-label={t('common.pagination.jumpLabel')}
            value={jumpValue}
            disabled={loading || totalPages <= 1}
            onChange={(event) => updateJumpValue(event.target.value.replace(/[^\d]/g, ''))}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                commitJump()
              }
            }}
          />
          <Button
            variant="outline"
            size="sm"
            disabled={loading || totalPages <= 1}
            onClick={commitJump}
          >
            {t('common.pagination.go')}
          </Button>
        </div>
      </div>
    </nav>
  )
}
