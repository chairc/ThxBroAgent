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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { get, request } from './fetch'
import { LOCALE_COOKIE } from '@/i18n/config'

/** 构造统一响应体的成功响应 */
function jsonResponse(data: unknown = {}): Response {
  return {
    ok: true,
    status: 200,
    headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => ({ code: 0, msg: 'ok', data }),
    text: async () => JSON.stringify({ code: 0, msg: 'ok', data }),
  } as unknown as Response
}

/** 读取某次 fetch 调用的请求头 */
function headersOf(call: unknown[]): Record<string, string> {
  const options = call[1] as RequestInit
  return (options.headers ?? {}) as Record<string, string>
}

describe('fetch 语言头注入', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'zh-CN'
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse()))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('携带 Cookie 语言时注入 X-Locale 与 Accept-Language', async () => {
    document.cookie = `${LOCALE_COOKIE}=en-US; path=/`

    await get('/app-config/ui')

    const fetchMock = vi.mocked(fetch)
    const headers = headersOf(fetchMock.mock.calls[0])
    expect(headers['X-Locale']).toBe('en-US')
    expect(headers['Accept-Language']).toBe('en-US')
  })

  it('无 Cookie 时回退 html lang', async () => {
    document.documentElement.lang = 'zh-CN'

    await request('/app-config/ui')

    const fetchMock = vi.mocked(fetch)
    const headers = headersOf(fetchMock.mock.calls[0])
    expect(headers['X-Locale']).toBe('zh-CN')
  })
})
