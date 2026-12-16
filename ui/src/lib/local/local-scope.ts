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
 * 会话级本地节点作用域(W2/Y2/Z/AQ): 纯函数工具
 *
 * 语义(AQ收口, 会话a18edc0e实证):
 * - 双下拉仅桌面客户端渲染(浏览器会话无法响应桌面审批弹窗, 显示无意义)
 * - 新建任务恒默认"全部授权目录": 工作空间选择仅在当前任务页React态存续,
 *   不跨任务持久化——只有发起时显式选择文件夹(授权目录/"选择本地文件夹"),
 *   该会话才绑定所选目录; 会话键保留"会话内修改+?init回填"语义
 *   (选择器在新建任务页与桌面端会话详情页均渲染, 详情页修改随下一轮消息
 *   提交并覆盖会话作用域)
 */

import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import type { MessageKey } from '@/i18n/types'

/** 随消息提交的作用域(API形态, 缺省字段=节点面板默认行为) */
export type LocalScopePrefs = {
  local_approval_mode?: string
  local_workspace_dirs?: string[]
}
/** 选择器UI态(workspace='all'=全部授权目录; mode空串=默认权限) */
export type LocalScopeState = { workspace: string; mode: string }

export const DEFAULT_SCOPE: LocalScopeState = { workspace: 'all', mode: '' }

/** 会话专属持久化键(会话内修改回填; 新建任务无会话上下文不持久化) */
const scopeStorageKey = (sessionId: string) => `app-scope-${sessionId}`

/** 桌面客户端UA标识(Z1: 主窗setUserAgent追加, 浏览器无此标记) */
const DESKTOP_UA_MARK = 'App-Desktop'

/** 是否运行于桌面客户端主窗(浏览器/SSR返回false) */
export const isDesktopClient = (): boolean =>
  typeof navigator !== 'undefined' && navigator.userAgent.includes(DESKTOP_UA_MARK)

/** 权限选项严格度(AA: 面板模式为底线, 会话只收紧不放宽) */
const MODE_STRICTNESS: Record<string, number> = { auto: 0, confirm: 1, readonly: 2 }

/** 审批模式字典键(与桌面连接器面板/托盘文案同源, 三端口径一致) */
const APPROVAL_MODE_KEYS: Record<string, MessageKey> = {
  auto: 'common.approval.auto',
  confirm: 'common.approval.confirm',
  readonly: 'common.approval.readonly',
}

/** 审批模式标签(未知值回退"默认"占位; 按当前界面语言输出) */
export const approvalModeLabel = (mode?: string | null): string =>
  translate(resolveClientLocale(), APPROVAL_MODE_KEYS[mode || ''] ?? 'common.approval.default')

/** 会话权限选项是否可选(AA): 宽于连接器面板模式的选项禁用(节点侧兜底裁决) */
export const isModeSelectable = (
  option: string, nodeApprovalMode?: string | null,
): boolean => {
  const floor = MODE_STRICTNESS[nodeApprovalMode || ''] ?? MODE_STRICTNESS.confirm
  return (MODE_STRICTNESS[option] ?? MODE_STRICTNESS.confirm) >= floor
}

/** 读取本地已存选择(无记录返回null, 用于区分"未设置"与默认值) */
export function readStoredScope(sessionId: string): LocalScopeState | null {
  try {
    const saved = JSON.parse(localStorage.getItem(scopeStorageKey(sessionId)) || 'null')
    if (saved && typeof saved === 'object') {
      return { workspace: saved.workspace || 'all', mode: saved.mode || '' }
    }
  } catch { /* 损坏数据忽略 */ }
  return null
}

/** 读取已存选择: 新建任务(无会话上下文)恒默认值; 会话上下文读会话键 */
export function loadScope(sessionId?: string | null): LocalScopeState {
  if (!sessionId) return DEFAULT_SCOPE
  return readStoredScope(sessionId) ?? DEFAULT_SCOPE
}

/** 写入选择: 仅会话上下文持久化(新建任务态不落盘, 选择随提交一次性生效) */
export function saveScope(sessionId: string | null | undefined, scope: LocalScopeState) {
  if (!sessionId) return
  try {
    localStorage.setItem(scopeStorageKey(sessionId), JSON.stringify(scope))
  } catch { /* 存储满忽略 */ }
}

/** UI态 → API形态(默认值不携带, 由发送方判断非空才传) */
export function toScopePrefs(scope: LocalScopeState): LocalScopePrefs {
  return {
    ...(scope.mode ? { local_approval_mode: scope.mode } : {}),
    ...(scope.workspace !== 'all' ? { local_workspace_dirs: [scope.workspace] } : {}),
  }
}

/** API形态 → UI态(init payload回填/乐观回显) */
export function fromScopePrefs(prefs?: LocalScopePrefs | null): LocalScopeState {
  return {
    workspace: prefs?.local_workspace_dirs?.[0] || 'all',
    mode: prefs?.local_approval_mode || '',
  }
}

/** API形态作用域直接落会话键(首条消息回填入口, 无条件覆盖) */
export function persistScopePrefs(sessionId: string, prefs?: LocalScopePrefs | null) {
  saveScope(sessionId, fromScopePrefs(prefs))
}

/** 会话详情作用域回填(W2一致性): 仅本地缺失时写入——本地选择优先,
 * 后端Redis权威源兜底恢复(localStorage丢失=换设备/清缓存/重装场景),
 * 防止后续轮次静默扩大到全部授权目录; 无作用域会话不回填(保持节点默认语义) */
export function backfillScope(sessionId: string, prefs?: LocalScopePrefs | null) {
  if (!sessionId || !prefs) return
  if (!prefs.local_approval_mode && !prefs.local_workspace_dirs?.length) return
  try {
    if (!localStorage.getItem(scopeStorageKey(sessionId))) {
      saveScope(sessionId, fromScopePrefs(prefs))
    }
  } catch { /* 存储异常忽略 */ }
}
