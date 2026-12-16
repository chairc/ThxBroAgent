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

import { useEffect, useRef } from 'react'
import RFB from '@novnc/novnc'
import { useI18n } from '@/i18n/provider'

export type VNCStatus = 'connecting' | 'connected' | 'disconnected' | 'error'

/**
 * noVNC 画面挂载点
 *
 * 明暗模式决策: 远程桌面固定黑底(#000), 刻意不接入设计 token。
 * 理由: noVNC 渲染的是真实桌面像素, 底色只在画面未铺满时露出;
 * 远程桌面本身属于"深色表面"(与终端/代码预览区同类),
 * 固定深色可避免浅色模式下露出刺眼白边, 故整块不随主题切换。
 */
type VNCViewerProps = Readonly<{
  url: string
  viewOnly?: boolean
  onStatusChange?: (status: VNCStatus, detail?: string) => void
}>

export function VNCViewer({ url, viewOnly, onStatusChange }: VNCViewerProps) {
  const displayRef = useRef<HTMLDivElement>(null)
  const { t } = useI18n()

  useEffect(() => {
    if (!displayRef.current) return

    onStatusChange?.('connecting')

    let rfb: RFB | null = null
    try {
      rfb = new RFB(displayRef.current, url, {
        credentials: { password: '', username: '', target: '' },
      })

      rfb.viewOnly = viewOnly || false
      rfb.scaleViewport = true
      rfb.background = '#000'

      rfb.addEventListener('connect', () => onStatusChange?.('connected'))
      rfb.addEventListener('disconnect', (e: CustomEvent) => {
        if (e.detail?.clean) {
          onStatusChange?.('disconnected', t('vnc.status.disconnected'))
        } else {
          onStatusChange?.('error', t('vnc.status.errorDisconnected'))
        }
      })
      rfb.addEventListener('securityfailure', () => {
        onStatusChange?.('error', t('vnc.status.authFailed'))
      })
    } catch {
      onStatusChange?.('error', t('vnc.status.connectFailed'))
    }

    return () => {
      try { rfb?.disconnect() } catch { /* noop */ }
    }
  }, [url, viewOnly, onStatusChange, t])

  return (
    <div
      ref={displayRef}
      style={{ width: '100%', height: '100%', background: '#000' }}
    />
  )
}
