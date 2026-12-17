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
 * 硬编码样式门禁（零依赖）
 *
 * 扫描 src/ 下的源码，禁止业务代码直接写：
 * - Tailwind 调色板类（应改用语义色阶 / 角色 token）；
 * - 任意颜色值（`-[#hex]` / `-[rgb()]` / `-[hsl()]`）；
 * - 任意字号（`text-[Npx]` / `text-[Nrem]`，应使用 6 级字阶）；
 * - 任意圆角（`rounded-[...]`）。
 *
 * 例外必须登记在 ALLOWLIST 并写明理由；新增例外须同步 spec 偏差记录。
 *
 * 用法：node scripts/check-theme-palette.mjs
 */
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { ROOT } from './theme-css.mjs'

const SRC = join(ROOT, 'src')

/** 允许保留的例外：文件 + 匹配模式 + 理由 */
const ALLOWLIST = [
  {
    file: 'src/components/skills/skill-icon.tsx',
    pattern: /(?:bg|text)-(?:blue|emerald|amber|violet|rose)-\d{2,3}(?:\/\d{1,3})?/,
    reason: '技能图标底色按名称哈希轮换的装饰性配色（含无状态角色对应的 violet），语义化会丢失视觉区分度',
  },
  {
    file: 'src/components/preview/tool-preview-panel.tsx',
    pattern: /-\[(?:#1e1e1e|#2d2d2d)\]/,
    reason: '预览面板固定深色表面（模拟编辑器观感），刻意不随主题变化',
  },
  {
    file: 'src/app/page.tsx',
    pattern: /text-\[(?:26|34)px\]/,
    reason: '首页主视觉标题超出 6 级字阶，收敛到 text-2xl 会显著缩小首屏标题，待设计确认',
  },
  {
    file: 'src/components/ui/tooltip.tsx',
    pattern: /rounded-\[2px\]/,
    reason: 'Tooltip 箭头尖端的结构性圆角，非设计 token',
  },
  {
    file: 'src/components/ui/refreshable-content.tsx',
    pattern: /rounded-\[inherit\]/,
    reason: '继承父级圆角的结构性写法，非设计 token',
  },
  {
    file: 'src/components/ui/scroll-area.tsx',
    pattern: /rounded-\[inherit\]/,
    reason: '继承父级圆角的结构性写法，非设计 token',
  },
]

const RULES = [
  {
    // 注意：neutral 族已被语义色阶（--neutral-*）接管，@theme inline 覆盖了 Tailwind 默认同名变量，
    // 因此不再视为调色板硬编码；success / warning / info / destructive 同理已是语义族。
    name: '调色板类',
    regex: /\b(?:bg|text|border|ring|fill|stroke|from|via|to|shadow|outline|decoration|divide|accent|caret|placeholder)-(?:slate|gray|zinc|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-(?:50|\d{3})(?:\/\d{1,3})?\b/g,
  },
  { name: '任意颜色', regex: /-\[(?:#[0-9a-fA-F]{3,8}|rgba?\([^]]+\)|hsla?\([^]]+\))\]/g },
  { name: '任意字号', regex: /\btext-\[\d+(?:\.\d+)?(?:px|rem)\]/g },
  { name: '任意圆角', regex: /\brounded-\[[^\]]+\]/g },
]

/**
 * 递归收集源码文件
 *
 * Args:
 *   dir: 起始目录
 *
 * Returns:
 *   绝对路径数组
 */
function collect(dir) {
  const files = []
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) {
      files.push(...collect(full))
    } else if (/\.(?:ts|tsx|css)$/.test(entry)) {
      files.push(full)
    }
  }
  return files
}

const violations = []
const allowed = []
const counts = Object.fromEntries(RULES.map((rule) => [rule.name, 0]))

for (const full of collect(SRC)) {
  const file = relative(ROOT, full).replaceAll('\\', '/')
  const lines = readFileSync(full, 'utf8').split('\n')
  lines.forEach((line, index) => {
    for (const rule of RULES) {
      for (const match of line.matchAll(rule.regex)) {
        counts[rule.name] += 1
        const exception = ALLOWLIST.find(
          (item) => item.file === file && item.pattern.test(match[0]),
        )
        const record = `${file}:${index + 1} ${rule.name} ${match[0]}`
        if (exception) {
          allowed.push(`${record}（${exception.reason}）`)
        } else {
          violations.push(record)
        }
      }
    }
  })
}

console.log(`扫描结果: ${Object.entries(counts).map(([name, total]) => `${name} ${total}`).join('，')}`)
for (const item of allowed) console.log(`allow: ${item}`)
if (violations.length > 0) {
  for (const item of violations) console.error(`error: ${item}`)
  console.error(`\n✗ 硬编码样式门禁未通过（${violations.length} 项）`)
  process.exit(1)
}
console.log(`✓ 硬编码样式门禁通过（白名单 ${allowed.length} 项）`)
