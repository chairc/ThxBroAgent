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

import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  CHAT_FLOW_PREFS_STORAGE_KEY,
  DEFAULT_CHAT_FLOW_PREFS,
  getChatFlowPrefs,
  normalizeChatFlowPrefs,
  setChatFlowPrefs,
  subscribeChatFlowPrefs,
} from './chat-flow-prefs'

/** 每个用例前清空存储并把快照复位到默认值 */
function resetPrefs() {
  window.localStorage.clear()
  setChatFlowPrefs(DEFAULT_CHAT_FLOW_PREFS)
}

describe('chat-flow-prefs', () => {
  beforeEach(() => {
    resetPrefs()
  })

  it('默认偏好与改动前行为一致', () => {
    expect(DEFAULT_CHAT_FLOW_PREFS).toEqual({
      autoOpenMachinePanel: true,
      sendMode: 'queue',
      processDisplay: 'compact',
    })
    expect(getChatFlowPrefs()).toEqual(DEFAULT_CHAT_FLOW_PREFS)
  })

  it('非法字段逐项回落默认值, 合法字段保留', () => {
    expect(
      normalizeChatFlowPrefs({
        autoOpenMachinePanel: 'yes',
        sendMode: 'immediate',
        processDisplay: 'detailed',
      }),
    ).toEqual({
      autoOpenMachinePanel: true,
      sendMode: 'immediate',
      processDisplay: 'detailed',
    })

    expect(normalizeChatFlowPrefs({ sendMode: 'interrupt', processDisplay: null })).toEqual(
      DEFAULT_CHAT_FLOW_PREFS,
    )
    expect(normalizeChatFlowPrefs(null)).toEqual(DEFAULT_CHAT_FLOW_PREFS)
    expect(normalizeChatFlowPrefs('broken')).toEqual(DEFAULT_CHAT_FLOW_PREFS)
  })

  it('更新后快照变化, 只把非默认项写入存储', () => {
    setChatFlowPrefs({ sendMode: 'immediate' })

    expect(getChatFlowPrefs().sendMode).toBe('immediate')
    expect(JSON.parse(window.localStorage.getItem(CHAT_FLOW_PREFS_STORAGE_KEY) ?? '{}')).toEqual({
      sendMode: 'immediate',
    })

    // 改回默认值后存储里不再保留该项
    setChatFlowPrefs({ sendMode: 'queue' })
    expect(JSON.parse(window.localStorage.getItem(CHAT_FLOW_PREFS_STORAGE_KEY) ?? '{}')).toEqual({})
  })

  it('相同值不触发订阅回调', () => {
    const listener = vi.fn()
    const unsubscribe = subscribeChatFlowPrefs(listener)

    setChatFlowPrefs({ sendMode: 'queue' })
    expect(listener).not.toHaveBeenCalled()

    setChatFlowPrefs({ sendMode: 'immediate' })
    expect(listener).toHaveBeenCalledTimes(1)

    unsubscribe()
    setChatFlowPrefs({ sendMode: 'queue' })
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it('首次订阅时读取存储并通知变化', async () => {
    vi.resetModules()
    window.localStorage.setItem(
      CHAT_FLOW_PREFS_STORAGE_KEY,
      JSON.stringify({ sendMode: 'immediate' }),
    )
    const mod = await import('./chat-flow-prefs')
    const listener = vi.fn()

    const unsubscribe = mod.subscribeChatFlowPrefs(listener)

    expect(mod.getChatFlowPrefs().sendMode).toBe('immediate')
    expect(listener).toHaveBeenCalledTimes(1)
    unsubscribe()
  })

  it('存储损坏时回落默认且不抛错', async () => {
    vi.resetModules()
    window.localStorage.setItem(CHAT_FLOW_PREFS_STORAGE_KEY, '{not-json')
    const mod = await import('./chat-flow-prefs')
    const listener = vi.fn()

    const unsubscribe = mod.subscribeChatFlowPrefs(listener)

    expect(mod.getChatFlowPrefs()).toEqual(mod.DEFAULT_CHAT_FLOW_PREFS)
    expect(listener).not.toHaveBeenCalled()
    unsubscribe()
  })

  it('跨标签页 storage 事件同步到本页快照', () => {
    const listener = vi.fn()
    const unsubscribe = subscribeChatFlowPrefs(listener)
    window.localStorage.setItem(
      CHAT_FLOW_PREFS_STORAGE_KEY,
      JSON.stringify({ processDisplay: 'detailed' }),
    )

    window.dispatchEvent(
      new StorageEvent('storage', {
        key: CHAT_FLOW_PREFS_STORAGE_KEY,
        newValue: JSON.stringify({ processDisplay: 'detailed' }),
      }),
    )

    expect(getChatFlowPrefs().processDisplay).toBe('detailed')
    expect(listener).toHaveBeenCalledTimes(1)
    unsubscribe()
  })
})
