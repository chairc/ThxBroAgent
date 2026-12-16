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
import { formatRelativeDate } from './index'
import { LOCALE_COOKIE } from '@/i18n/config'

/** 取相对今天偏移若干天(保留本地时间 12:00, 避免时区跨越日期) */
function localDay(offsetDays: number): string {
  const now = new Date()
  return new Date(now.getFullYear(), now.getMonth(), now.getDate() + offsetDays, 12).toISOString()
}

describe('formatRelativeDate', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
  })

  it('英文界面输出英文标签', () => {
    document.documentElement.lang = 'en-US'
    expect(formatRelativeDate(null)).toBe('Today')
    expect(formatRelativeDate(localDay(0))).toBe('Today')
    expect(formatRelativeDate(localDay(-1))).toBe('Yesterday')
  })

  it('中文界面输出中文标签(与改造前逐字一致)', () => {
    document.documentElement.lang = 'zh-CN'
    expect(formatRelativeDate(null)).toBe('今天')
    expect(formatRelativeDate(localDay(0))).toBe('今天')
    expect(formatRelativeDate(localDay(-1))).toBe('昨天')
  })

  it('更早日期回退 MM/DD', () => {
    document.documentElement.lang = 'en-US'
    expect(formatRelativeDate('2020-01-02T12:00:00')).toBe('01/02')
  })
})
