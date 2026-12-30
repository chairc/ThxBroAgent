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

import React from 'react'
import type { Metadata, Viewport } from 'next'
import { RootLayoutClient } from './layout-client'
import { APP_NAME } from '@/lib/config/app-config'
import { loadServerUiConfig } from '@/lib/api/server-ui-config'
import { getServerLocale } from '@/i18n/server'
import { translate } from '@/i18n/translate'
import './globals.css'

export async function generateMetadata(): Promise<Metadata> {
  const config = await loadServerUiConfig()
  const locale = await getServerLocale(config)
  return {
    title: config.app_name || APP_NAME,
    description: translate(locale, 'common.appDescription'),
    icons: {
      icon: config.app_logo || '/icon.png',
    },
  }
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  // 移动端软键盘弹出时收缩布局视口(Android Chrome), 避免输入框被键盘遮挡
  interactiveWidget: 'resizes-content',
}

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const config = await loadServerUiConfig()
  const locale = await getServerLocale(config)
  return (
    <html lang={locale} suppressHydrationWarning>
      <body className="overflow-hidden">
        {/* 首屏动效状态: 在 React 挂载前按本机偏好与系统设置写入 data-motion,
            避免用户已关闭动效时仍先播放一次入场动画 */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var p=localStorage.getItem('ui-motion-preference')||'system';var r=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;var e=p==='off'?false:p==='on'?true:!r;document.documentElement.setAttribute('data-motion',e?'on':'off')}catch(e){}})()",
          }}
        />
        {/* 首屏主题风格: 在 React 挂载前按本机偏好写入 data-theme,
            避免用户已选新风格时首屏先闪一帧默认风格; 缺失或非法值不写属性(= 现状) */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var t=localStorage.getItem('ui-theme-preference');if(t==='azure'||t==='ink'||t==='aurora'){document.documentElement.setAttribute('data-theme',t)}}catch(e){}})()",
          }}
        />
        <RootLayoutClient initialLocale={locale} i18nEnabled={config.i18n_enabled === true}>
          {children}
        </RootLayoutClient>
      </body>
    </html>
  )
}
