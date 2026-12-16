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
 * 助理风格与人设(设置-个性化)前端取值
 *
 * 后端返回的 `tone` / `persona_preset` 未来可能新增取值: 未知值逐字段回落
 * 默认值(默认语气 + 不使用人设), 保证旧前端不因新枚举崩溃; 默认值即改动前
 * 的行为(服务端提示词零注入)。
 */
import type {
  AssistantPersonaPreset,
  AssistantStyleSettings,
  AssistantTone,
} from '@/lib/api/types'

/** 自定义人设文本上限(与后端 `PERSONA_TEXT_MAX` 一致) */
export const PERSONA_TEXT_MAX = 500

/** 语气档位(展示顺序即数组顺序) */
export const ASSISTANT_TONES: readonly AssistantTone[] = [
  'default',
  'concise',
  'professional',
  'warm',
  'humorous',
]

/** 人设预设(展示顺序即数组顺序) */
export const ASSISTANT_PERSONA_PRESETS: readonly AssistantPersonaPreset[] = [
  'none',
  'general',
  'engineer',
  'teacher',
  'buddy',
  'custom',
]

/** 默认风格: 默认语气 + 无人设(= 服务端零注入) */
export const DEFAULT_ASSISTANT_STYLE: AssistantStyleSettings = Object.freeze({
  tone: 'default',
  persona_preset: 'none',
  persona_text: '',
})

/** 判断是否为合法的语气档位 */
export function isAssistantTone(value: unknown): value is AssistantTone {
  return typeof value === 'string' && (ASSISTANT_TONES as readonly string[]).includes(value)
}

/** 判断是否为合法的人设预设 */
export function isAssistantPersonaPreset(value: unknown): value is AssistantPersonaPreset {
  return (
    typeof value === 'string' && (ASSISTANT_PERSONA_PRESETS as readonly string[]).includes(value)
  )
}

/**
 * 将接口返回值归一化为可编辑的风格设置
 *
 * Args:
 *   raw: 接口返回的原始对象(可能缺字段或含未知枚举)
 *
 * Returns:
 *   归一化后的设置; 非 custom 预设丢弃文本(与后端语义一致)
 */
export function normalizeAssistantStyle(raw: unknown): AssistantStyleSettings {
  const source = (raw ?? {}) as Record<string, unknown>
  const tone = isAssistantTone(source.tone) ? source.tone : DEFAULT_ASSISTANT_STYLE.tone
  const personaPreset = isAssistantPersonaPreset(source.persona_preset)
    ? source.persona_preset
    : DEFAULT_ASSISTANT_STYLE.persona_preset
  const personaText =
    personaPreset === 'custom' && typeof source.persona_text === 'string'
      ? source.persona_text.slice(0, PERSONA_TEXT_MAX)
      : ''
  const updatedAt = typeof source.updated_at === 'string' ? source.updated_at : null
  return {
    tone,
    persona_preset: personaPreset,
    persona_text: personaText,
    updated_at: updatedAt,
  }
}

/** 两份设置的可保存字段是否一致(用于脏态判断) */
export function isSameAssistantStyle(
  a: Pick<AssistantStyleSettings, 'tone' | 'persona_preset' | 'persona_text'>,
  b: Pick<AssistantStyleSettings, 'tone' | 'persona_preset' | 'persona_text'>
): boolean {
  return (
    a.tone === b.tone && a.persona_preset === b.persona_preset && a.persona_text === b.persona_text
  )
}
