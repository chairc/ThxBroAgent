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

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { GitBranch } from 'lucide-react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { projectApi, sessionApi } from '@/lib/api'
import { useI18n } from '@/i18n/provider'

type DispatchMode = 'queue' | 'parallel'

type ParallelDispatchBarProps = Readonly<{
  /** 是否确有执行中的轮次(由调用方按时间线非空 + 会话状态判定) */
  active: boolean
  /** P1-3 同会话排队开关: 开启时才提供"排到之后" */
  queueEnabled?: boolean
  /** 排队执行回调(复用当前会话发送链路, 由服务端入队) */
  onQueueSend?: (message: string) => Promise<void>
  /** 当前会话所属项目(新任务继承项目归属, 便于账本按项目聚合) */
  projectId?: string | null
}>

/**
 * 运行中继续派活入口(助理层P0)
 *
 * 仅在"确有执行中的轮次"时出现, 新会话/空闲/等待人类输入一律不渲染,
 * 避免与 TRAE 宝不一致的固定提示噪声。
 *
 * 出现时给可执行动作而非说明文字(短标题 + 动作名, 不写长句):
 *  - 排到之后(P1-3 队列开启时): 复用当前会话发送链路, 服务端按 FIFO 入队;
 *  - 新建会话: 复用既有"创建会话 + ?init= 首条消息"链路, 不新增执行内核路径。
 *
 * 失败时停留当前页并提示错误, 不改变当前任务状态。
 */
export function ParallelDispatchBar({
  active,
  queueEnabled = false,
  onQueueSend,
  projectId,
}: ParallelDispatchBarProps) {
  const router = useRouter()
  const { t } = useI18n()
  const [mode, setMode] = useState<DispatchMode | null>(null)
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (!active) return null

  const canQueue = queueEnabled && typeof onQueueSend === 'function'

  const queueToCurrent = async (text: string) => {
    if (!onQueueSend) return
    await onQueueSend(text)
    toast.success(t('chat.dispatch.queued'))
  }

  const dispatchParallel = async (text: string) => {
    const session = await sessionApi.createSession()
    if (projectId) {
      // 项目归属失败不阻断派活: 仅影响分组展示, 不应让用户丢失已输入的目标
      try {
        await projectApi.assignSession({ session_id: session.session_id, project_id: projectId })
      } catch {
        // 静默: 新任务仍可正常执行, 只是落在未分组
      }
    }
    const encoded = btoa(encodeURIComponent(JSON.stringify({ message: text, attachments: [] })))
    setMode(null)
    setMessage('')
    router.push(`/sessions/${session.session_id}?init=${encoded}`)
    toast.success(t('chat.dispatch.startedNew'))
  }

  const handleSubmit = async () => {
    const text = message.trim()
    if (!mode || !text || submitting) return
    setSubmitting(true)
    try {
      if (mode === 'queue') {
        await queueToCurrent(text)
      } else {
        await dispatchParallel(text)
      }
      setMode(null)
      setMessage('')
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('chat.dispatch.failed'))
      setSubmitting(false)
    }
  }

  const queueMode = mode === 'queue'

  return (
    <>
      <div className="mb-2 flex items-center justify-between gap-3 rounded-lg border border-dashed px-3 py-2">
        <p className="min-w-0 text-xs text-muted-foreground">{t('chat.dispatch.running')}</p>
        <div className="flex shrink-0 items-center gap-1">
          {canQueue && (
            <Button
              variant="ghost"
              size="sm"
              data-testid="dispatch-queue"
              onClick={() => setMode('queue')}
            >
              {t('chat.dispatch.queue')}
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            data-testid="dispatch-new-session"
            onClick={() => setMode('parallel')}
          >
            <GitBranch className="h-4 w-4" />
            {t('chat.dispatch.newSession')}
          </Button>
        </div>
      </div>

      <Dialog open={mode !== null} onOpenChange={(next) => !submitting && !next && setMode(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogTitle>
            {queueMode ? t('chat.dispatch.queue') : t('chat.dispatch.newSession')}
          </DialogTitle>
          <p className="text-sm text-muted-foreground">
            {queueMode ? t('chat.dispatch.queueHint') : t('chat.dispatch.newSessionHint')}
          </p>
          <Textarea
            autoFocus
            rows={4}
            maxLength={4000}
            value={message}
            placeholder={
              queueMode
                ? t('chat.dispatch.queuePlaceholder')
                : t('chat.dispatch.newSessionPlaceholder')
            }
            onChange={(event) => setMessage(event.target.value)}
          />
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" disabled={submitting} onClick={() => setMode(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              data-testid="dispatch-submit"
              disabled={submitting || !message.trim()}
              onClick={() => void handleSubmit()}
            >
              {submitting
                ? t('chat.dispatch.submitting')
                : queueMode
                  ? t('chat.dispatch.queueSubmit')
                  : t('chat.dispatch.createAndStart')}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
