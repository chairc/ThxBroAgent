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
 * Web 端会话终局通知（S2）
 *
 * 页面不可见(后台标签/最小化)时以浏览器 Notification 触达任务完成/失败,
 * 前台时静默不打扰; 授权被拒/不支持时降级为标签页标题角标"●"(OS1)。
 * 桌面端系统通知由 Electron 壳承担(云端经本地节点桥推送), 与本通道互补。
 */

import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'

const TITLE_BADGE = '●'

/** 读取并去除既有角标后的基础标题(避免重复叠加) */
function baseTitle(): string {
  return document.title.startsWith(TITLE_BADGE)
    ? document.title.slice(1).trim()
    : document.title
}

/** 终局角标: 页面回前台时由 visibilitychange 清除 */
function badgeTitle(): void {
  if (!document.title.startsWith(TITLE_BADGE)) {
    document.title = `${TITLE_BADGE} ${baseTitle()}`
  }
}

export function notifySessionEnd(kind: 'done' | 'error', sessionTitle?: string): void {
  // 前台不打扰: 用户正在看会话页, 无需系统级触达
  if (typeof document !== 'undefined' && !document.hidden) return

  badgeTitle()
  if (typeof document === 'undefined') return

  // 页面回前台清除角标(一次性监听, 防泄漏)
  document.addEventListener(
    'visibilitychange',
    () => {
      if (!document.hidden) document.title = baseTitle()
    },
    { once: true },
  )

  try {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') {
      return // 未授权: 角标降级已生效
    }
    const locale = resolveClientLocale()
    const title = (sessionTitle || translate(locale, 'sessions.notify.task')).slice(0, 20)
    const notification = new Notification(
      kind === 'error'
        ? translate(locale, 'sessions.notify.error', { title })
        : translate(locale, 'sessions.notify.completed', { title }),
      {
        body: translate(
          locale,
          kind === 'error' ? 'sessions.notify.errorBody' : 'sessions.notify.completedBody',
        ),
        tag: 'session-end',
      },
    )
    notification.onclick = () => {
      window.focus()
      notification.close()
    }
  } catch {
    // 通知构造失败(企业浏览器策略等): 角标降级已生效, 静默
  }
}

/** 请求浏览器通知授权(用户手势内调用, 如会话页首次发送消息时) */
export async function requestNotificationPermission(): Promise<void> {
  try {
    if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
      await Notification.requestPermission()
    }
  } catch {
    // 授权流程失败静默(降级路径仍可用)
  }
}
