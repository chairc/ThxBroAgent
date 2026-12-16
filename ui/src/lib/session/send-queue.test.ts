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

import { describe, expect, it } from 'vitest'
import { moveQueueItem, nextSendQueuePhase } from './send-queue'

describe('nextSendQueuePhase', () => {
  it('空闲态保持空闲, 便于派发下一条', () => {
    expect(nextSendQueuePhase({ phase: 'idle', busy: false })).toBe('idle')
    expect(nextSendQueuePhase({ phase: 'idle', busy: true })).toBe('idle')
  })

  it('已派发且观测到繁忙后进入执行中', () => {
    expect(nextSendQueuePhase({ phase: 'awaiting-start', busy: true })).toBe('running')
  })

  it('已派发但尚未观测到繁忙时保持等待(由调用方超时兜底)', () => {
    expect(nextSendQueuePhase({ phase: 'awaiting-start', busy: false })).toBe('awaiting-start')
  })

  it('执行中的一轮结束后回到空闲, 才允许发下一条', () => {
    expect(nextSendQueuePhase({ phase: 'running', busy: true })).toBe('running')
    expect(nextSendQueuePhase({ phase: 'running', busy: false })).toBe('idle')
  })
})

describe('moveQueueItem', () => {
  const items = ['a', 'b', 'c']

  it('把一条移动到新位置, 其余顺序保持不变', () => {
    expect(moveQueueItem(items, 0, 2)).toEqual(['b', 'c', 'a'])
    expect(moveQueueItem(items, 2, 0)).toEqual(['c', 'a', 'b'])
    expect(moveQueueItem(items, 0, 1)).toEqual(['b', 'a', 'c'])
  })

  it('位置未变或下标非法时原样返回, 不产生新数组', () => {
    expect(moveQueueItem(items, 1, 1)).toBe(items)
    expect(moveQueueItem(items, -1, 0)).toBe(items)
    expect(moveQueueItem(items, 0, 3)).toBe(items)
  })
})
