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

import type { ComponentProps } from 'react'
import { ThemeProvider as NextThemesProvider } from 'next-themes'

/**
 * 主题 Provider(明暗模式基座)
 *
 * 三态语义由 next-themes 提供:
 * - system: 跟随操作系统 prefers-color-scheme, 系统切换时实时联动
 * - light / dark: 用户显式指定, 覆盖系统设置
 *
 * 通过 attribute="class" 把 .dark 打到 <html> 上, 与 globals.css 的
 * `@custom-variant dark (&:is(.dark *))` 及 :root/.dark 双套设计 token 对接;
 * 持久化默认写入 localStorage("theme"), 刷新后保持。
 * 首屏闪烁由 layout.tsx 已有的 suppressHydrationWarning + 注入脚本规避。
 *
 * disableTransitionOnChange: 切换瞬间禁用颜色过渡, 避免整页元素渐变闪烁。
 */
export function ThemeProvider({ children, ...props }: ComponentProps<typeof NextThemesProvider>) {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="system"
      enableSystem
      disableTransitionOnChange
      {...props}
    >
      {children}
    </NextThemesProvider>
  )
}
