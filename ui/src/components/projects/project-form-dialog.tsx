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
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

type ProjectFormDialogProps = Readonly<{
  /** 弹窗开关 */
  open: boolean
  /** 开关回调 */
  onOpenChange: (open: boolean) => void
  /** 标题(默认"新建项目") */
  title?: string
  /** 描述文案 */
  description?: string
  /** 初始项目名(重命名场景回填) */
  initialName?: string
  /** 确认按钮文案(默认"创建") */
  confirmText?: string
  /** 提交回调(返回false表示失败, 弹窗保持打开) */
  onSubmit: (name: string) => Promise<boolean>
}>

/**
 * 项目表单弹窗
 *
 * 复用于「新建项目」与「重命名项目」: 两者仅标题/初始值/按钮文案不同。
 */
export function ProjectFormDialog({
  open,
  onOpenChange,
  title = '新建项目',
  description = '项目用于归类管理对话, 可在任务列表中把对话移入项目。',
  initialName = '',
  confirmText = '创建',
  onSubmit,
}: ProjectFormDialogProps) {
  const [name, setName] = useState(initialName)
  const [submitting, setSubmitting] = useState(false)

  // 每次打开时同步初始值(重命名场景回填当前名称): 渲染期比较上一次的 open
  const [prevOpen, setPrevOpen] = useState(open)
  const [prevInitialName, setPrevInitialName] = useState(initialName)
  if (open !== prevOpen || initialName !== prevInitialName) {
    setPrevOpen(open)
    setPrevInitialName(initialName)
    if (open) {
      setName(initialName)
      setSubmitting(false)
    }
  }

  const handleSubmit = async () => {
    const trimmed = name.trim()
    if (!trimmed || submitting) return
    setSubmitting(true)
    const success = await onSubmit(trimmed)
    setSubmitting(false)
    if (success) {
      onOpenChange(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[420px]">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">{title}</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {description}
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="project-name">项目名称</Label>
          <Input
            id="project-name"
            value={name}
            maxLength={50}
            autoFocus
            placeholder="请输入项目名称"
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void handleSubmit()
            }}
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
            disabled={submitting || !name.trim()}
          >
            {submitting ? '处理中...' : confirmText}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
