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
 * 设计 token 护栏测试
 *
 * 关闭态（默认主题 graphite）必须与改动前逐值一致：`:root` 与 `.dark` 的既有
 * token 值不允许被主题化改动；新增的状态色 token 必须在明暗两套中都有默认值。
 */

import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/** 改动前 `:root` 的 token 快照（P0 基线） */
const BASELINE_ROOT: Record<string, string> = {
  '--radius': '0.625rem',
  '--background': 'oklch(1 0 0)',
  '--foreground': 'oklch(0.145 0 0)',
  '--card': 'oklch(1 0 0)',
  '--card-foreground': 'oklch(0.145 0 0)',
  '--popover': 'oklch(1 0 0)',
  '--popover-foreground': 'oklch(0.145 0 0)',
  '--primary': 'oklch(0.205 0 0)',
  '--primary-foreground': 'oklch(0.985 0 0)',
  '--secondary': 'oklch(0.97 0 0)',
  '--secondary-foreground': 'oklch(0.205 0 0)',
  '--muted': 'oklch(0.97 0 0)',
  '--muted-foreground': 'oklch(0.556 0 0)',
  '--accent': 'oklch(0.97 0 0)',
  '--accent-foreground': 'oklch(0.205 0 0)',
  '--destructive': 'oklch(0.577 0.245 27.325)',
  '--border': 'oklch(0.922 0 0)',
  '--input': 'oklch(0.922 0 0)',
  '--ring': 'oklch(0.708 0 0)',
  '--chart-1': 'oklch(0.646 0.222 41.116)',
  '--chart-2': 'oklch(0.6 0.118 184.704)',
  '--chart-3': 'oklch(0.398 0.07 227.392)',
  '--chart-4': 'oklch(0.828 0.189 84.429)',
  '--chart-5': 'oklch(0.769 0.188 70.08)',
  '--sidebar': 'oklch(0.985 0 0)',
  '--sidebar-foreground': 'oklch(0.145 0 0)',
  '--sidebar-primary': 'oklch(0.205 0 0)',
  '--sidebar-primary-foreground': 'oklch(0.985 0 0)',
  '--sidebar-accent': 'oklch(0.97 0 0)',
  '--sidebar-accent-foreground': 'oklch(0.205 0 0)',
  '--sidebar-border': 'oklch(0.922 0 0)',
  '--sidebar-ring': 'oklch(0.708 0 0)',
}

/** 改动前 `.dark` 的 token 快照（P0 基线） */
const BASELINE_DARK: Record<string, string> = {
  '--background': 'oklch(0.145 0 0)',
  '--foreground': 'oklch(0.985 0 0)',
  '--card': 'oklch(0.205 0 0)',
  '--card-foreground': 'oklch(0.985 0 0)',
  '--popover': 'oklch(0.205 0 0)',
  '--popover-foreground': 'oklch(0.985 0 0)',
  '--primary': 'oklch(0.922 0 0)',
  '--primary-foreground': 'oklch(0.205 0 0)',
  '--secondary': 'oklch(0.269 0 0)',
  '--secondary-foreground': 'oklch(0.985 0 0)',
  '--muted': 'oklch(0.269 0 0)',
  '--muted-foreground': 'oklch(0.708 0 0)',
  '--accent': 'oklch(0.269 0 0)',
  '--accent-foreground': 'oklch(0.985 0 0)',
  '--destructive': 'oklch(0.704 0.191 22.216)',
  '--border': 'oklch(1 0 0 / 10%)',
  '--input': 'oklch(1 0 0 / 15%)',
  '--ring': 'oklch(0.556 0 0)',
  '--chart-1': 'oklch(0.488 0.243 264.376)',
  '--chart-2': 'oklch(0.696 0.17 162.48)',
  '--chart-3': 'oklch(0.769 0.188 70.08)',
  '--chart-4': 'oklch(0.627 0.265 303.9)',
  '--chart-5': 'oklch(0.645 0.246 16.439)',
  '--sidebar': 'oklch(0.205 0 0)',
  '--sidebar-foreground': 'oklch(0.985 0 0)',
  '--sidebar-primary': 'oklch(0.488 0.243 264.376)',
  '--sidebar-primary-foreground': 'oklch(0.985 0 0)',
  '--sidebar-accent': 'oklch(0.269 0 0)',
  '--sidebar-accent-foreground': 'oklch(0.985 0 0)',
  '--sidebar-border': 'oklch(1 0 0 / 10%)',
  '--sidebar-ring': 'oklch(0.556 0 0)',
}

/** 主题化新增的语义 token：必须在明暗两套中都有默认值，组件才不会无色 */
const NEW_TOKENS = [
  '--destructive-foreground',
  '--success',
  '--success-foreground',
  '--success-surface',
  '--success-border',
  '--warning',
  '--warning-foreground',
  '--warning-surface',
  '--warning-border',
  '--info',
  '--info-foreground',
  '--info-surface',
  '--info-border',
]

const css = readFileSync(resolve(process.cwd(), 'src/app/globals.css'), 'utf8')

/**
 * 读取指定选择器块内的自定义属性
 *
 * Args:
 *   selector: 块选择器（如 `:root`）
 *
 * Returns:
 *   变量名到原始值的映射
 */
function readBlock(selector: string): Record<string, string> {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const match = css.match(new RegExp(`^${escaped}\\s*\\{(.*?)^\\}`, 'ms'))
  if (!match) throw new Error(`globals.css 缺少 ${selector} 块`)
  const entries = [...match[1].matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)]
  return Object.fromEntries(entries.map(([, name, value]) => [name, value.trim()]))
}

describe('globals.css 设计 token', () => {
  const root = readBlock(':root')
  const dark = readBlock('.dark')

  it('既有 token 与基线逐值一致（默认主题零变化）', () => {
    for (const [name, value] of Object.entries(BASELINE_ROOT)) {
      expect(root[name], `:root ${name}`).toBe(value)
    }
    for (const [name, value] of Object.entries(BASELINE_DARK)) {
      expect(dark[name], `.dark ${name}`).toBe(value)
    }
  })

  it('新增状态色 token 在明暗两套中都有默认值', () => {
    for (const name of NEW_TOKENS) {
      expect(root[name], `:root ${name}`).toBeTruthy()
      expect(dark[name], `.dark ${name}`).toBeTruthy()
    }
  })

  it('新增 token 均已映射到 Tailwind 颜色变量', () => {
    for (const name of NEW_TOKENS) {
      expect(css).toContain(`--color-${name.slice(2)}: var(${name});`)
    }
  })
})
