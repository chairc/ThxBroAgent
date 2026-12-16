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
 * 会话本地发送队列
 *
 * 运行中点击发送时只入队, 等当前轮结束后自动按序发下一条(串行, 不打断当前轮)。
 * 队列只存内存, 页面刷新/切换会话即清空, 属于即时输入行为而非持久草稿。
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ChatParams } from '@/lib/api/types'
import { nextSendQueuePhase, moveQueueItem, type SendQueuePhase } from '@/lib/session/send-queue'

/** 本地作用域偏好(审批模式/工作空间), 与发送接口参数一致 */
export type SendQueueLocalPrefs = Pick<
  ChatParams,
  'local_approval_mode' | 'local_workspace_dirs'
>

/** 一条待发送消息 */
export type SendQueueItem = {
  id: string
  /** 归属会话: 跨会话残留项在派发时丢弃, 避免发错会话 */
  sessionId: string
  text: string
  attachmentIds: string[]
  localPrefs?: SendQueueLocalPrefs
  skillIds?: string[]
  /** 入队时选择的模型(随消息快照, 不受后续切换影响) */
  modelId?: string
}

/** 入队参数(不含内部字段) */
type EnqueueInput = Omit<SendQueueItem, 'id' | 'sessionId'>

type UseSessionSendQueueOptions = {
  /** 当前会话 ID: 切换会话时清空队列, 避免消息串到下个会话 */
  sessionId: string
  /** 会话是否繁忙(running/pending); 只认轮次状态, 不用流式标记(空流可能残留) */
  busy: boolean
  sendMessage: (
    message: string,
    attachmentIds: string[],
    localPrefs?: SendQueueLocalPrefs,
    skillIds?: string[],
    modelId?: string,
  ) => Promise<void>
}

let queueSeq = 0

function createQueueItemId(): string {
  queueSeq += 1
  return `queued-${Date.now()}-${queueSeq}`
}

/**
 * 派发后迟迟观测不到新一轮开始的兜底时长(毫秒)
 *
 * 发送被后端拒绝或状态推送延迟时, 会话状态不会立刻进入繁忙; 超时后放开阶段,
 * 让后续消息继续尝试, 避免整条队列卡死。
 */
const AWAITING_START_TIMEOUT_MS = 3000

/**
 * 订阅本地发送队列
 *
 * Args:
 *   options: 会话繁忙/流式状态与发送函数
 *
 * Returns:
 *   `items`: 待发送列表(按入队顺序); `enqueue`: 入队; `remove`: 删除一条;
 *   `move`: 拖拽调整顺序; `take`: 取出用于重新编辑(并从队列移除)
 */
export function useSessionSendQueue({
  sessionId,
  busy,
  sendMessage,
}: UseSessionSendQueueOptions): {
  items: SendQueueItem[]
  enqueue: (input: EnqueueInput) => void
  remove: (id: string) => void
  move: (from: number, to: number) => void
  take: (id: string) => SendQueueItem | null
} {
  const [items, setItems] = useState<SendQueueItem[]>([])
  // 兜底计时器到期后自增, 仅用于驱动 effect 重跑(不参与渲染展示)
  const [tick, setTick] = useState(0)
  const phaseRef = useRef<SendQueuePhase>('idle')
  const activeSessionRef = useRef(sessionId)

  // 切换会话: 清空队列并复位阶段, 避免上一条会话的排队消息串到新会话
  useEffect(() => {
    if (activeSessionRef.current === sessionId) return
    activeSessionRef.current = sessionId
    phaseRef.current = 'idle'
    setItems([])
  }, [sessionId])

  const enqueue = useCallback(
    (input: EnqueueInput) => {
      setItems((prev) => [...prev, { ...input, id: createQueueItemId(), sessionId }])
    },
    [sessionId],
  )

  /** 移除一条待发送消息 */
  const remove = useCallback((id: string) => {
    setItems((prev) => prev.filter((item) => item.id !== id))
  }, [])

  /** 拖拽调整顺序 */
  const move = useCallback((from: number, to: number) => {
    setItems((prev) => moveQueueItem(prev, from, to))
  }, [])

  /** 取出待重新编辑的消息(同时从队列移除); 不存在时返回 null */
  const take = useCallback(
    (id: string): SendQueueItem | null => {
      const target = items.find((item) => item.id === id) ?? null
      if (!target) return null
      setItems((prev) => prev.filter((item) => item.id !== id))
      return target
    },
    [items],
  )

  useEffect(() => {
    const busyNow = busy
    const phase = nextSendQueuePhase({ phase: phaseRef.current, busy: busyNow })

    if (phase === 'awaiting-start') {
      phaseRef.current = phase
      if (busyNow) return
      const timer = setTimeout(() => {
        if (phaseRef.current !== 'awaiting-start') return
        phaseRef.current = 'idle'
        setTick((value) => value + 1)
      }, AWAITING_START_TIMEOUT_MS)
      return () => clearTimeout(timer)
    }

    phaseRef.current = phase
    if (phase !== 'idle' || busyNow || items.length === 0) return

    const next = items[0]
    setItems((prev) => prev.slice(1))
    // 切换会话瞬间 items 可能仍是上一个会话的, 直接丢弃而不是发到新会话
    if (next.sessionId !== sessionId) return
    phaseRef.current = 'awaiting-start'
    void Promise.resolve(
      sendMessage(next.text, next.attachmentIds, next.localPrefs, next.skillIds, next.modelId),
    ).catch(() => {
      // 发送失败由会话流内的错误展示承担, 不阻塞队列后续消息
    })
  }, [items, busy, sendMessage, tick, sessionId])

  return { items, enqueue, remove, move, take }
}
