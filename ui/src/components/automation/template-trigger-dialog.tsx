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

import {useState} from 'react'
import {useRouter} from 'next/navigation'
import {Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter} from '@/components/ui/dialog'
import {Button} from '@/components/ui/button'
import {Textarea} from '@/components/ui/textarea'
import {Label} from '@/components/ui/label'
import {toast} from 'sonner'
import {templateTaskApi} from '@/lib/api'
import type {TemplateTask} from '@/lib/api/types'
import {useI18n} from '@/i18n/provider'
import {AttachmentUploader} from './attachment-uploader'

type TemplateTriggerDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  task: TemplateTask | null
  onSuccess: () => void
}>

/**
 * 模板任务触发确认框
 *
 * 预填模板 message 与附件, 允许临时修改后执行(不污染模板本身):
 * - message: 可编辑文本
 * - attachments: 可上传新文件/移除预置附件(仅本次生效)
 */
export function TemplateTriggerDialog({
  open,
  onOpenChange,
  task,
  onSuccess,
}: TemplateTriggerDialogProps) {
  const router = useRouter()
  const { t } = useI18n()
  const [message, setMessage] = useState('')
  const [attachments, setAttachments] = useState<string[]>([])
  const [submitting, setSubmitting] = useState(false)

  // 弹窗打开/任务变更时, 用模板预设值填充表单: 渲染期比较上一次的入参
  // 初值为 undefined 哨兵: 首次渲染也执行一次填充, 与改造前 effect 挂载即运行一致
  const [prevTask, setPrevTask] = useState<TemplateTask | null | undefined>(undefined)
  const [prevOpen, setPrevOpen] = useState<boolean | undefined>(undefined)
  if (task !== prevTask || open !== prevOpen) {
    setPrevTask(task)
    setPrevOpen(open)
    if (task) {
      setMessage(task.message)
      setAttachments(task.attachments ? [...task.attachments] : [])
    }
  }

  const handleTrigger = async () => {
    if (!task) return
    setSubmitting(true)
    try {
      // 仅在 message/attachments 与模板预设不同时传递 override
      const messageOverride = message !== task.message ? message : null
      // task.attachments 类型为 string[], 但防御性处理 null/undefined
      const taskAttachments = task.attachments ?? []
      const attachmentsChanged =
        attachments.length !== taskAttachments.length ||
        attachments.some((id, i) => id !== taskAttachments[i])

      const result = await templateTaskApi.trigger(task.task_id, {
        message_override: messageOverride,
        attachments_override: attachmentsChanged ? attachments : null,
      })
      if (result.session_id) {
        toast.success(t('automation.templateTrigger.triggered'))
        router.push(`/sessions/${result.session_id}`)
      } else {
        toast.warning(t('automation.templateTrigger.noSession'))
      }
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('automation.common.triggerFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[520px]">
        <DialogHeader>
          <DialogTitle>{t('automation.templateTrigger.title', { name: task?.name ?? '' })}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* 任务指令(可临时修改) */}
          <div className="space-y-1.5">
            <Label>{t('automation.templateTrigger.message')}</Label>
            <Textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              rows={4}
            />
            <p className="text-xs text-muted-foreground">
              {t('automation.templateTrigger.messageHint')}
            </p>
          </div>

          {/* 附件上传(可增删, 仅本次生效) */}
          <div className="space-y-1.5">
            <Label>{t('automation.templateTrigger.attachments')}</Label>
            <AttachmentUploader
              value={attachments}
              onChange={setAttachments}
            />
            {attachments.length === 0 && (
              <p className="text-xs text-muted-foreground">{t('automation.templateTrigger.noAttachments')}</p>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleTrigger} disabled={submitting}>
            {submitting ? t('automation.templateTrigger.triggering') : t('automation.templateTrigger.confirm')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
