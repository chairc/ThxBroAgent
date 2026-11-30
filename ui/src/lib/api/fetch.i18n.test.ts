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
