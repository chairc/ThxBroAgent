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
import type { KnowledgeChunk } from '@/lib/api/types'

/** 单分块内容上限(与服务端 MAX_CHUNK_CHARS 约束一致) */
const MAX_CHUNK_CHARS = 10000

type ChunkFormDialogProps = Readonly<{
  /** 弹窗开关 */
  open: boolean
  /** 开关回调 */
  onOpenChange: (open: boolean) => void
  /** 编辑目标(null=新增) */
  editing: KnowledgeChunk | null
  /** 提交回调(返回false表示失败, 弹窗保持打开) */
  onSubmit: (content: string) => Promise<boolean>
}>

/**
 * 分块内容表单弹窗
 *
 * 复用于「新增分块」与「编辑分块内容」: 保存后服务端按正文重新生成检索向量。
 */
export function ChunkFormDialog({
  open,
  onOpenChange,
  editing,
  onSubmit,
}: ChunkFormDialogProps) {
  const [content, setContent] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 弹窗打开状态变更时在渲染期同步表单初值(React推荐模式, 避免effect级联渲染)
  const [prevOpen, setPrevOpen] = useState(open)
  if (open !== prevOpen) {
    setPrevOpen(open)
    if (open) {
      setContent(editing?.content ?? '')
      setSubmitting(false)
    }
  }

  const overLimit = content.length > MAX_CHUNK_CHARS
  const isEditing = !!editing

  const handleSubmit = async () => {
    const trimmed = content.trim()
    if (!trimmed || submitting || overLimit) return
    setSubmitting(true)
    const success = await onSubmit(content)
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
            {isEditing ? '编辑分块内容' : '新增分块'}
          </DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {isEditing
              ? '保存后该分块的检索向量将按新正文重新生成。'
              : '新增分块会追加到文档末尾, 并自动建立检索向量。'}
          </DialogDescription>
        </DialogHeader>
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <Label htmlFor="chunk-content">分块正文</Label>
            <span
              className={`text-xs ${overLimit ? 'text-destructive' : 'text-muted-foreground'}`}
            >
              {content.length.toLocaleString()} / {MAX_CHUNK_CHARS.toLocaleString()}
            </span>
          </div>
          <Textarea
            id="chunk-content"
            value={content}
            rows={10}
            autoFocus
            placeholder="输入分块内容..."
            onChange={(e) => setContent(e.target.value)}
            className="max-h-72 min-h-32 overflow-y-auto field-sizing-fixed font-mono text-xs"
          />
        </div>
        <DialogFooter>
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => onOpenChange(false)}
            disabled={submitting}
          >
            取消
          </Button>
          <Button
            className="cursor-pointer"
            onClick={() => void handleSubmit()}
            disabled={submitting || !content.trim() || overLimit}
          >
            {submitting ? '保存中...' : isEditing ? '保存' : '新增'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
