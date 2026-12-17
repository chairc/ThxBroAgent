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
 * 主题 token 完整性门禁（零依赖）
 *
 * 校验：
 * - 每个非默认主题都有浅色与深色两组变量块，且键集合与 `:root` 完全一致；
 * - 变量值可解析（oklch / var / rem），无空值；
 * - 主题块位于 `.dark` 之后且不在任何 at-rule 内（不被层叠规则压制）；
 * - 默认主题块（若存在）仅用于色卡局部作用域：键为 `:root` 子集且取值与基线逐值一致；
 * - 首屏脚本白名单与注册表的非默认主题一致（`<html>` 永不写默认主题属性）；
 * - 桥接层（若存在）只允许覆盖 `--color-*`。
 *
 * 用法：node scripts/check-theme-tokens.mjs
 */
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  ROOT,
  parseOklch,
  parseTopLevelBlocks,
  readDefaultThemeId,
  readFirstPaintThemeIds,
  readGlobalBlocks,
  readThemeIds,
} from './theme-css.mjs'

const errors = []
const notes = []

const blocks = readGlobalBlocks()
const rootBlock = blocks.find((block) => block.selector === ':root')
const darkBlock = blocks.find((block) => block.selector === '.dark')

if (!rootBlock) errors.push('globals.css 缺少 :root 块')
if (!darkBlock) errors.push('globals.css 缺少 .dark 块')

const themeIds = readThemeIds()
const defaultThemeId = readDefaultThemeId()
const nonDefaultIds = themeIds.filter((id) => id !== defaultThemeId)

/** 变量值是否可解析：var 引用、rem 长度、oklch 颜色或字体栈 */
function isParsable(value) {
  if (!value) return false
  if (value.startsWith('var(')) return true
  if (/^[\d.]+rem$/.test(value)) return true
  if (parseOklch(value)) return true
  return /^[\w\s"',.-]+$/.test(value)
}

/** 选择器列表中是否包含指定主题的属性选择器 */
function selectorsOf(block) {
  return block.selector.split(',').map((part) => part.trim())
}

if (rootBlock && darkBlock) {
  const rootKeys = Object.keys(rootBlock.props).sort()
  const darkKeys = Object.keys(darkBlock.props).sort()

  for (const [name, value] of Object.entries(rootBlock.props)) {
    if (!isParsable(value)) errors.push(`:root ${name} 的值不可解析: ${value}`)
  }
  for (const [name, value] of Object.entries(darkBlock.props)) {
    if (!isParsable(value)) errors.push(`.dark ${name} 的值不可解析: ${value}`)
  }
  const darkMissing = rootKeys.filter((key) => !darkKeys.includes(key))
  if (darkMissing.length > 0) {
    notes.push(`.dark 未定义（沿用 :root）: ${darkMissing.join(', ')}`)
  }

  // 默认主题块只允许用于色卡局部作用域（<html> 永不写 data-theme=默认主题，由首屏脚本白名单保证）：
  // 键必须是 :root 的子集，取值必须与基线（:root / .dark）逐值一致，避免与基线漂移
  const baseline = {
    浅色: rootBlock.props,
    深色: { ...rootBlock.props, ...darkBlock.props },
  }
  for (const [label, selector] of [
    ['浅色', `[data-theme="${defaultThemeId}"]`],
    ['深色', `[data-theme="${defaultThemeId}"].dark`],
  ]) {
    const block = blocks.find((item) => selectorsOf(item).includes(selector))
    if (!block) continue
    for (const [name, value] of Object.entries(block.props)) {
      if (!(name in rootBlock.props)) {
        errors.push(`默认主题${label}块存在未知 token: ${name}`)
        continue
      }
      if (value !== baseline[label][name]) {
        errors.push(`默认主题${label}块 ${name} = ${value} 与基线 ${baseline[label][name]} 不一致`)
      }
    }
    if (block.index < darkBlock.index) {
      errors.push(`默认主题${label}块必须位于 .dark 之后（当前顺序会被 .dark 覆盖）`)
    }
  }

  for (const id of nonDefaultIds) {
    const light = blocks.find((block) => {
      const sels = selectorsOf(block)
      return sels.includes(`[data-theme="${id}"]`) && !sels.some((sel) => sel.includes('.dark'))
    })
    const dark = blocks.find((block) => {
      const sels = selectorsOf(block)
      return sels.includes(`[data-theme="${id}"].dark`) && sels.includes(`.dark [data-theme="${id}"]`)
    })

    if (!light) errors.push(`主题 ${id} 缺少浅色变量块 [data-theme="${id}"]`)
    if (!dark) errors.push(`主题 ${id} 缺少深色变量块 [data-theme="${id}"].dark / .dark [data-theme="${id}"]`)

    for (const [label, block] of [['浅色', light], ['深色', dark]]) {
      if (!block) continue
      const keys = Object.keys(block.props).sort()
      const missing = rootKeys.filter((key) => !keys.includes(key))
      const extra = keys.filter((key) => !rootKeys.includes(key))
      if (missing.length > 0) errors.push(`主题 ${id} ${label}块缺少 token: ${missing.join(', ')}`)
      if (extra.length > 0) errors.push(`主题 ${id} ${label}块存在未知 token: ${extra.join(', ')}`)
      for (const [name, value] of Object.entries(block.props)) {
        if (!isParsable(value)) errors.push(`主题 ${id} ${label}块 ${name} 的值不可解析: ${value}`)
      }
      if (block.index < darkBlock.index) {
        errors.push(`主题 ${id} ${label}块必须位于 .dark 之后（当前顺序会被 .dark 覆盖）`)
      }
    }
  }

  const firstPaintIds = readFirstPaintThemeIds().sort()
  const expected = [...nonDefaultIds].sort()
  if (firstPaintIds.join(',') !== expected.join(',')) {
    errors.push(`首屏脚本白名单 [${firstPaintIds.join(', ')}] 与注册表非默认主题 [${expected.join(', ')}] 不一致`)
  }
}

const bridgePath = join(ROOT, 'src/app/theme-bridge.css')
if (existsSync(bridgePath)) {
  const bridgeBlocks = parseTopLevelBlocks(readFileSync(bridgePath, 'utf8'))
  for (const block of bridgeBlocks) {
    const sels = selectorsOf(block)
    if (sels.some((sel) => sel.includes(`[data-theme="${defaultThemeId}"]`))) {
      errors.push('桥接层不得覆盖默认主题')
    }
    for (const name of Object.keys(block.props)) {
      if (!name.startsWith('--color-')) {
        errors.push(`桥接层只允许覆盖 --color-*，发现 ${name}（${block.selector}）`)
      }
    }
  }
  notes.push(`桥接层生效中（${bridgeBlocks.length} 个块），语义 token 收敛完成后应删除`)
}

for (const note of notes) console.log(`note: ${note}`)
if (errors.length > 0) {
  for (const error of errors) console.error(`error: ${error}`)
  console.error(`\n✗ 主题 token 门禁未通过（${errors.length} 项）`)
  process.exit(1)
}
console.log(`✓ 主题 token 门禁通过: ${themeIds.length} 套主题（默认 ${defaultThemeId}）`)
