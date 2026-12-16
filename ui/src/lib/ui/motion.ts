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
 * 动效（Animate）模块：纯逻辑与常量
 *
 * 统一收口动效偏好的存储键、HTML 状态属性与生效规则，
 * 供 MotionProvider 与测试复用；不含任何 React 与 DOM 副作用。
 */

/** 动效偏好：跟随系统 / 强制开启 / 强制关闭 */
export type MotionPreference = 'system' | 'on' | 'off'

/** 本机动效偏好存储键（仅浏览器本地，不参与鉴权） */
export const MOTION_STORAGE_KEY = 'ui-motion-preference'

/** <html> 上标记动效是否生效的属性 */
export const MOTION_ATTR = 'data-motion'

/** 未设置偏好时的默认值：跟随系统 */
export const DEFAULT_MOTION_PREFERENCE: MotionPreference = 'system'

/** 系统「减少动态效果」媒体查询 */
export const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

/**
 * 将未知输入归一化为合法偏好
 *
 * Args:
 *   value: 来自 localStorage 或外部调用的原始值
 *
 * Returns:
 *   `on` / `off` 原样返回，其余（含空值、非法值）一律回落 `system`
 */
export function normalizeMotionPreference(value: unknown): MotionPreference {
  if (value === 'on' || value === 'off') return value
  return DEFAULT_MOTION_PREFERENCE
}

/**
 * 计算动效最终是否生效
 *
 * Args:
 *   preference: 用户偏好
 *   systemReducedMotion: 系统是否开启「减少动态效果」
 *
 * Returns:
 *   `off` 恒 false；`on` 恒 true（用户显式覆盖系统）；`system` 取系统设置的相反值
 */
export function resolveMotionEnabled({
  preference,
  systemReducedMotion,
}: {
  preference: MotionPreference
  systemReducedMotion: boolean
}): boolean {
  if (preference === 'off') return false
  if (preference === 'on') return true
  return !systemReducedMotion
}

/**
 * 把生效状态写入 `<html data-motion>`
 *
 * Args:
 *   enabled: 是否播放动效
 */
export function applyMotionAttribute(enabled: boolean): void {
  if (typeof document === 'undefined') return
  document.documentElement.setAttribute(MOTION_ATTR, enabled ? 'on' : 'off')
}
