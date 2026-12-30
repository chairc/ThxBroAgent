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

import type { LoginBrandLine, LoginBrandLineStyle } from '@/lib/api'
import { Sparkles } from 'lucide-react'

/** 登录页标语行样式 → 具体排版 class(由后台通用配置选择预设) */
const BRAND_LINE_STYLE_CLASS: Record<LoginBrandLineStyle, string> = {
  default: 'mt-2 text-sm text-muted-foreground',
  subtle: 'mt-0.5 text-xs text-muted-foreground',
  accent: 'mt-0.5 text-xs text-primary',
}

/** 品牌区对外属性 */
type LoginBrandHeaderProps = {
  /** 平台名称, 同时作为 LOGO 替代文本 */
  appName: string
  /** 浅色 LOGO 地址, 未配置时展示默认图标 */
  appLogo: string
  /** 深色 LOGO 地址, 未配置时深色模式沿用浅色版本 */
  appLogoDark: string
  /** 后台配置的登录页标语行 */
  brandLines: LoginBrandLine[]
}

/**
 * 登录页品牌区
 *
 * 展示 LOGO、平台名称与标语行; 深色 LOGO 通过 dark: 变体自动切换,
 * LOGO 未配置时回退为渐变底色的默认图标
 *
 * Args:
 *   props: 平台名称、浅色/深色 LOGO 地址与标语行
 *
 * Returns:
 *  JSX 品牌区(LOGO、标题与标语行)
 */
export function LoginBrandHeader({
  appName,
  appLogo,
  appLogoDark,
  brandLines,
}: LoginBrandHeaderProps) {
  return (
    <div className="mb-8 flex flex-col items-center text-center">
      {/* 深色 LOGO 通过 dark: 变体自动切换, 未配置时沿用浅色版本 */}
      {appLogoDark ? (
        <>
          {appLogo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={appLogo}
              alt={appName}
              className="mb-4 size-14 rounded-2xl object-cover shadow-lg shadow-primary/20 dark:hidden"
            />
          ) : (
            <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-primary/70 text-primary-foreground shadow-lg shadow-primary/20 dark:hidden">
              <Sparkles className="size-7" />
            </div>
          )}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={appLogoDark}
            alt={appName}
            className="mb-4 hidden size-14 rounded-2xl object-cover shadow-lg shadow-primary/20 dark:block"
          />
        </>
      ) : appLogo ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={appLogo}
          alt={appName}
          className="mb-4 size-14 rounded-2xl object-cover shadow-lg shadow-primary/20"
        />
      ) : (
        <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-primary/70 text-primary-foreground shadow-lg shadow-primary/20">
          <Sparkles className="size-7" />
        </div>
      )}
      <h1 className="text-2xl font-semibold tracking-tight text-foreground">{appName}</h1>
      {/* 标语行: 内容与样式均来自后台「通用配置」, 未配置时使用默认文案 */}
      {brandLines.map((line, index) => (
        <p key={`${index}-${line.text}`} className={BRAND_LINE_STYLE_CLASS[line.style]}>
          {line.text}
        </p>
      ))}
    </div>
  )
}
