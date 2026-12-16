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
 * 翻译纯函数
 *
 * - 插值: `{name}` 占位符按参数替换, 缺失参数保留占位符原文;
 * - 回退: 目标语言缺键 → en-US 源文案 → 键名本身(仅告警一次, 避免刷屏)。
 */
import { SOURCE_LOCALE, type SupportedLocale } from './config'
import { messages as sourceMessages } from './messages/en-US'
import { messages as chineseMessages } from './messages/zh-CN'
import type { MessageKey, MessageParams } from './types'

/** 已告警过的键(同一键只告警一次) */
const warnedKeys = new Set<string>()

/**
 * 插值渲染
 *
 * Args:
 *   template: 含 `{name}` 占位符的模板
 *   params: 占位符取值
 *
 * Returns:
 *   渲染后的文本; 未提供同名参数时保留占位符
 */
export function interpolate(template: string, params?: MessageParams): string {
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (match, name: string) => {
    const value = params[name]
    return value === undefined ? match : String(value)
  })
}

/** 按语言取字典 */
function dictionaryFor(locale: SupportedLocale): Record<string, string> {
  return locale === SOURCE_LOCALE ? sourceMessages : chineseMessages
}

/**
 * 翻译指定键
 *
 * Args:
 *   locale: 目标语言
 *   key: 消息键
 *   params: 插值参数
 *
 * Returns:
 *   译文; 缺键时回退英文源, 仍缺则返回键名
 */
export function translate(
  locale: SupportedLocale,
  key: MessageKey,
  params?: MessageParams,
): string {
  const template = dictionaryFor(locale)[key] ?? sourceMessages[key]
  if (template === undefined) {
    if (!warnedKeys.has(key)) {
      warnedKeys.add(key)
      console.warn(`[i18n] missing message: ${key}`)
    }
    return key
  }
  return interpolate(template, params)
}

/** 仅用于测试: 清空告警去重状态 */
export function resetTranslationWarnings(): void {
  warnedKeys.clear()
}
