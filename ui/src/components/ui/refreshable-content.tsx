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

import * as React from 'react'
import { Loader2 } from 'lucide-react'

import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'

export interface RefreshableContentProps extends React.HTMLAttributes<HTMLDivElement> {
  /** 是否处于刷新中: 动效开启时展示毛玻璃遮罩与居中加载圈 */
  refreshing: boolean
  /** 内容层附加样式(滚动区可在此声明 overflow-y-auto) */
  contentClassName?: string
}

/**
 * 可刷新内容区
 *
 * 刷新按钮点击后, 需要更新的内容区域同步给出反馈:
 * - 界面动效开启: 内容区覆盖一层毛玻璃遮罩并降低透明度, 中央显示旋转加载圈,
 *   同时禁用交互, 避免用户操作到旧数据;
 * - 界面动效关闭: 不渲染任何遮罩、过渡或加载圈, 内容原样保留并直接等待刷新完成。
 *
 * 遮罩与内容层同级绝对定位, 不随内部滚动区滚走。
 */
export function RefreshableContent({
  refreshing,
  className,
  contentClassName,
  children,
  ...props
}: RefreshableContentProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const active = refreshing && motionEnabled

  return (
    <div
      aria-busy={refreshing}
      className={cn('relative', className)}
      {...props}
    >
      <div
        className={cn(
          motionEnabled && 'transition-opacity duration-200',
          active && 'pointer-events-none select-none opacity-60',
          contentClassName,
        )}
      >
        {children}
      </div>

      {active && (
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-[inherit] bg-background/30 backdrop-blur-sm"
        >
          <span className="flex size-10 items-center justify-center rounded-full border border-border bg-background/90 shadow-sm">
            <Loader2 className="size-5 animate-spin text-primary" />
          </span>
          <span className="sr-only">{t('ui.refreshing')}</span>
        </div>
      )}
    </div>
  )
}
