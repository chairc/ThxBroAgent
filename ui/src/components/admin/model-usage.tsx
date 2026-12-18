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
 * 模型用量报表(系统管理 - 模型供应商 - 用量)
 *
 * 按日期范围与分组维度(模型/用户/天)查询每日聚合用量,
 * 用柱状图与表格展示, 并支持前端本地导出 CSV(不做服务端流式导出)。
 */
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { Download, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { DataPagination } from '@/components/ui/data-pagination'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { useI18n } from '@/i18n/provider'
import { modelApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import type { ModelUsageGroupBy, ModelUsageRow } from '@/lib/api/types'

const DAY_MS = 24 * 60 * 60 * 1000

/** 按本地时区格式化为 YYYY-MM-DD(与后端 Asia/Shanghai 自然日对齐) */
function toIsoDate(date: Date): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/** 默认日期范围: 最近 7 天(含今天) */
function defaultRange(): { from: string; to: string } {
  const today = new Date()
  return {
    from: toIsoDate(new Date(today.getTime() - 6 * DAY_MS)),
    to: toIsoDate(today),
  }
}

/** CSV 单元格转义(双引号包裹, 内部引号翻倍) */
function escapeCsv(value: string): string {
  return `"${value.replace(/"/g, '""')}"`
}

export function ModelUsagePanel() {
  const { t, locale } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [range, setRange] = useState(defaultRange)
  const [groupBy, setGroupBy] = useState<ModelUsageGroupBy>('model')
  const [rows, setRows] = useState<ModelUsageRow[]>([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [total, setTotal] = useState(0)
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')

  const fetchUsage = useCallback(async (targetPage: number, targetSize: number) => {
    if (range.from > range.to) {
      toast.error(t('admin.models.usage.rangeInvalid'))
      setState('error')
      return
    }
    setState('loading')
    try {
      const data = await modelApi.getAdminModelUsage(range.from, range.to, groupBy, {
        page: targetPage,
        page_size: targetSize,
      })
      setRows(data.rows ?? [])
      setTotal(data.pagination?.total ?? data.rows?.length ?? 0)
      setPage(targetPage)
      setState('ready')
    } catch {
      setState('error')
    }
  }, [range.from, range.to, groupBy, t])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 查询条件或每页条数变化时回到第一页
    setPage(1)
    deferTask(() => fetchUsage(1, pageSize))
  }, [fetchUsage, pageSize])

  const formatNumber = (value: number) => new Intl.NumberFormat(locale).format(value)

  const maxTokens = useMemo(
    () => Math.max(1, ...rows.map((row) => row.total_tokens)),
    [rows],
  )

  /** 导出当前查询结果的 CSV(带 BOM, Excel 直接识别中文) */
  const handleExport = () => {
    if (rows.length === 0) {
      toast.error(t('admin.models.usage.exportEmpty'))
      return
    }
    const header = [
      t('admin.models.usage.column.label'),
      t('admin.models.usage.column.requests'),
      t('admin.models.usage.column.tokens'),
    ]
    const lines = [
      header.map(escapeCsv).join(','),
      ...rows.map((row) =>
        [row.label, String(row.request_count), String(row.total_tokens)]
          .map(escapeCsv)
          .join(','),
      ),
    ]
    const blob = new Blob([`\ufeff${lines.join('\n')}`], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `model-usage-${range.from}-${range.to}-${groupBy}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="flex shrink-0 flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="model-usage-from">{t('admin.models.usage.from')}</Label>
            <Input
              id="model-usage-from"
              type="date"
              value={range.from}
              onChange={(event) => setRange((prev) => ({ ...prev, from: event.target.value }))}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="model-usage-to">{t('admin.models.usage.to')}</Label>
            <Input
              id="model-usage-to"
              type="date"
              value={range.to}
              onChange={(event) => setRange((prev) => ({ ...prev, to: event.target.value }))}
            />
          </div>
          <SegmentedControl
            ariaLabel={t('admin.models.usage.groupBy')}
            value={groupBy}
            onChange={setGroupBy}
            options={[
              { value: 'model', label: t('admin.models.usage.group.model') },
              { value: 'user', label: t('admin.models.usage.group.user') },
              { value: 'day', label: t('admin.models.usage.group.day') },
            ]}
          />
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="cursor-pointer"
          disabled={state === 'loading'}
          onClick={handleExport}
        >
          <Download className="size-4" aria-hidden />
          {t('admin.models.usage.export')}
        </Button>
      </div>

      {/* 报表区: 仅此区域滚动, 分页固定在内容区底部 */}
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pb-1 pr-1">
      {state === 'loading' ? (
        <div className="flex items-center gap-2 rounded-lg border p-4 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {t('common.loading')}
        </div>
      ) : state === 'error' ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border p-4">
          <p className="text-sm text-muted-foreground">{t('admin.models.usage.loadFailed')}</p>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="cursor-pointer"
            onClick={() => void fetchUsage(page, pageSize)}
          >
            {t('admin.models.retry')}
          </Button>
        </div>
      ) : rows.length === 0 ? (
        <p className={cn('rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          {t('admin.models.usage.empty')}
        </p>
      ) : (
        <>
          <div
            className={cn('flex h-40 items-end gap-2 overflow-x-auto rounded-lg border p-3', motionEnabled && 'motion-fade-up')}
            role="img"
            aria-label={t('admin.models.usage.chartAria')}
          >
            {rows.map((row, index) => (
              <div
                key={row.key}
                className={cn('flex h-full min-w-10 flex-1 flex-col items-center gap-1', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <div className="flex w-full flex-1 items-end">
                  <div
                    className="w-full rounded-t"
                    style={{
                      height: `${Math.max(2, (row.total_tokens / maxTokens) * 100)}%`,
                      backgroundColor: `var(--chart-${(index % 5) + 1})`,
                    }}
                    title={`${row.label}: ${formatNumber(row.total_tokens)}`}
                  />
                </div>
                <span className="w-full truncate text-center text-xs text-muted-foreground">
                  {row.label}
                </span>
              </div>
            ))}
          </div>

          <div className={cn('overflow-x-auto rounded-lg border', motionEnabled && 'motion-fade-up')}>
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 font-medium">{t('admin.models.usage.column.label')}</th>
                  <th className="px-3 py-2 text-right font-medium">
                    {t('admin.models.usage.column.requests')}
                  </th>
                  <th className="px-3 py-2 text-right font-medium">
                    {t('admin.models.usage.column.tokens')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, index) => (
                  <tr
                    key={row.key}
                    className={cn('border-t', motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <td className="max-w-64 truncate px-3 py-2">{row.label}</td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatNumber(row.request_count)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatNumber(row.total_tokens)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      </div>

      {state === 'ready' && (
        <DataPagination
          className="shrink-0"
          page={page}
          pageSize={pageSize}
          total={total}
          onPageChange={(nextPage) => void fetchUsage(nextPage, pageSize)}
          onPageSizeChange={setPageSize}
        />
      )}
    </div>
  )
}
