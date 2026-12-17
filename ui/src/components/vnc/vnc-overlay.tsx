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

import { useEffect, useMemo, useCallback, useState } from 'react'
import dynamic from 'next/dynamic'
import { X, Loader2, WifiOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { buildVNCUrl } from '@/lib/local/vnc-url'
import { useI18n } from '@/i18n/provider'
import type { VNCStatus } from '@/components/vnc/vnc-viewer'

const VNCViewer = dynamic(
  () => import('@/components/vnc/vnc-viewer').then((m) => ({ default: m.VNCViewer })),
  { ssr: false },
)

export type VNCOverlayProps = Readonly<{
  sessionId: string
  onClose: () => void
}>

export function VNCOverlay({ sessionId, onClose }: VNCOverlayProps) {
  const { t } = useI18n()
  const vncUrl = useMemo(() => buildVNCUrl(sessionId), [sessionId])
  const [status, setStatus] = useState<VNCStatus>('connecting')
  const [errorDetail, setErrorDetail] = useState('')

  const handleStatusChange = useCallback((s: VNCStatus, detail?: string) => {
    setStatus(s)
    if (s === 'error' || s === 'disconnected') {
      setErrorDetail(detail || t('vnc.status.failed'))
    }
  }, [t])

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = ''
    }
  }, [onClose])

  const hasError = status === 'error' || status === 'disconnected'

  // 明暗模式决策: 全屏覆盖层与其上的状态蒙层固定深色(slate/white 硬编码, 不接设计 token)。
  // 远程桌面画面本身即深色表面, 全屏场景下浅色外框与画面反差过大;
  // 与 EmbeddedVNC / 终端/代码预览区保持同一策略。
  return (
    <div className="fixed inset-0 z-50 bg-black flex flex-col animate-in fade-in duration-200">
      <div className="flex-1 relative">
        <VNCViewer url={vncUrl} viewOnly={false} onStatusChange={handleStatusChange} />

        {/* 连接中 */}
        {status === 'connecting' && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/80 z-10">
            <Loader2 className="size-8 text-white animate-spin" />
            <span className="text-sm text-neutral-300">{t('vnc.overlay.connecting')}</span>
          </div>
        )}

        {/* 连接失败 / 沙箱离线 */}
        {hasError && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/80 z-10">
            <div className="flex flex-col items-center gap-3 rounded-2xl bg-neutral-900/90 border border-neutral-700 px-10 py-8">
              <WifiOff className="size-10 text-neutral-400" />
              <div className="text-base font-medium text-white">{t('vnc.overlay.errorTitle')}</div>
              <p className="text-sm text-neutral-400 text-center max-w-[280px] leading-relaxed">
                {errorDetail || t('vnc.overlay.errorDetail')}
              </p>
              <Button
                variant="secondary"
                onClick={onClose}
                className="mt-2 gap-2 rounded-full px-6 bg-white/10 hover:bg-white/20 text-white border border-neutral-600 cursor-pointer"
              >
                <X size={14} />
                {t('vnc.exit')}
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* 底部退出按钮（仅连接成功时显示） */}
      {status === 'connected' && (
        <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-10">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center gap-2 rounded-full px-5 py-2 bg-black/60 backdrop-blur text-white/90 hover:bg-black/80 text-sm shadow-xl transition-colors cursor-pointer border border-white/10"
          >
            <X size={14} />
            {t('vnc.exit')}
          </button>
        </div>
      )}
    </div>
  )
}
