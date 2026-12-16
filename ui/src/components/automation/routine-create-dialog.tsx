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
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { toast } from 'sonner'
import { routineApi } from '@/lib/api'
import { useI18n } from '@/i18n/provider'

type RoutineCreateDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  onSuccess: () => void
}>

/**
 * 从既有会话蒸馏创建例程对话框
 *
 * 输入: 源会话ID(会话详情页地址栏 sessions/ 后的一串字符,须为本人会话)
 * + 例程名称。后端读取会话末段轨迹经轻量LLM泛化为参数化模板({{槽位}})。
 */
export function RoutineCreateDialog({ open, onOpenChange, onSuccess }: RoutineCreateDialogProps) {
  const { t } = useI18n()
  const [sessionId, setSessionId] = useState('')
  const [name, setName] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 打开时重置表单: 渲染期比较上一次的 open, 不用 effect 同步
  const [prevOpen, setPrevOpen] = useState(open)
  if (open !== prevOpen) {
    setPrevOpen(open)
    if (open) {
      setSessionId('')
      setName('')
    }
  }

  const handleSubmit = async () => {
    if (!sessionId.trim()) {
      toast.error(t('automation.routineCreate.sessionRequired'))
      return
    }
    if (!name.trim()) {
      toast.error(t('automation.routineCreate.nameRequired'))
      return
    }
    setSubmitting(true)
    try {
      await routineApi.createFromSession({
        session_id: sessionId.trim(),
        name: name.trim(),
      })
      toast.success(t('automation.routineCreate.success'))
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('automation.common.createFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[480px]">
        <DialogHeader>
          <DialogTitle>{t('automation.routineCreate.title')}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-1.5">
            <Label>{t('automation.routineCreate.sessionId')}</Label>
            <Input
              value={sessionId}
              onChange={(e) => setSessionId(e.target.value)}
              placeholder={t('automation.routineCreate.sessionPlaceholder')}
              maxLength={64}
            />
            <p className="text-xs text-muted-foreground">
              {t('automation.routineCreate.sessionHint')}
            </p>
          </div>
          <div className="space-y-1.5">
            <Label>{t('automation.routineCreate.name')}</Label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('automation.routineCreate.namePlaceholder')}
              maxLength={50}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? t('automation.routineCreate.submitting') : t('common.create')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
