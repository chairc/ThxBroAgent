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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { useI18n } from '@/i18n/provider'
import type { KnowledgeChunk } from '@/lib/api/types'

type ChunkVectorDialogProps = Readonly<{
  /** 弹窗开关 */
  open: boolean
  /** 开关回调 */
  onOpenChange: (open: boolean) => void
  /** 目标分块 */
  chunk: KnowledgeChunk | null
  /** 提交回调(返回false表示失败, 弹窗保持打开) */
  onSubmit: (vector: string) => Promise<boolean>
}>

/**
 * 检索向量编辑弹窗
 *
 * 向量以「检索词元」文本呈现(空格/标点分隔), 保存时服务端按同一分词实现重建;
 * 留空保存等价于删除向量(该分块将不再参与检索)。
 */
export function ChunkVectorDialog({
  open,
  onOpenChange,
  chunk,
  onSubmit,
}: ChunkVectorDialogProps) {
  const { t } = useI18n()
  const [vector, setVector] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 弹窗打开状态变更时在渲染期同步表单初值(React推荐模式, 避免effect级联渲染)
  const [prevOpen, setPrevOpen] = useState(open)
  if (open !== prevOpen) {
    setPrevOpen(open)
    if (open) {
      setVector(chunk?.search_vector ?? '')
      setSubmitting(false)
    }
  }

  const handleSubmit = async () => {
    if (submitting) return
    setSubmitting(true)
    const success = await onSubmit(vector)
    setSubmitting(false)
    if (success) {
      onOpenChange(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-[560px]">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">
            {t('knowledge.vector.title')}
          </DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {t('knowledge.vector.description')}
          </DialogDescription>
        </DialogHeader>
        <div className="flex min-w-0 flex-col gap-3">
          {chunk && (
            <div className="flex min-w-0 flex-col gap-1.5">
              <Label>{t('knowledge.vector.sourceLabel')}</Label>
              <div className="max-h-32 overflow-y-auto rounded-md border bg-muted px-3 py-2 text-xs text-muted-foreground">
                <pre className="whitespace-pre-wrap break-words font-mono">
                  {chunk.content}
                </pre>
              </div>
            </div>
          )}
          <div className="flex min-w-0 flex-col gap-1.5">
            <Label htmlFor="chunk-vector">{t('knowledge.vector.label')}</Label>
            <Textarea
              id="chunk-vector"
              value={vector}
              rows={6}
              autoFocus
              placeholder={t('knowledge.vector.placeholder')}
              onChange={(e) => setVector(e.target.value)}
              className="max-h-48 min-h-24 overflow-y-auto field-sizing-fixed font-mono text-xs"
            />
          </div>
        </div>
        <DialogFooter>
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => onOpenChange(false)}
            disabled={submitting}
          >
            {t('common.cancel')}
          </Button>
          <Button
            className="cursor-pointer"
            onClick={() => void handleSubmit()}
            disabled={submitting}
          >
            {submitting ? t('knowledge.common.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
