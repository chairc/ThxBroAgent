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

import { useMemo, useCallback, useState } from 'react'
import dynamic from 'next/dynamic'
import { Loader2, WifiOff, Radio } from 'lucide-react'
import { buildVNCUrl } from '@/lib/local/vnc-url'
import { useI18n } from '@/i18n/provider'
import type { VNCStatus } from '@/components/vnc/vnc-viewer'

/**
 * VNCViewer 动态导入 (SSR 安全)
 * noVNC 依赖浏览器 API,必须在客户端加载
 */
const VNCViewer = dynamic(
  () => import('@/components/vnc/vnc-viewer').then((m) => ({ default: m.VNCViewer })),
  { ssr: false },
)

export type EmbeddedVNCProps = Readonly<{
  /** 会话 ID,用于构造 VNC WS URL */
  sessionId: string
}>

/**
 * 内嵌 VNC 容器 — 嵌入工具预览面板的实时远程桌面
 *
 * 与 VNCOverlay (全屏) 对称,但更轻量:
 * - viewOnly=true: 仅监控,不干扰 agent 浏览器操作
 * - 无 ESC 监听、无 body overflow 锁定、无退出按钮
 * - 连接状态 UI 精简: 连接中 spinner / LIVE 徽标 / 错误蒙层
 * - 画面与状态蒙层固定深色(刻意不接设计 token): 远程桌面画面本身是
 *   深色表面, 浅底会与画面形成刺眼反差; 与终端/代码预览区同一策略
 */
export function EmbeddedVNC({ sessionId }: EmbeddedVNCProps) {
  const { t } = useI18n()
  const vncUrl = useMemo(() => buildVNCUrl(sessionId), [sessionId])
  const [status, setStatus] = useState<VNCStatus>('connecting')
  const [errorDetail, setErrorDetail] = useState('')

  /**
   * 稳定回调: useCallback 保证引用不变,
   * 避免 VNCViewer useEffect 因回调变化触发重连
   */
  const handleStatusChange = useCallback((s: VNCStatus, detail?: string) => {
    setStatus(s)
    if (s === 'error' || s === 'disconnected') {
      setErrorDetail(detail || t('vnc.status.failed'))
    }
  }, [t])

  const hasError = status === 'error' || status === 'disconnected'

  return (
    <div className="relative w-full h-full bg-black">
      <VNCViewer url={vncUrl} viewOnly onStatusChange={handleStatusChange} />

      {/* LIVE 徽标: 连接成功时显示 */}
      {status === 'connected' && (
        <div className="absolute top-2 left-2 z-10 flex items-center gap-1 px-2 py-0.5 rounded-full bg-destructive-600/90 text-white text-xs font-medium">
          <Radio size={10} className="animate-pulse" />
          <span>{t('vnc.live')}</span>
        </div>
      )}

      {/* 连接中蒙层 */}
      {status === 'connecting' && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/80 z-10">
          <Loader2 className="size-5 text-white animate-spin" />
          <span className="text-xs text-neutral-300">{t('vnc.embedded.connecting')}</span>
        </div>
      )}

      {/* 错误/断开蒙层 */}
      {hasError && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/85 z-10">
          <WifiOff className="size-6 text-neutral-400" />
          <span className="text-xs text-neutral-400 text-center px-4">
            {errorDetail}
          </span>
        </div>
      )}
    </div>
  )
}
