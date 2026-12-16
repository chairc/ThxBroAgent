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

import { useState, useEffect, useRef } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { toast } from 'sonner'
import { templateTaskApi } from '@/lib/api'
import type { TemplateTask, CreateTemplateTaskParams } from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'
import { AttachmentUploader } from './attachment-uploader'

type TemplateTaskFormDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  editingTask: TemplateTask | null
  onSuccess: () => void
}>

/**
 * 模板任务新建/编辑对话框
 */
export function TemplateTaskFormDialog({
  open,
  onOpenChange,
  editingTask,
  onSuccess,
}: TemplateTaskFormDialogProps) {
  const { t } = useI18n()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [message, setMessage] = useState('')
  const [attachments, setAttachments] = useState<string[]>([])
  const [submitting, setSubmitting] = useState(false)
  const messageRef = useRef<HTMLTextAreaElement>(null)

  /** 自适应高度: 内容驱动高度增长, 上限200px超出滚动 */
  const adjustTextareaHeight = () => {
    const el = messageRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }

  // 值变化时重算高度(编辑模式填充/清空等场景)
  useEffect(() => {
    adjustTextareaHeight()
  }, [message])

  // 打开/编辑对象变化时填充表单: 渲染期比较上一次的入参, 不用 effect 同步
  // 初值为 undefined 哨兵: 首次渲染也执行一次填充, 与改造前 effect 挂载即运行一致
  const [prevEditingTask, setPrevEditingTask] = useState<TemplateTask | null | undefined>(undefined)
  const [prevOpen, setPrevOpen] = useState<boolean | undefined>(undefined)
  if (editingTask !== prevEditingTask || open !== prevOpen) {
    setPrevEditingTask(editingTask)
    setPrevOpen(open)
    if (editingTask) {
      setName(editingTask.name)
      setDescription(editingTask.description || '')
      setMessage(editingTask.message)
      setAttachments(editingTask.attachments || [])
    } else {
      setName('')
      setDescription('')
      setMessage('')
      setAttachments([])
    }
  }

  const handleSubmit = async () => {
    if (!name.trim()) {
      toast.error(t('automation.templateForm.nameRequired'))
      return
    }
    if (!message.trim()) {
      toast.error(t('automation.templateForm.messageRequired'))
      return
    }
    setSubmitting(true)
    try {
      const params: CreateTemplateTaskParams = {
        name: name.trim(),
        message: message.trim(),
        attachments,
        description: description.trim(),
      }
      if (editingTask) {
        await templateTaskApi.update(editingTask.task_id, params)
        toast.success(t('automation.templateForm.updateSuccess'))
      } else {
        await templateTaskApi.create(params)
        toast.success(t('automation.templateForm.createSuccess'))
      }
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('automation.common.operationFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[560px] max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{editingTask ? t('automation.templateForm.editTitle') : t('automation.templateForm.createTitle')}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-1.5">
            <Label>{t('automation.templateForm.name')}</Label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('automation.templateForm.namePlaceholder')}
              maxLength={50}
            />
          </div>

          <div className="space-y-1.5">
            <Label>{t('automation.templateForm.description')}</Label>
            <Input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t('automation.templateForm.descriptionPlaceholder')}
            />
          </div>

          <div className="space-y-1.5">
            <Label>{t('automation.templateForm.message')}</Label>
            <AttachmentUploader
              value={attachments}
              onChange={setAttachments}
            >
              <textarea
                ref={messageRef}
                value={message}
                onChange={(e) => {
                  setMessage(e.target.value)
                  adjustTextareaHeight()
                }}
                placeholder={t('automation.templateForm.messagePlaceholder')}
                rows={1}
                className="scrollbar-hide outline-none w-full text-sm resize-none overflow-y-auto min-h-[40px]"
                style={{maxHeight: '200px'}}
              />
            </AttachmentUploader>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting
              ? t('automation.common.submitting')
              : editingTask
                ? t('common.save')
                : t('common.create')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
