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
import {
  isSessionActiveStatus,
  isSessionAdvancingStatus,
  isSessionRunningStatus,
  resolveActiveRoundIndex,
  resolveSessionDisplayTitle,
  shouldAutoFollowSession,
} from './session-detail-state'

describe('resolveSessionDisplayTitle', () => {
  it('详情标题为创建占位时用全局标题补位', () => {
    expect(resolveSessionDisplayTitle('新对话', '真实标题')).toBe('真实标题')
    expect(resolveSessionDisplayTitle('  ', '真实标题')).toBe('真实标题')
  })

  it('详情标题非占位时保持原值', () => {
    expect(resolveSessionDisplayTitle(' 真实标题 ', '全局标题')).toBe(' 真实标题 ')
  })

  it('全局标题缺失时回落到详情原值或空串', () => {
    expect(resolveSessionDisplayTitle('未命名会话')).toBe('未命名会话')
    expect(resolveSessionDisplayTitle(undefined, undefined)).toBe('')
  })
})

describe('会话状态判定', () => {
  it('活跃态只包含 running 与 waiting', () => {
    expect(isSessionActiveStatus('running')).toBe(true)
    expect(isSessionActiveStatus('waiting')).toBe(true)
    expect(isSessionActiveStatus('pending')).toBe(false)
    expect(isSessionActiveStatus(undefined)).toBe(false)
  })

  it('推进态包含 pending/running/waiting, 不包含 completed', () => {
    expect(isSessionAdvancingStatus('pending')).toBe(true)
    expect(isSessionAdvancingStatus('running')).toBe(true)
    expect(isSessionAdvancingStatus('waiting')).toBe(true)
    expect(isSessionAdvancingStatus('completed')).toBe(false)
  })

  it('未结束轮次只包含 running 与 pending', () => {
    expect(isSessionRunningStatus('running')).toBe(true)
    expect(isSessionRunningStatus('pending')).toBe(true)
    expect(isSessionRunningStatus('waiting')).toBe(false)
    expect(isSessionRunningStatus('completed')).toBe(false)
  })
})

describe('shouldAutoFollowSession', () => {
  it('流式接收中始终自动跟随', () => {
    expect(shouldAutoFollowSession(true, 'completed')).toBe(true)
  })

  it('非流式时仅在 running/pending 下自动跟随', () => {
    expect(shouldAutoFollowSession(false, 'running')).toBe(true)
    expect(shouldAutoFollowSession(false, 'pending')).toBe(true)
    expect(shouldAutoFollowSession(false, 'waiting')).toBe(false)
    expect(shouldAutoFollowSession(false, 'completed')).toBe(false)
  })
})

describe('resolveActiveRoundIndex', () => {
  it('执行中或待执行时指向最后一轮', () => {
    expect(resolveActiveRoundIndex('running', 3)).toBe(2)
    expect(resolveActiveRoundIndex('pending', 3)).toBe(2)
  })

  it('等待输入/已完成或无轮次时返回 -1', () => {
    expect(resolveActiveRoundIndex('waiting', 3)).toBe(-1)
    expect(resolveActiveRoundIndex('completed', 3)).toBe(-1)
    expect(resolveActiveRoundIndex('running', 0)).toBe(-1)
  })
})
