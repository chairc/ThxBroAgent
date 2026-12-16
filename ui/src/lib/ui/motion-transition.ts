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
 * 视图切换过渡：读取全局动效 token 播放一次入场动画
 *
 * 系统管理模块的三处切换（左侧树 → 右侧内容、内页侧边标签 → 选项卡、
 * 前台 ↔ 管理台侧栏）共用本模块，保证时长、缓动与位移幅度完全一致。
 * 内容区入场沿用前台页面切换（`template.tsx` 的 `motion-route`）同一套参数，
 * 使管理台与前台页面切换看起来是同一效果。
 * 是否播放由调用方根据 `useMotion()` 判定；动效关闭时不调用本模块。
 */

/** 内容区入场位移：与路由入场 motion-route-in 的 6px 保持一致 */
const CONTENT_ENTER_OFFSET = 6

/** 侧栏切换横向位移 */
const PANEL_ENTER_OFFSET = 8

/** 动效 token 读取结果：时长（毫秒）与缓动 */
type MotionTiming = {
  duration: number
  easing: string
}

/**
 * 读取元素上生效的动效 token
 *
 * Args:
 *   node: 参与过渡的元素
 *   durationToken: 时长 CSS 变量名，如 `--motion-duration-base`
 *   fallbackDuration: 变量缺失时的回退时长（毫秒），与 `globals.css` 默认值一致
 *
 * Returns:
 *   供 Web Animations API 使用的时长与缓动
 */
function resolveMotionTiming(
  node: HTMLElement,
  durationToken: string,
  fallbackDuration: number,
): MotionTiming {
  const styles = getComputedStyle(node)
  const duration = Number.parseFloat(styles.getPropertyValue(durationToken))
  return {
    duration: Number.isFinite(duration) && duration > 0 ? duration : fallbackDuration,
    easing: styles.getPropertyValue('--motion-ease-standard').trim() || 'ease-out',
  }
}

/**
 * 播放一次入场动画
 *
 * Args:
 *   node: 动画目标；为空时不做任何事
 *   frames: 关键帧，只允许 opacity / transform，避免触发布局
 *   timing: 时长与缓动
 *
 * Returns:
 *   动画句柄；节点为空或环境不支持 Web Animations 时为 null
 */
function play(
  node: HTMLElement | null,
  frames: Keyframe[],
  timing: MotionTiming,
): Animation | null {
  if (!node || typeof node.animate !== 'function') return null
  return node.animate(frames, timing)
}

/**
 * 播放内容区（页面 / 选项卡）切换入场过渡
 *
 * Args:
 *   node: 内容容器；为空时不做任何事
 *
 * Returns:
 *   动画句柄；未播放时为 null
 */
export function playContentEnter(node: HTMLElement | null): Animation | null {
  if (!node) return null
  return play(
    node,
    [
      { opacity: 0, transform: `translateY(${CONTENT_ENTER_OFFSET}px) scale(0.995)` },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ],
    resolveMotionTiming(node, '--motion-duration-base', 200),
  )
}

/**
 * 播放侧栏内容（前台 ↔ 管理台）切换过渡
 *
 * Args:
 *   node: 侧栏内容容器；为空时不做任何事
 *   direction: 新内容的进入方向，`left` 从左侧浮入（进入管理台），`right` 从右侧浮入（返回前台）
 *
 * Returns:
 *   动画句柄；未播放时为 null
 */
export function playPanelEnter(
  node: HTMLElement | null,
  direction: 'left' | 'right',
): Animation | null {
  if (!node) return null
  const offset = direction === 'left' ? -PANEL_ENTER_OFFSET : PANEL_ENTER_OFFSET
  return play(
    node,
    [
      { opacity: 0, transform: `translateX(${offset}px)` },
      { opacity: 1, transform: 'translateX(0)' },
    ],
    resolveMotionTiming(node, '--motion-duration-base', 200),
  )
}
