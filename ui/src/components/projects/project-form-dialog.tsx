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
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'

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
  title,
  description,
  initialName = '',
  confirmText,
  onSubmit,
}: ProjectFormDialogProps) {
  const { t } = useI18n()
  const resolvedTitle = title ?? t('projects.createTitle')
  const resolvedDescription = description ?? t('sessions.projectForm.description')
  const resolvedConfirmText = confirmText ?? t('common.create')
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
          <DialogTitle className="text-lg font-semibold">{resolvedTitle}</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {resolvedDescription}
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="project-name">{t('sessions.projectForm.nameLabel')}</Label>
          <Input
            id="project-name"
            value={name}
            maxLength={50}
            autoFocus
            placeholder={t('sessions.projectForm.namePlaceholder')}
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
            {t('common.cancel')}
          </Button>
          <Button
            className="cursor-pointer"
            onClick={() => void handleSubmit()}
            disabled={submitting || !name.trim()}
          >
            {submitting ? t('sessions.projectForm.submitting') : resolvedConfirmText}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
