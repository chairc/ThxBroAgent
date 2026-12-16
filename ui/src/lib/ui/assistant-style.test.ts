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
  DEFAULT_ASSISTANT_STYLE,
  PERSONA_TEXT_MAX,
  isSameAssistantStyle,
  normalizeAssistantStyle,
} from './assistant-style'

describe('assistant-style 归一化', () => {
  it('缺字段或非对象时回落默认值', () => {
    expect(normalizeAssistantStyle(null)).toMatchObject(DEFAULT_ASSISTANT_STYLE)
    expect(normalizeAssistantStyle(undefined)).toMatchObject(DEFAULT_ASSISTANT_STYLE)
    expect(normalizeAssistantStyle('oops')).toMatchObject(DEFAULT_ASSISTANT_STYLE)
  })

  it('未知语气与人设回落默认, 不整对象丢弃', () => {
    const style = normalizeAssistantStyle({
      tone: 'shouty',
      persona_preset: 'pirate',
      persona_text: 'ignored',
    })

    expect(style.tone).toBe('default')
    expect(style.persona_preset).toBe('none')
    expect(style.persona_text).toBe('')
  })

  it('仅自定义人设保留文本并截断到上限', () => {
    const preset = normalizeAssistantStyle({
      tone: 'warm',
      persona_preset: 'engineer',
      persona_text: 'drop me',
    })
    expect(preset.persona_text).toBe('')

    const custom = normalizeAssistantStyle({
      persona_preset: 'custom',
      persona_text: 'a'.repeat(PERSONA_TEXT_MAX + 20),
    })
    expect(custom.persona_text).toHaveLength(PERSONA_TEXT_MAX)
  })

  it('保留后端返回的更新时间', () => {
    const style = normalizeAssistantStyle({ updated_at: '2026-12-10T10:00:00' })
    expect(style.updated_at).toBe('2026-12-10T10:00:00')
  })

  it('脏态比较只看可保存字段', () => {
    const withTimestamp = { ...DEFAULT_ASSISTANT_STYLE, updated_at: 'x' }
    expect(isSameAssistantStyle(DEFAULT_ASSISTANT_STYLE, withTimestamp)).toBe(true)
    expect(
      isSameAssistantStyle(DEFAULT_ASSISTANT_STYLE, { ...DEFAULT_ASSISTANT_STYLE, tone: 'concise' }),
    ).toBe(false)
  })
})
