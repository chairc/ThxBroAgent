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

import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useSessionSendQueue } from './use-session-send-queue'

type Props = { sessionId: string; busy: boolean }

/** 渲染队列 hook(发送函数用可断言的桩) */
function setup(initial: Props, sendMessage = vi.fn().mockResolvedValue(undefined)) {
  const view = renderHook(
    ({ sessionId, busy }: Props) => useSessionSendQueue({ sessionId, busy, sendMessage }),
    { initialProps: initial },
  )
  return { ...view, sendMessage }
}

describe('useSessionSendQueue', () => {
  it('运行中入队不发送, 当前轮结束后自动发出队首', async () => {
    const { result, rerender, sendMessage } = setup({ sessionId: 's1', busy: true })

    act(() => {
      result.current.enqueue({ text: '第一条', attachmentIds: [] })
    })
    expect(result.current.items).toHaveLength(1)
    expect(sendMessage).not.toHaveBeenCalled()

    rerender({ sessionId: 's1', busy: false })

    await waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(1))
    expect(sendMessage).toHaveBeenCalledWith('第一条', [], undefined, undefined, undefined)
    expect(result.current.items).toHaveLength(0)
  })

  it('入队的模型选择随消息快照一起发送', async () => {
    const { result, rerender, sendMessage } = setup({ sessionId: 's1', busy: true })

    act(() => {
      result.current.enqueue({ text: '带模型', attachmentIds: [], modelId: 'm1' })
    })

    rerender({ sessionId: 's1', busy: false })

    await waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(1))
    expect(sendMessage).toHaveBeenCalledWith('带模型', [], undefined, undefined, 'm1')
  })

  it('多条按顺序逐条发送: 每轮结束后才发下一条', async () => {
    const { result, rerender, sendMessage } = setup({ sessionId: 's1', busy: true })

    act(() => {
      result.current.enqueue({ text: '第一条', attachmentIds: [] })
      result.current.enqueue({ text: '第二条', attachmentIds: [] })
    })

    rerender({ sessionId: 's1', busy: false })
    await waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(1))
    expect(sendMessage.mock.calls[0][0]).toBe('第一条')

    // 新一轮开始: 不应继续发送
    rerender({ sessionId: 's1', busy: true })
    await act(async () => {})
    expect(sendMessage).toHaveBeenCalledTimes(1)

    // 该轮结束: 发第二条
    rerender({ sessionId: 's1', busy: false })
    await waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(2))
    expect(sendMessage.mock.calls[1][0]).toBe('第二条')
    expect(result.current.items).toHaveLength(0)
  })

  it('切换会话清空队列, 不把消息带到下个会话', async () => {
    const { result, rerender, sendMessage } = setup({ sessionId: 's1', busy: true })

    act(() => {
      result.current.enqueue({ text: '旧会话消息', attachmentIds: [] })
    })
    expect(result.current.items).toHaveLength(1)

    rerender({ sessionId: 's2', busy: false })

    await waitFor(() => expect(result.current.items).toHaveLength(0))
    expect(sendMessage).not.toHaveBeenCalled()
  })

  it('删除与重新编辑取出都会从队列移除', async () => {
    const { result } = setup({ sessionId: 's1', busy: true })

    act(() => {
      result.current.enqueue({ text: 'A', attachmentIds: [] })
      result.current.enqueue({ text: 'B', attachmentIds: [] })
    })

    act(() => {
      result.current.remove(result.current.items[0].id)
    })
    expect(result.current.items.map((item) => item.text)).toEqual(['B'])

    let taken: string | null = null
    act(() => {
      taken = result.current.take(result.current.items[0].id)?.text ?? null
    })
    expect(taken).toBe('B')
    expect(result.current.items).toHaveLength(0)
  })
})
