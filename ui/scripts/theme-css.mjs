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
 * 主题 CSS 解析与色彩计算（零依赖）
 *
 * 供 check-theme-tokens.mjs 与 check-theme-contrast.mjs 共用：
 * - 解析 globals.css 顶层规则块（选择器 + 自定义属性）；
 * - OKLCH → sRGB 转换、半透明合成与 WCAG 2.x 对比度。
 */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

/** ui/ 根目录 */
export const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..')

/** 设计 token 所在样式表 */
export const GLOBALS_CSS = join(ROOT, 'src/app/globals.css')

/** 主题风格注册表（id 列表的事实源） */
export const THEME_REGISTRY_TS = join(ROOT, 'src/lib/ui/theme-registry.ts')

/** 根布局首屏脚本（写入 data-theme 的白名单） */
export const LAYOUT_TSX = join(ROOT, 'src/app/layout.tsx')

/**
 * 去掉 CSS 注释
 *
 * Args:
 *   css: 原始样式表文本
 *
 * Returns:
 *   不含注释的文本
 */
export function stripComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, '')
}

/**
 * 解析顶层规则块
 *
 * 只收集不在任何 at-rule 内的块（如 `:root`、`.dark`、`[data-theme="x"]`），
 * at-rule（`@layer` / `@theme` / `@media` 等）内部的块一律忽略。
 *
 * Args:
 *   css: 原始样式表文本
 *
 * Returns:
 *   `{ selector, props, index }[]`，selector 为选择器原文，props 为变量名到值的映射
 */
export function parseTopLevelBlocks(css) {
  const text = stripComments(css)
  const blocks = []
  let depth = 0
  let selectorStart = 0

  for (let i = 0; i < text.length; i += 1) {
    const char = text[i]
    if (char === '{') {
      if (depth === 0) {
        const selector = text.slice(selectorStart, i).trim()
        blocks.push({ selector, props: {}, index: i, bodyStart: i + 1 })
      }
      depth += 1
    } else if (char === '}') {
      depth -= 1
      if (depth === 0) {
        const block = blocks[blocks.length - 1]
        const body = text.slice(block.bodyStart, i)
        for (const match of body.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) {
          block.props[match[1]] = match[2].trim()
        }
        delete block.bodyStart
        selectorStart = i + 1
      }
    }
  }

  return blocks.filter((block) => !block.selector.startsWith('@'))
}

/**
 * 读取 globals.css 的顶层块
 *
 * Returns:
 *   顶层规则块数组
 */
export function readGlobalBlocks() {
  return parseTopLevelBlocks(readFileSync(GLOBALS_CSS, 'utf8'))
}

/**
 * 从注册表源码中提取主题 id 列表
 *
 * Returns:
 *   主题 id 数组（顺序与源码一致）
 */
export function readThemeIds() {
  const source = readFileSync(THEME_REGISTRY_TS, 'utf8')
  const match = source.match(/THEME_IDS\s*=\s*\[([^\]]+)\]\s*as const/)
  if (!match) throw new Error('theme-registry.ts 中未找到 THEME_IDS')
  return [...match[1].matchAll(/'([\w-]+)'/g)].map(([, id]) => id)
}

/**
 * 读取默认主题 id
 *
 * Returns:
 *   默认主题 id
 */
export function readDefaultThemeId() {
  const source = readFileSync(THEME_REGISTRY_TS, 'utf8')
  const match = source.match(/DEFAULT_THEME_ID\s*:\s*ThemeId\s*=\s*'([\w-]+)'/)
  if (!match) throw new Error('theme-registry.ts 中未找到 DEFAULT_THEME_ID')
  return match[1]
}

/**
 * 读取首屏脚本中允许写入 data-theme 的主题 id
 *
 * Returns:
 *   脚本白名单中的主题 id 数组
 */
export function readFirstPaintThemeIds() {
  const source = readFileSync(LAYOUT_TSX, 'utf8')
  const match = source.match(/ui-theme-preference'\);([\s\S]*?)document\.documentElement\.setAttribute\('data-theme'/)
  if (!match) throw new Error('layout.tsx 中未找到 data-theme 首屏脚本')
  return [...match[1].matchAll(/t==='([\w-]+)'/g)].map(([, id]) => id)
}

/**
 * 解析 oklch() 值
 *
 * Args:
 *   value: `oklch(L C H)` 或 `oklch(L C H / A%)`
 *
 * Returns:
 *   `{ l, c, h, alpha }`；无法解析时返回 null
 */
export function parseOklch(value) {
  const match = value.match(/^oklch\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*(?:\/\s*([\d.]+)%?)?\s*\)$/)
  if (!match) return null
  return {
    l: Number(match[1]),
    c: Number(match[2]),
    h: Number(match[3]),
    alpha: match[4] === undefined ? 1 : Number(match[4]) / 100,
  }
}

/**
 * OKLCH → sRGB（0–1 线性化前的显示值）
 *
 * Args:
 *   l: 明度
 *   c: 色度
 *   h: 色相（度）
 *
 * Returns:
 *   `[r, g, b]`，各通道 0–1
 */
export function oklchToSrgb(l, c, h) {
  const rad = (h * Math.PI) / 180
  const a = c * Math.cos(rad)
  const b = c * Math.sin(rad)
  const l_ = l + 0.3963377774 * a + 0.2158037573 * b
  const m_ = l - 0.1055613458 * a - 0.0638541728 * b
  const s_ = l - 0.0894841775 * a - 1.291485548 * b
  const l3 = l_ ** 3
  const m3 = m_ ** 3
  const s3 = s_ ** 3
  const channels = [
    4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3,
    -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3,
    -0.0041960863 * l3 - 0.7034186147 * m3 + 1.707614701 * s3,
  ]
  return channels.map((value) => {
    const clamped = Math.min(1, Math.max(0, value))
    return clamped <= 0.0031308 ? 12.92 * clamped : 1.055 * clamped ** (1 / 2.4) - 0.055
  })
}

/**
 * 把半透明前景合成到不透明背景上
 *
 * Args:
 *   fg: 前景 sRGB
 *   alpha: 前景不透明度
 *   bg: 背景 sRGB
 *
 * Returns:
 *   合成后的 sRGB
 */
export function composite(fg, alpha, bg) {
  return fg.map((channel, index) => alpha * channel + (1 - alpha) * bg[index])
}

/**
 * WCAG 2.x 对比度
 *
 * Args:
 *   a: 前景 sRGB
 *   b: 背景 sRGB
 *
 * Returns:
 *   对比度倍数
 */
export function contrast(a, b) {
  const luminance = ([r, g, b2]) => {
    const f = (channel) => (channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b2)
  }
  const la = luminance(a)
  const lb = luminance(b)
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}
