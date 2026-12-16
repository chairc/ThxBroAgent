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

import { Languages } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { LOCALE_LABELS, SUPPORTED_LOCALES, normalizeLocale } from '@/i18n/config'
import { useI18n } from '@/i18n/provider'

/**
 * 语言选项列表(radio 列表, 不含外层菜单)
 *
 * 供右上角语言按钮的菜单与左侧面板「外观设置」子菜单共用;
 * i18n 关闭时不渲染任何入口(与改动前一致)。
 */
export function LocaleMenuItems() {
  const { locale, setLocale, enabled } = useI18n()
  if (!enabled) return null

  return (
    <DropdownMenuRadioGroup
      value={locale}
      onValueChange={(value) => {
        const next = normalizeLocale(value)
        if (next) setLocale(next)
      }}
    >
      {SUPPORTED_LOCALES.map((code) => (
        <DropdownMenuRadioItem key={code} value={code} className="cursor-pointer">
          {LOCALE_LABELS[code]}
        </DropdownMenuRadioItem>
      ))}
    </DropdownMenuRadioGroup>
  )
}

/**
 * 语言切换器
 *
 * 触发按钮使用 `aria-label`/`title` 标注用途, 键盘可达;
 * side/align 可按放置位置调整菜单弹出方向(左侧面板用 right, 登录页右上角用 bottom)。
 * onOpenChange: 菜单开关回调(左侧面板用于锁定/释放悬停浮层)。
 */
export function LocaleToggle({
  side = 'right',
  align = 'end',
  onOpenChange,
}: {
  side?: 'top' | 'right' | 'bottom' | 'left'
  align?: 'start' | 'center' | 'end'
  /** 菜单开关回调(悬停浮层场景用于锁定/释放左侧面板) */
  onOpenChange?: (open: boolean) => void
}) {
  const { enabled, t } = useI18n()
  if (!enabled) return null

  return (
    <DropdownMenu onOpenChange={onOpenChange} modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          className="cursor-pointer text-muted-foreground focus-visible:ring-0"
          aria-label={t('common.switchLanguage')}
          title={t('common.switchLanguage')}
        >
          <Languages />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align={align} side={side}>
        <LocaleMenuItems />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
