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
 * 语言相关的格式化(统一走 Intl)
 *
 * 说明: 时长/相对时间/日期标签按既有展示口径由字典模板渲染
 * (见 `lib/session-events.ts`、`lib/utils.ts`), 以保证关闭态输出与改造前逐字节一致,
 * 因此本模块只保留与文案无关的数字格式化。
 */
import type { SupportedLocale } from './config'

/**
 * 按语言格式化数字
 *
 * Args:
 *   value: 数值
 *   locale: 目标语言
 *   options: 覆盖 Intl.NumberFormat 选项(如百分比、小数位、紧凑记法)
 *
 * Returns:
 *   本地化数字文本
 */
export function formatNumber(
  value: number,
  locale: SupportedLocale,
  options?: Intl.NumberFormatOptions,
): string {
  return new Intl.NumberFormat(locale, options).format(value)
}
