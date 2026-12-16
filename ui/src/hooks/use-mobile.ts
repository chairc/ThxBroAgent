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

import * as React from "react"

const MOBILE_BREAKPOINT = 768
/** 双栏布局断点: 低于该宽度改用全屏覆盖层, 给文件列表留出足够空间 */
const WIDE_BREAKPOINT = 1280

/** 订阅断点变化, 由 useSyncExternalStore 驱动 */
function subscribe(onStoreChange: () => void): () => void {
  const mql = window.matchMedia(`(max-width: ${MOBILE_BREAKPOINT - 1}px)`)
  mql.addEventListener("change", onStoreChange)
  return () => mql.removeEventListener("change", onStoreChange)
}

function getSnapshot(): boolean {
  return window.innerWidth < MOBILE_BREAKPOINT
}

/** SSR 首帧统一按桌面端渲染, 与改造前 undefined -> false 的表现一致 */
function getServerSnapshot(): boolean {
  return false
}

/**
 * 当前视口是否为移动端
 *
 * Returns:
 *   宽度小于 768px 时为 true
 */
export function useIsMobile(): boolean {
  return React.useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot)
}

/** 订阅宽屏断点变化 */
function subscribeWide(onStoreChange: () => void): () => void {
  // 测试/受限环境可能没有 matchMedia, 退化为仅读取首帧快照
  if (typeof window.matchMedia !== 'function') return () => {}
  const mql = window.matchMedia(`(min-width: ${WIDE_BREAKPOINT}px)`)
  mql.addEventListener("change", onStoreChange)
  return () => mql.removeEventListener("change", onStoreChange)
}

function getWideSnapshot(): boolean {
  return window.innerWidth >= WIDE_BREAKPOINT
}

/** SSR 首帧按宽屏渲染, 与桌面双栏默认一致 */
function getWideServerSnapshot(): boolean {
  return true
}

/**
 * 当前视口是否为宽屏（>= 1280px）
 *
 * 用于在「右侧分栏」与「全屏覆盖层」两种详情形态之间选择，
 * 只渲染一种，避免同一编辑器/预览被重复挂载。
 *
 * Returns:
 *   宽度不小于 1280px 时为 true
 */
export function useIsWideScreen(): boolean {
  return React.useSyncExternalStore(subscribeWide, getWideSnapshot, getWideServerSnapshot)
}
