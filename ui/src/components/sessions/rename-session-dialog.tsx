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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {Button} from '@/components/ui/button'
import {useI18n} from '@/i18n/provider'

/** 标题长度上限(与会话详情页行内编辑框的 maxLength 保持一致) */
export const MAX_SESSION_TITLE_LENGTH = 100

type RenameSessionDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 输入框当前值(受控) */
  value: string
  onValueChange: (value: string) => void
  /** 是否允许提交(非空且与原标题不同, 由父组件判定) */
  canSubmit: boolean
  onConfirm: () => Promise<void>
}

/**
 * 重命名任务弹窗
 *
 * 输入值刻意受控于父组件: 本组件常驻挂载(否则关闭动画会被跳过),
 * 若把草稿放组件内部, 换一个任务重新打开时会残留上一次的输入,
 * 需要额外 effect 才能在打开瞬间同步初值; 放在父组件的打开事件里初始化更直接。
 */
export function RenameSessionDialog({
  open,
  onOpenChange,
  value,
  onValueChange,
  canSubmit,
  onConfirm,
}: RenameSessionDialogProps) {
  const {t} = useI18n()
  const [saving, setSaving] = useState(false)

  const handleConfirm = async () => {
    if (!canSubmit || saving) return
    setSaving(true)
    try {
      await onConfirm()
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[440px]">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">
            {t('sessions.rename.title')}
          </DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
            {t('sessions.rename.description')}
          </DialogDescription>
        </DialogHeader>
        <input
          autoFocus
          value={value}
          onChange={(e) => onValueChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              void handleConfirm()
            }
          }}
          maxLength={MAX_SESSION_TITLE_LENGTH}
          aria-label={t('sessions.rename.inputAria')}
          placeholder={t('sessions.rename.placeholder')}
          className="bg-background border-input w-full rounded-md border px-3 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/50"
        />
        <DialogFooter>
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => onOpenChange(false)}
            disabled={saving}
          >
            {t('common.cancel')}
          </Button>
          <Button
            className="cursor-pointer"
            onClick={handleConfirm}
            disabled={!canSubmit || saving}
          >
            {saving ? t('sessions.rename.saving') : t('common.confirm')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
