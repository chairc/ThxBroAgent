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
 * 主题切换过渡：View Transitions 交叉淡化
 *
 * 让 View Transitions 拍下切换前后的整页快照，再做交叉淡化：
 * 旧快照淡出，新快照淡入并伴随极轻微的缩放回位，
 * 避免整页明暗反转时出现硬切或亮色边缘扫过屏幕的刺眼感。
 * 浏览器不支持或动效关闭时直接写入，保持既有硬切换行为。
 */

/** 淡化时长：整页换色放缓，避免明暗反转一闪而过 */
const THEME_TRANSITION_DURATION = 650

/** 淡化缓动：两端对称的缓入缓出，起步不突进 */
const THEME_TRANSITION_EASING = 'cubic-bezier(0.4, 0, 0.2, 1)'

/** 新快照起始缩放：1.012 → 1，让换肤有一点"落定"的手感 */
const THEME_TRANSITION_ENTER_SCALE = 1.012

/**
 * 判断当前环境能否播放主题切换过渡
 *
 * Returns:
 *   支持 View Transitions 时为 true；SSR 或旧浏览器为 false
 */
function supportsViewTransition(): boolean {
  return typeof document !== 'undefined' && typeof document.startViewTransition === 'function'
}

/**
 * 在新旧快照上播放交叉淡化
 *
 * Args:
 *   transition: startViewTransition 返回的过渡对象
 */
function playCrossFade(transition: ViewTransition): void {
  transition.ready
    .then(() => {
      const timing = {
        duration: THEME_TRANSITION_DURATION,
        easing: THEME_TRANSITION_EASING,
      }

      document.documentElement.animate(
        { opacity: [1, 0] },
        { ...timing, pseudoElement: '::view-transition-old(root)' },
      )
      document.documentElement.animate(
        {
          opacity: [0, 1],
          transform: [`scale(${THEME_TRANSITION_ENTER_SCALE})`, 'scale(1)'],
        },
        { ...timing, pseudoElement: '::view-transition-new(root)' },
      )
    })
    .catch(() => {
      // 连续切换会中断进行中的过渡，ignore：主题写入已在 apply 中完成
    })
}

/**
 * 执行主题写入，动效开启时附带交叉淡化
 *
 * Args:
 *   apply: 把主题同步写入 DOM 的回调；必须在回调内同步提交，
 *     否则新快照会拍到旧主题，退化为硬切
 *   options.animate: 是否播放过渡
 */
export function runThemeTransition(apply: () => void, options: { animate: boolean }): void {
  if (!options.animate || !supportsViewTransition()) {
    apply()
    return
  }

  playCrossFade(document.startViewTransition(apply))
}
