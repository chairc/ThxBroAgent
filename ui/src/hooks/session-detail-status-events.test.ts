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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { SetStateAction } from 'react'
import type { SessionDetail, SSEEventData } from '@/lib/api/types'
import { handleSessionStatusEvent, type SessionStatusEventContext } from './session-detail-status-events'

const notifyMock = vi.hoisted(() => vi.fn())
const toastMock = vi.hoisted(() => ({ success: vi.fn() }))

vi.mock('@/lib/ui/web-notify', () => ({ notifySessionEnd: notifyMock }))
vi.mock('sonner', () => ({ toast: toastMock }))

/** 构造测试用会话详情 */
function makeSession(overrides: Partial<SessionDetail> = {}): SessionDetail {
  return {
    session_id: 's1',
    title: '会话标题',
    latest_message: '',
    latest_message_at: '',
    status: 'running',
    unread_message_count: 0,
    ...overrides,
  }
}

/** 构造状态类事件处理上下文与可断言的引用 */
function createContext(overrides: Partial<SessionStatusEventContext> = {}) {
  const sessionStatusRef = { current: null as string | null }
  const sessionTitleRef = { current: undefined as string | undefined }
  const isSendMessageRef = { current: false }
  const setSession = vi.fn<(action: SetStateAction<SessionDetail | null>) => void>()
  const setStreaming = vi.fn<(action: SetStateAction<boolean>) => void>()
  const refreshFilesRef = { current: vi.fn<() => Promise<void>>(() => Promise.resolve()) }
  const scheduleDelayedFileRefresh = vi.fn()
  const ctx: SessionStatusEventContext = {
    sessionStatusRef,
    sessionTitleRef,
    isSendMessageRef,
    setSession,
    setStreaming,
    refreshFilesRef,
    scheduleDelayedFileRefresh,
    queuedToastEnabled: false,
    ...overrides,
  }
  return {
    ctx,
    sessionStatusRef,
    sessionTitleRef,
    isSendMessageRef,
    setSession,
    setStreaming,
    refreshFilesRef,
    scheduleDelayedFileRefresh,
  }
}

/** 取出最后一次 setSession 更新并应用到给定状态 */
function applyLastSessionUpdate(
  setSession: ReturnType<typeof createContext>['setSession'],
  prev: SessionDetail | null
): SessionDetail | null {
  const action = setSession.mock.calls[setSession.mock.calls.length - 1][0]
  return typeof action === 'function' ? action(prev) : action
}

beforeEach(() => {
  notifyMock.mockClear()
  toastMock.success.mockClear()
})

afterEach(() => {
  vi.useRealTimers()
})

