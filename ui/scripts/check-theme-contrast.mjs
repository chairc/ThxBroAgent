#!/usr/bin/env node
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
 * 主题对比度门禁（零依赖）
 *
 * 按 spec §3.8 的 24 项门禁校验每套主题的浅色与深色变量块：
 * 文字类 ≥4.5:1，图形类 ≥3:1；半透明 token 先合成到 `--background` 再计算。
 * 基线主题的既有偏差（默认主题必须与现状逐值一致）登记为豁免，见 spec §12。
 *
 * 用法：node scripts/check-theme-contrast.mjs
 */
import {
  composite,
  contrast,
  oklchToSrgb,
  parseOklch,
  readDefaultThemeId,
  readGlobalBlocks,
  readThemeIds,
} from './theme-css.mjs'

/** 门禁定义：前景、背景、门槛、适用模式、语义 */
const GATES = [
  ['foreground', 'background', 4.5, ['light', 'dark'], '正文'],
  ['muted-foreground', 'background', 4.5, ['light', 'dark'], '次要文字'],
  ['card-foreground', 'card', 4.5, ['light', 'dark'], '卡片正文'],
  ['primary-foreground', 'primary', 4.5, ['light', 'dark'], '主按钮文字'],
  ['secondary-foreground', 'secondary', 4.5, ['light', 'dark'], '次按钮文字'],
  ['accent-foreground', 'accent', 4.5, ['light', 'dark'], '悬停态文字'],
  ['destructive-foreground', 'destructive', 4.5, ['light', 'dark'], '危险按钮文字'],
  ['sidebar-foreground', 'sidebar', 4.5, ['light', 'dark'], '侧栏文字'],
  ['sidebar-accent-foreground', 'sidebar-accent', 4.5, ['light', 'dark'], '侧栏选中文字'],
  ['success-foreground', 'success-surface', 4.5, ['light', 'dark'], '软徽标: 成功文字'],
  ['warning-foreground', 'warning-surface', 4.5, ['light', 'dark'], '软徽标: 警告文字'],
  ['info-foreground', 'info-surface', 4.5, ['light', 'dark'], '软徽标: 信息文字'],
  ['success-foreground', 'background', 4.5, ['light', 'dark'], '成功文字落在页面底色'],
  ['warning-foreground', 'background', 4.5, ['light', 'dark'], '警告文字落在页面底色'],
  ['info-foreground', 'background', 4.5, ['light', 'dark'], '信息文字落在页面底色'],
  ['background', 'success-foreground', 4.5, ['light'], '实心徽标(浅色): 文字 on 成功实心底'],
  ['background', 'warning-foreground', 4.5, ['light'], '实心徽标(浅色): 文字 on 警告实心底'],
  ['background', 'info-foreground', 4.5, ['light'], '实心徽标(浅色): 文字 on 信息实心底'],
  ['background', 'success', 4.5, ['dark'], '实心徽标(深色): 文字 on 成功实心底'],
  ['background', 'warning', 4.5, ['dark'], '实心徽标(深色): 文字 on 警告实心底'],
  ['background', 'info', 4.5, ['dark'], '实心徽标(深色): 文字 on 信息实心底'],
  ['destructive', 'background', 3.0, ['light', 'dark'], '危险图形'],
  ['primary', 'background', 3.0, ['light', 'dark'], '主色图形'],
  ['ring', 'background', 3.0, ['light', 'dark'], '焦点环'],
]

const blocks = readGlobalBlocks()
const themeIds = readThemeIds()
const defaultThemeId = readDefaultThemeId()

/** 基线主题的既有偏差豁免（默认主题必须与现状逐值一致，不得顺手修改） */
const BASELINE_EXEMPT = new Set([
  `${defaultThemeId}|light|ring|background`,
  `${defaultThemeId}|dark|destructive-foreground|destructive`,
])

/**
 * 取指定主题与模式的变量表
 *
 * Args:
 *   theme: 主题 id
 *   mode: `light` 或 `dark`
 *
 * Returns:
 *   变量名到值的映射
 */
function tokensOf(theme, mode) {
  if (theme === defaultThemeId) {
    const block = blocks.find((item) => item.selector === (mode === 'light' ? ':root' : '.dark'))
    return block?.props ?? {}
  }
  const block = blocks.find((item) => {
    const selectors = item.selector.split(',').map((part) => part.trim())
    return mode === 'light'
      ? selectors.includes(`[data-theme="${theme}"]`)
      : selectors.includes(`[data-theme="${theme}"].dark`)
  })
  return block?.props ?? {}
}

/**
 * 解析 token 为 sRGB 与不透明度
 *
 * Args:
 *   tokens: 变量表
 *   name: token 名（不含 `--`）
 *
 * Returns:
 *   `{ rgb, alpha }`
 */
function resolveToken(tokens, name) {
  const value = tokens[`--${name}`]
  const parsed = value ? parseOklch(value) : null
  if (!parsed) throw new Error(`token --${name} 缺失或不可解析: ${value}`)
  return { rgb: oklchToSrgb(parsed.l, parsed.c, parsed.h), alpha: parsed.alpha }
}

const failures = []
const exemptions = []
let checked = 0

for (const theme of themeIds) {
  for (const mode of ['light', 'dark']) {
    const tokens = tokensOf(theme, mode)
    if (Object.keys(tokens).length === 0) {
      failures.push(`${theme}/${mode}: 缺少变量块`)
      continue
    }
    const pageBackground = resolveToken(tokens, 'background').rgb

    for (const [fgName, bgName, need, modes, label] of GATES) {
      if (!modes.includes(mode)) continue
      checked += 1
      const bg = resolveToken(tokens, bgName)
      const bgRgb = bg.alpha < 1 ? composite(bg.rgb, bg.alpha, pageBackground) : bg.rgb
      const fg = resolveToken(tokens, fgName)
      const fgRgb = fg.alpha < 1 ? composite(fg.rgb, fg.alpha, bgRgb) : fg.rgb
      const ratio = contrast(fgRgb, bgRgb)
      const key = `${theme}|${mode}|${fgName}|${bgName}`

      if (ratio >= need) continue
      if (BASELINE_EXEMPT.has(key)) {
        exemptions.push(`${theme}/${mode} ${fgName} on ${bgName} = ${ratio.toFixed(2)}:1（门槛 ${need}，基线豁免）`)
        continue
      }
      failures.push(`${theme}/${mode} ${fgName} on ${bgName} = ${ratio.toFixed(2)}:1 < ${need}（${label}）`)
    }
  }
}

for (const item of exemptions) console.log(`exempt: ${item}`)
if (failures.length > 0) {
  for (const item of failures) console.error(`error: ${item}`)
  console.error(`\n✗ 对比度门禁未通过（${failures.length} 项 / 共校验 ${checked} 项）`)
  process.exit(1)
}
console.log(`✓ 对比度门禁通过: ${checked} 项（${themeIds.length} 套主题 × 明暗），豁免 ${exemptions.length} 项`)
