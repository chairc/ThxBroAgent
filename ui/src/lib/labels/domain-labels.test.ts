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

import { beforeEach, describe, expect, it } from 'vitest'
import { resolveSessionStatusMeta, sessionRunLabel } from './session-status'
import { taskTypeLabel } from './task-type'
import { memoryCategoryLabel } from '../api/memory'
import { LOCALE_COOKIE } from '@/i18n/config'

/** 切换当前界面语言(通过 <html lang>, 与浏览器侧解析同源) */
function useLocale(locale: 'en-US' | 'zh-CN') {
  document.documentElement.lang = locale
}

describe('领域标签双语言', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    useLocale('en-US')
  })

  it('会话运行态标签', () => {
    expect(sessionRunLabel('running')).toBe('Running')
    useLocale('zh-CN')
    expect(sessionRunLabel('running')).toBe('执行中')
    expect(sessionRunLabel('idle')).toBe('')
  })

  it('账本状态徽标文案', () => {
    expect(resolveSessionStatusMeta('pending').label).toBe('Preparing')
    useLocale('zh-CN')
    expect(resolveSessionStatusMeta('pending').label).toBe('准备中')
    expect(resolveSessionStatusMeta('unknown').tone).toBe('pending')
  })

  it('任务/线索类型标签', () => {
    expect(taskTypeLabel('worker')).toBe('Subtask')
    useLocale('zh-CN')
    expect(taskTypeLabel('worker')).toBe('子任务')
    expect(taskTypeLabel(undefined)).toBe('定时')
  })

  it('记忆类别标签', () => {
    expect(memoryCategoryLabel('preference')).toBe('Preference')
    useLocale('zh-CN')
    expect(memoryCategoryLabel('preference')).toBe('偏好')
    expect(memoryCategoryLabel('unknown')).toBe('unknown')
  })
})
