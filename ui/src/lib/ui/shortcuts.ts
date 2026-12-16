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
 * 全局快捷键(Alt+字母)单一事实源
 *
 * 左侧面板条目的快捷键标记、全局键盘监听的目标路由、设置窗口「快捷键」列表
 * 都从本模块取值, 避免三处各自维护动作与目标导致漂移;
 * 具体键位(可自定义)见 `shortcut-bindings.ts`。
 */
import type { MessageKey } from '@/i18n/types'

/**
 * 快捷键字母 → 目标路由(Alt+字母)
 *
 * 需与左侧面板条目的点击目标保持一致; 未列入的动作(插件 p / 发送消息)无全局目标页面,
 * 只展示或由对应组件自行消费。
 */
export const HOTKEY_ROUTE_MAP: Record<string, string> = {
  n: '/', // 新建任务
  t: '/tasks', // 任务总览(助理层P0)
  a: '/automation', // 自动化任务
  k: '/knowledge', // 知识库
  j: '/skills', // 技能
  b: '/bots', // Bot 群聊
}

/** 「更多」快捷键字母(切换下拉菜单, 无路由) */
export const HOTKEY_MORE = 'm'

/** 「发送消息」动作标识: 作用域是输入框, 由 chat-input 消费, 不参与全局跳转 */
export const SEND_MESSAGE_ACTION = 'send'

/** 设置窗口列表项 */
export type ShortcutEntry = {
  /** 动作标识 */
  letter: string
  /** 功能文案键 */
  labelKey: MessageKey
  /** 默认组合键; 缺省为 `alt+动作标识` */
  defaultCombo?: string
}

/** 设置窗口列表: 动作与功能文案键(顺序即展示顺序, 键位可在设置中自定义) */
export const SHORTCUT_ENTRIES: ReadonlyArray<ShortcutEntry> = [
  { letter: SEND_MESSAGE_ACTION, labelKey: 'settings.shortcuts.send', defaultCombo: 'enter' },
  { letter: 'n', labelKey: 'nav.newTask' },
  { letter: 't', labelKey: 'nav.taskLedger' },
  { letter: 'a', labelKey: 'nav.automation' },
  { letter: 'k', labelKey: 'nav.knowledge' },
  { letter: 'j', labelKey: 'nav.skills' },
  { letter: 'b', labelKey: 'nav.bots' },
  { letter: 'p', labelKey: 'nav.plugins' },
  { letter: HOTKEY_MORE, labelKey: 'nav.more' },
]
