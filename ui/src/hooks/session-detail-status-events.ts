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

/**
 * 会话详情 SSE 状态类事件处理
 *
 * 将 step / tool / queued / wait / done / error 事件映射为会话状态、流式标记、
 * 终局通知与文件补拉等副作用；由 `useSessionDetail` 在事件并入时间线后调用。
 */

import type { Dispatch, SetStateAction } from 'react'
import { describeQueuedEvent } from '@/lib/session/session-events'
import { notifySessionEnd } from '@/lib/ui/web-notify'
import type { QueuedEventPayload, SessionDetail, SSEEventData } from '@/lib/api/types'
import { toast } from 'sonner'

/** 状态类事件处理所需的会话上下文 */
export type SessionStatusEventContext = {
  /** 当前会话状态引用，实时读写供回调与重连判定使用 */
  sessionStatusRef: { current: string | null }
  /** 当前会话标题引用，供终局通知读取 */
  sessionTitleRef: { current: string | undefined }
  /** 发送中标记引用，queued 回执时复位 */
  isSendMessageRef: { current: boolean }
  /** 更新会话详情状态 */
  setSession: Dispatch<SetStateAction<SessionDetail | null>>
  /** 更新流式状态 */
  setStreaming: Dispatch<SetStateAction<boolean>>
  /** 文件列表刷新引用，本机文件交付成功时触发补拉 */
  refreshFilesRef: { current: () => Promise<void> }
  /** done 后延迟补拉文件列表 */
  scheduleDelayedFileRefresh: () => void
  /** 是否展示排队回执提示（受 session_input_trigger 开关控制） */
  queuedToastEnabled: boolean
}

/**
 * 处理会话状态类的 SSE 事件
 *
 * 仅处理 step / tool / queued / wait / done / error 六类事件，其余事件直接忽略；
 * queued 为终止分支，处理后不再执行后续状态更新。
 *
 * Args:
 *   ev: 归一化后的 SSE 事件
 *   ctx: 会话状态引用、状态写入函数与通知回调
 */
export function handleSessionStatusEvent(ev: SSEEventData, ctx: SessionStatusEventContext): void {
  const {
    sessionStatusRef,
    sessionTitleRef,
    isSendMessageRef,
    setSession,
    setStreaming,
    refreshFilesRef,
    scheduleDelayedFileRefresh,
    queuedToastEnabled,
  } = ctx

  // 监听事件更新会话状态
  if (ev.type === 'step') {
    const stepData = ev.data as { status?: string }
    if (stepData.status === 'running') {
      sessionStatusRef.current = 'running'
      setSession((prev) => prev ? { ...prev, status: 'running' } : null)
    }
    if (stepData.status === 'waiting') {
      sessionStatusRef.current = 'waiting'
      setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
      setStreaming(false)
    }
  }

  // message_ask_user calling → 等待用户输入，切换为 waiting
  if (ev.type === 'tool') {
    const toolData = ev.data as { function?: string; status?: string; success?: boolean }
    if (toolData.function === 'message_ask_user' && toolData.status === 'calling') {
      sessionStatusRef.current = 'waiting'
      setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
      setStreaming(false)
    }
    // BE: web会话本机文件交付成功 → 补拉文件列表(附件已随交付回调入
    // session.files, 先于CALLED事件落库; 短延迟兜底网络回程, done兜底仍在)
    if (
      toolData.function === 'local_upload_file' &&
      toolData.status === 'called' &&
      toolData.success !== false
    ) {
      window.setTimeout(() => { void refreshFilesRef.current() }, 1200)
    }
  }

  // P1-3 排队回执: 服务端确认入队后才提示位次(不做前端预判)。
  // 回执不进入时间线(无执行内容),乐观回显保留到派发时按内容去重;
  // 复位发送中标记与流式状态,避免后续事件被误判为本轮发送。
  if (ev.type === 'queued') {
    if (queuedToastEnabled) {
      toast.success(describeQueuedEvent(ev.data as QueuedEventPayload))
    }
    isSendMessageRef.current = false
    setStreaming(false)
    return
  }

  // wait 事件 → 等待用户输入
  if (ev.type === 'wait') {
    sessionStatusRef.current = 'waiting'
    setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
    setStreaming(false)
  }

  // done 事件时更新为 completed
  // 但waiting状态不覆盖: ask_user等待用户回复时,空流重连收到的DoneEvent
  // 仅表示SSE流关闭(后端WAITING分支yield DoneEvent),不代表会话真正完成。
  // 覆盖为completed会导致用户无法续接会话,且触发空流重连循环。
  if (ev.type === 'done') {
    // 同步ref: waiting状态不覆盖,其他状态更新为completed
    if (sessionStatusRef.current !== 'waiting') {
      sessionStatusRef.current = 'completed'
    }
    // S2终局通知: 页面不可见时浏览器通知/标题角标(waiting续接的流关闭不算终局)
    if (sessionStatusRef.current === 'completed') {
      notifySessionEnd('done', sessionTitleRef.current)
    }
    setSession((prev) => {
      if (!prev) return null
      if (prev.status === 'waiting') return prev
      return { ...prev, status: 'completed' }
    })
    // P1文件晚到兜底: done不再等待后台上传完成,延迟补拉文件列表呈现最终状态
    // (SYNCING→SYNCED的file事件仅实时流可见,补拉覆盖流已关闭的场景)
    scheduleDelayedFileRefresh()
  }

  // error 事件时也可以认为任务结束
  if (ev.type === 'error') {
    sessionStatusRef.current = 'completed'
    notifySessionEnd('error', sessionTitleRef.current)
    setSession((prev) => prev ? { ...prev, status: 'completed' } : null)
  }
}
