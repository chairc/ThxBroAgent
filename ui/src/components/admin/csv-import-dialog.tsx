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

import { useCallback, useRef, useState, type CSSProperties } from 'react'
import { Download, Loader2, Upload } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useI18n } from '@/i18n/provider'
import { runSequential } from '@/lib/utils/batch'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { csvToRecords, downloadCsv, parseCsv, readFileAsText, serializeCsv } from '@/lib/identity/csv'

/** 单行解析结果 */
export type CsvRowResult<T> =
  | { ok: true; value: T }
  | { ok: false; reason: string }

type CsvImportDialogProps<T> = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: string
  /** 期望表头，同时用于生成模板 */
  headers: readonly string[]
  templateName: string
  /** 行解析与校验（index 从 1 开始，对应数据行序号） */
  parseRow: (record: Record<string, string>, index: number) => CsvRowResult<T>
  /** 单行执行 */
  execute: (value: T) => Promise<unknown>
  /** 导入结束（无论成败）后回调，用于刷新列表 */
  onImported: () => void
}>

/** 单次导入行数上限（逐行调用接口，避免一次请求风暴） */
const MAX_IMPORT_ROWS = 200

/**
 * CSV 导入弹窗（通用）
 *
 * 流程：下载模板 → 选择文件 → 逐行校验预览 → 确认导入 → 顺序执行并汇总结果。
 * 逐行提交，单行失败不阻断其余行；所有行结果都会在弹窗内列出。
 */
export function CsvImportDialog<T>({
  open,
  onOpenChange,
  title,
  description,
  headers,
  templateName,
  parseRow,
  execute,
  onImported,
}: CsvImportDialogProps<T>) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const inputRef = useRef<HTMLInputElement>(null)
  const [fileName, setFileName] = useState('')
  const [valid, setValid] = useState<{ index: number; value: T }[]>([])
  const [errors, setErrors] = useState<{ index: number; reason: string }[]>([])
  const [running, setRunning] = useState(false)
  const [summary, setSummary] = useState<{ succeeded: number; failed: { index: number; reason: string }[] } | null>(null)

  const reset = useCallback(() => {
    setFileName('')
    setValid([])
    setErrors([])
    setSummary(null)
    setRunning(false)
    if (inputRef.current) inputRef.current.value = ''
  }, [])

  const handleClose = (next: boolean) => {
    if (!next) reset()
    onOpenChange(next)
  }

  const handleFile = async (file: File | undefined) => {
    if (!file) return
    setFileName(file.name)
    setSummary(null)
    try {
      const records = csvToRecords(parseCsv(await readFileAsText(file)))
      if (records.length > MAX_IMPORT_ROWS) {
        setValid([])
        setErrors([{
          index: 1,
          reason: t('admin.identity.import.tooManyRows', { max: MAX_IMPORT_ROWS }),
        }])
        return
      }
      const nextValid: { index: number; value: T }[] = []
      const nextErrors: { index: number; reason: string }[] = []
      records.forEach((record, offset) => {
        const index = offset + 1
        const parsed = parseRow(record, index)
        if (parsed.ok) nextValid.push({ index, value: parsed.value })
        else nextErrors.push({ index, reason: parsed.reason })
      })
      setValid(nextValid)
      setErrors(nextErrors)
      if (records.length === 0) {
        setErrors([{ index: 1, reason: t('admin.identity.import.emptyFile') }])
      }
    } catch {
      setValid([])
      setErrors([{ index: 1, reason: t('admin.identity.import.parseFailed') }])
    }
  }

  const runImport = async () => {
    if (valid.length === 0) return
    setRunning(true)
    const result = await runSequential(valid, (item) => execute(item.value))
    const failed = result.failed.map((entry) => ({
      index: entry.item.index,
      reason: entry.error instanceof Error ? entry.error.message : String(entry.error),
    }))
    setSummary({ succeeded: result.succeeded.length, failed })
    setRunning(false)
    onImported()
    if (failed.length === 0) toast.success(t('admin.identity.import.success', { count: result.succeeded.length }))
    else toast.error(t('admin.identity.import.partial', { ok: result.succeeded.length, failed: failed.length }))
  }

  const downloadTemplate = () => {
    downloadCsv(templateName, serializeCsv([[...headers], [...headers].map(() => '')]))
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onClick={downloadTemplate}>
              <Download className="mr-1 h-4 w-4" />
              {t('admin.identity.import.template')}
            </Button>
            <Button variant="outline" size="sm" onClick={() => inputRef.current?.click()}>
              <Upload className="mr-1 h-4 w-4" />
              {t('admin.identity.import.choose')}
            </Button>
            <input
              ref={inputRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(event) => void handleFile(event.target.files?.[0])}
            />
            {fileName && <span className="text-xs text-muted-foreground">{fileName}</span>}
          </div>

          <p className="text-xs text-muted-foreground">
            {t('admin.identity.import.headers')}: <span className="font-mono">{headers.join(', ')}</span>
          </p>

          {errors.length > 0 && (
            <div className={cn('max-h-[160px] overflow-y-auto rounded-md border border-destructive/40 bg-destructive/5 p-2', motionEnabled && 'motion-fade-up')}>
              <p className="mb-1 text-xs font-medium text-destructive">
                {t('admin.identity.import.invalidRows', { count: errors.length })}
              </p>
              <ul className="space-y-0.5 text-xs text-destructive">
                {errors.map((item, index) => (
                  <li
                    key={item.index}
                    className={cn(motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >{t('admin.identity.import.rowLabel', { index: item.index })} · {item.reason}</li>
                ))}
              </ul>
            </div>
          )}

          {valid.length > 0 && (
            <p className="text-xs text-muted-foreground">
              {t('admin.identity.import.validRows', { count: valid.length })}
            </p>
          )}

          {summary && (
            <div className={cn('rounded-md border p-2 text-xs', motionEnabled && 'motion-fade-up')}>
              <p className="text-success-600 dark:text-success-400">
                {t('admin.identity.import.success', { count: summary.succeeded })}
              </p>
              {summary.failed.length > 0 && (
                <ul className="mt-1 space-y-0.5 text-destructive">
                  {summary.failed.map((item, index) => (
                    <li
                      key={item.index}
                      className={cn(motionEnabled && 'motion-list-item')}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      {t('admin.identity.import.rowLabel', { index: item.index })} · {item.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => handleClose(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button onClick={() => void runImport()} disabled={running || valid.length === 0}>
            {running && <Loader2 className="mr-1 h-4 w-4 animate-spin" />}
            {running
              ? t('admin.identity.import.running')
              : t('admin.identity.import.confirm', { count: valid.length })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
