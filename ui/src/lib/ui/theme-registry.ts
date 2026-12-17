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
 * 主题风格（Theme Style）模块：纯逻辑与常量
 *
 * 统一收口主题风格的 id、存储键、HTML 状态属性与归一化规则，
 * 供 ThemeStyleProvider 与测试复用；不含任何 React 与 DOM 副作用。
 *
 * 与明暗模式（next-themes 写入的 `.dark`）正交：风格只写 `<html data-theme>`，
 * 由 globals.css 的主题变量块接管颜色 / 圆角 / 阴影 / 字体。
 * 默认风格 graphite 与现状逐值一致，因此默认风格不写属性。
 */

import type { MessageKey } from '@/i18n/types'

/** 主题风格 id（数组顺序即选择器展示顺序） */
export const THEME_IDS = ['graphite', 'azure', 'ink', 'aurora'] as const

/** 主题风格 id 类型 */
export type ThemeId = (typeof THEME_IDS)[number]

/** 本机主题风格存储键（仅浏览器本地，不参与鉴权） */
export const THEME_STORAGE_KEY = 'ui-theme-preference'

/** 标记主题风格的属性（写在 `<html>` 上，色卡预览可写在任意元素上） */
export const THEME_ATTR = 'data-theme'

/** 未设置偏好时的默认风格：与现状逐值一致，DOM 上不写属性 */
export const DEFAULT_THEME_ID: ThemeId = 'graphite'

/** 各风格名称文案键（缺键时 tsc 阶段即报错） */
const THEME_LABEL_KEYS: Record<ThemeId, MessageKey> = {
  graphite: 'nav.theme.style.graphite',
  azure: 'nav.theme.style.azure',
  ink: 'nav.theme.style.ink',
  aurora: 'nav.theme.style.aurora',
}

/** 主题风格元数据 */
export type ThemeMeta = {
  /** 风格 id */
  id: ThemeId
  /** 名称文案键 */
  labelKey: MessageKey
  /** 是否为默认风格（默认风格不写 data-theme） */
  isDefault: boolean
}

/** 主题风格注册表：新增风格只需加一条 + globals.css 加一组变量块 */
export const THEME_REGISTRY: readonly ThemeMeta[] = Object.freeze(
  THEME_IDS.map((id) =>
    Object.freeze({ id, labelKey: THEME_LABEL_KEYS[id], isDefault: id === DEFAULT_THEME_ID }),
  ),
)

/**
 * 判断是否为合法的主题风格 id
 *
 * Args:
 *   value: 来自 localStorage 或外部调用的原始值
 *
 * Returns:
 *   合法 id 时为 true
 */
export function isThemeId(value: unknown): value is ThemeId {
  return typeof value === 'string' && (THEME_IDS as readonly string[]).includes(value)
}

/**
 * 将未知输入归一化为合法主题风格
 *
 * Args:
 *   value: 来自 localStorage 或外部调用的原始值
 *
 * Returns:
 *   合法 id 原样返回，其余（含空值、非法值）一律回落默认风格
 */
export function normalizeThemeId(value: unknown): ThemeId {
  return isThemeId(value) ? value : DEFAULT_THEME_ID
}

/**
 * 把主题风格写入 `<html data-theme>`
 *
 * 默认风格移除属性：未选择新风格时 DOM 与现状完全一致。
 *
 * Args:
 *   id: 目标主题风格
 */
export function applyThemeAttribute(id: ThemeId): void {
  if (typeof document === 'undefined') return
  if (id === DEFAULT_THEME_ID) {
    document.documentElement.removeAttribute(THEME_ATTR)
    return
  }
  document.documentElement.setAttribute(THEME_ATTR, id)
}