describe('handleSessionStatusEvent', () => {
  it('step running 同步状态与 ref，不关闭流式标记', () => {
    const { ctx, sessionStatusRef, setSession, setStreaming } = createContext()

    handleSessionStatusEvent(
      { type: 'step', data: { id: 'st1', status: 'running', description: '' } },
      ctx
    )

    expect(sessionStatusRef.current).toBe('running')
    expect(applyLastSessionUpdate(setSession, makeSession({ status: 'pending' }))?.status).toBe(
      'running'
    )
    expect(setStreaming).not.toHaveBeenCalled()
  })

  it('step waiting 切换 waiting 并关闭流式标记', () => {
    const { ctx, sessionStatusRef, setSession, setStreaming } = createContext()

    handleSessionStatusEvent(
      { type: 'step', data: { status: 'waiting' } } as unknown as SSEEventData,
      ctx
    )

    expect(sessionStatusRef.current).toBe('waiting')
    expect(applyLastSessionUpdate(setSession, makeSession({ status: 'running' }))?.status).toBe(
      'waiting'
    )
    expect(setStreaming).toHaveBeenCalledWith(false)
  })

  it('message_ask_user calling 切换 waiting 并关闭流式标记', () => {
    const { ctx, sessionStatusRef, setSession, setStreaming } = createContext()

    handleSessionStatusEvent(
      {
        type: 'tool',
        data: {
          name: 'message_ask_user',
          function: 'message_ask_user',
          args: {},
          status: 'calling',
        },
      },
      ctx
    )

    expect(sessionStatusRef.current).toBe('waiting')
    expect(applyLastSessionUpdate(setSession, makeSession({ status: 'running' }))?.status).toBe(
      'waiting'
    )
    expect(setStreaming).toHaveBeenCalledWith(false)
  })

  it('local_upload_file 交付成功后 1200ms 补拉文件列表', () => {
    vi.useFakeTimers()
    const { ctx, refreshFilesRef } = createContext()

    handleSessionStatusEvent(
      {
        type: 'tool',
        data: {
          name: 'local_upload_file',
          function: 'local_upload_file',
          args: {},
          status: 'called',
          success: true,
        },
      },
      ctx
    )

    expect(refreshFilesRef.current).not.toHaveBeenCalled()
    vi.advanceTimersByTime(1200)
    expect(refreshFilesRef.current).toHaveBeenCalledTimes(1)
  })

  it('local_upload_file 失败或非 called 状态时不补拉', () => {
    vi.useFakeTimers()
    const { ctx, refreshFilesRef } = createContext()

    handleSessionStatusEvent(
      {
        type: 'tool',
        data: {
          name: 'local_upload_file',
          function: 'local_upload_file',
          args: {},
          status: 'called',
          success: false,
        },
      },
      ctx
    )
    handleSessionStatusEvent(
      {
        type: 'tool',
        data: {
          name: 'local_upload_file',
          function: 'local_upload_file',
          args: {},
          status: 'calling',
        },
      },
      ctx
    )

    vi.advanceTimersByTime(5000)
    expect(refreshFilesRef.current).not.toHaveBeenCalled()
  })

  it('queued 回执按开关提示并复位发送中与流式标记', () => {
    const { ctx, isSendMessageRef, setStreaming } = createContext({ queuedToastEnabled: true })
    isSendMessageRef.current = true

    handleSessionStatusEvent(
      { type: 'queued', data: { queue_id: 'q1', status: 'queued', position: 2 } },
      ctx
    )

    expect(toastMock.success).toHaveBeenCalledTimes(1)
    expect(isSendMessageRef.current).toBe(false)
    expect(setStreaming).toHaveBeenCalledWith(false)
  })

  it('queued 回执在开关关闭时不提示但仍复位状态', () => {
    const { ctx, isSendMessageRef, setStreaming } = createContext({ queuedToastEnabled: false })
    isSendMessageRef.current = true

    handleSessionStatusEvent(
      { type: 'queued', data: { queue_id: 'q1', status: 'queued' } },
      ctx
    )

    expect(toastMock.success).not.toHaveBeenCalled()
    expect(isSendMessageRef.current).toBe(false)
    expect(setStreaming).toHaveBeenCalledWith(false)
  })

  it('wait 事件切换 waiting 并关闭流式标记', () => {
    const { ctx, sessionStatusRef, setSession, setStreaming } = createContext()

    handleSessionStatusEvent({ type: 'wait', data: {} }, ctx)

    expect(sessionStatusRef.current).toBe('waiting')
    expect(applyLastSessionUpdate(setSession, makeSession({ status: 'running' }))?.status).toBe(
      'waiting'
    )
    expect(setStreaming).toHaveBeenCalledWith(false)
  })

  it('done 事件标记 completed、通知终局并安排延迟补拉文件', () => {
    const { ctx, sessionStatusRef, sessionTitleRef, setSession, scheduleDelayedFileRefresh } =
      createContext()
    sessionStatusRef.current = 'running'
    sessionTitleRef.current = '标题A'

    handleSessionStatusEvent({ type: 'done', data: {} }, ctx)

    expect(sessionStatusRef.current).toBe('completed')
    expect(notifyMock).toHaveBeenCalledWith('done', '标题A')
    expect(applyLastSessionUpdate(setSession, makeSession({ status: 'running' }))?.status).toBe(
      'completed'
    )
    expect(scheduleDelayedFileRefresh).toHaveBeenCalledTimes(1)
  })

  it('waiting 状态收到 done 不覆盖状态也不通知', () => {
    const { ctx, sessionStatusRef, setSession, scheduleDelayedFileRefresh } = createContext()
    sessionStatusRef.current = 'waiting'

    handleSessionStatusEvent({ type: 'done', data: {} }, ctx)

    expect(sessionStatusRef.current).toBe('waiting')
    expect(notifyMock).not.toHaveBeenCalled()
    const prev = makeSession({ status: 'waiting' })
    expect(applyLastSessionUpdate(setSession, prev)).toBe(prev)
    expect(scheduleDelayedFileRefresh).toHaveBeenCalledTimes(1)
  })

  it('session 尚未加载时 done 的 setSession 返回 null', () => {
    const { ctx, sessionStatusRef, setSession } = createContext()
    sessionStatusRef.current = 'running'

    handleSessionStatusEvent({ type: 'done', data: {} }, ctx)

    expect(applyLastSessionUpdate(setSession, null)).toBeNull()
  })

  it('error 事件标记 completed 并发送失败通知', () => {
    const { ctx, sessionStatusRef, sessionTitleRef, setSession } = createContext()
    sessionStatusRef.current = 'running'
    sessionTitleRef.current = '标题B'

    handleSessionStatusEvent({ type: 'error', data: { error: 'boom' } }, ctx)

    expect(sessionStatusRef.current).toBe('completed')
    expect(notifyMock).toHaveBeenCalledWith('error', '标题B')
    expect(applyLastSessionUpdate(setSession, makeSession({ status: 'running' }))?.status).toBe(
      'completed'
    )
  })

  it('非状态类事件不触发状态副作用', () => {
    const { ctx, sessionStatusRef, setSession, setStreaming, scheduleDelayedFileRefresh } =
      createContext()

    handleSessionStatusEvent({ type: 'title', data: { title: '新标题' } }, ctx)
    handleSessionStatusEvent({ type: 'message', data: { role: 'user', message: 'hi' } }, ctx)
    handleSessionStatusEvent(
      {
        type: 'file',
        data: {
          file: {
            id: 'f1',
            filename: 'a.txt',
            filepath: '/a.txt',
            key: 'k1',
            extension: 'txt',
            content_type: 'text/plain',
            size: 1,
          },
          status: 'synced',
        },
      },
      ctx
    )

    expect(sessionStatusRef.current).toBeNull()
    expect(setSession).not.toHaveBeenCalled()
    expect(setStreaming).not.toHaveBeenCalled()
    expect(scheduleDelayedFileRefresh).not.toHaveBeenCalled()
  })
})
