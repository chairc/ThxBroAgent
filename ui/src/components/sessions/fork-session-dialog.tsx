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
import { useI18n } from '@/i18n/provider'

/** 续跑消息长度上限(与后端聊天输入的合理上限对齐,防误粘超长文本) */
const MAX_RESUME_MESSAGE_LENGTH = 2000

export type ForkSessionDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 确认分叉: 传入用户填写的续跑消息(空串=不续跑,新会话等待输入),返回是否成功 */
  onConfirm: (resumeMessage: string) => Promise<boolean>
}

/**
 * 分叉任务弹窗(S2轨迹回放与分叉)
 *
 * 从最后一轮用户消息之前分叉出新会话(复制之前的历史,丢弃最后一轮),
 * 用于失败任务重跑或同起点 A/B 对比;可选填写续跑消息立即后台执行。
 */
export function ForkSessionDialog({
  open,
  onOpenChange,
  onConfirm,
}: ForkSessionDialogProps) {
  const [resumeDraft, setResumeDraft] = useState('')
  const [forking, setForking] = useState(false)
  const { t } = useI18n()

  const handleConfirm = async () => {
    if (forking) return
    setForking(true)
    try {
      const ok = await onConfirm(resumeDraft.trim())
      if (ok) {
        setResumeDraft('')
        onOpenChange(false)
      }
    } finally {
      setForking(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">{t('sessions.fork.title')}</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
            {t('sessions.fork.description')}
          </DialogDescription>
        </DialogHeader>
        <textarea
          value={resumeDraft}
          onChange={(e) => setResumeDraft(e.target.value)}
          maxLength={MAX_RESUME_MESSAGE_LENGTH}
          aria-label={t('sessions.fork.resumeAria')}
          placeholder={t('sessions.fork.resumePlaceholder')}
          rows={3}
          className="bg-background border-input w-full resize-none rounded-md border px-3 py-2 text-sm outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/50"
        />
        <DialogFooter>
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => onOpenChange(false)}
            disabled={forking}
          >
            {t('common.cancel')}
          </Button>
          <Button className="cursor-pointer" onClick={handleConfirm} disabled={forking}>
            {forking ? t('sessions.fork.creating') : t('sessions.fork.confirm')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
