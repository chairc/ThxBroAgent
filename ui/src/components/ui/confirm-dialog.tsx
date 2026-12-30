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

/**
 * 通用确认弹窗
 *
 * 统一替换原生 confirm() 的 Dialog 实现, 保持全站删除/危险操作确认交互一致。
 * 基于 Radix Dialog, 支持 loading 状态(异步操作期间禁用按钮)。
 */
type ConfirmDialogProps = Readonly<{
  /** 弹窗开关 */
  open: boolean
  /** 开关回调(关闭时传false) */
  onOpenChange: (open: boolean) => void
  /** 标题(缺省按字典) */
  title?: string
  /** 描述内容(支持ReactNode以嵌入动态文本) */
  description: React.ReactNode
  /** 确认按钮文案(缺省按字典) */
  confirmText?: string
  /** 取消按钮文案(缺省按字典) */
  cancelText?: string
  /** 确认按钮是否为危险样式(默认true, 红色) */
  destructive?: boolean
  /** 异步操作进行中(禁用按钮, 显示loading文案) */
  loading?: boolean
  /** loading 状态下的确认按钮文案(缺省按字典) */
  loadingText?: string
  /** 附加内容(如勾选项), 渲染在描述与按钮之间 */
  children?: React.ReactNode
  /** 确认回调 */
  onConfirm: () => void
}>

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmText,
  cancelText,
  destructive = true,
  loading = false,
  loadingText,
  children,
  onConfirm,
}: ConfirmDialogProps) {
  const { t } = useI18n()
  const resolvedTitle = title ?? t('ui.confirm.title')
  const resolvedConfirmText = confirmText ?? t('common.confirmDelete')
  const resolvedCancelText = cancelText ?? t('common.cancel')
  const resolvedLoadingText = loadingText ?? t('ui.confirm.processing')

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[440px]">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">{resolvedTitle}</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
            {description}
          </DialogDescription>
        </DialogHeader>
        {children}
        <DialogFooter>
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => onOpenChange(false)}
            disabled={loading}
          >
            {resolvedCancelText}
          </Button>
          <Button
            variant={destructive ? 'destructive' : 'default'}
            className="cursor-pointer"
            onClick={onConfirm}
            disabled={loading}
          >
            {loading ? resolvedLoadingText : resolvedConfirmText}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
