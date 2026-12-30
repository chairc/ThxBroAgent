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
import type * as FetchModule from './fetch'
import { LOCALE_COOKIE } from '@/i18n/config'

/** 构造统一响应体响应 */
function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

/** 读取某次 fetch 调用的请求头 */
function headersOf(call: unknown[]): Record<string, string> {
  const options = call[1] as RequestInit
  return (options.headers ?? {}) as Record<string, string>
}

describe('request 核心行为', () => {
  let api: typeof FetchModule
  const fetchMock = vi.fn()

  beforeEach(async () => {
    vi.resetModules()
    window.localStorage.clear()
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'https://api.example.com/api')
    api = await import('./fetch')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
    vi.useRealTimers()
  })

  it('成功响应解包 data，并注入默认头、语言头与 token', async () => {
    window.localStorage.setItem('auth_token', 'token-1')
    fetchMock.mockResolvedValue(jsonResponse({ code: 0, msg: 'ok', data: { id: 1 } }))

    await expect(api.request('/users')).resolves.toEqual({ id: 1 })

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('https://api.example.com/api/users')
    const headers = init.headers as Record<string, string>
    expect(headers['Content-Type']).toBe('application/json')
    expect(headers['Authorization']).toBe('Bearer token-1')
    expect(headers['X-Locale']).toBe('en-US')
    expect(headers['Accept-Language']).toBe('en-US')
  })

  it('绝对地址原样使用，FormData 请求体移除 Content-Type', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 0, msg: 'ok', data: 'uploaded' }))
    const form = new FormData()
    form.append('field', 'value')

    await expect(
      api.request('https://other.example.com/upload', {
        method: 'POST',
        body: form,
        headers: { 'X-Custom': '1' },
      })
    ).resolves.toBe('uploaded')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('https://other.example.com/upload')
    const headers = init.headers as Record<string, string>
    expect(headers['Content-Type']).toBeUndefined()
    expect(headers['X-Custom']).toBe('1')
  })

  it('非 JSON 成功响应返回原始文本', async () => {
    fetchMock.mockResolvedValue(
      new Response('plain-body', {
        status: 200,
        headers: { 'content-type': 'text/plain' },
      })
    )

    await expect(api.request('/text')).resolves.toBe('plain-body')
  })

  it('非 2xx JSON 响应抛出携带 code/msg/data 的 ApiError', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({ code: 403, msg: 'forbidden', data: { reason: 'denied' } }, 403)
    )

    await expect(api.request('/secure')).rejects.toMatchObject({
      name: 'ApiError',
      code: 403,
      msg: 'forbidden',
      data: { reason: 'denied' },
    })
  })

  it('业务错误默认抛出 ApiError，skipErrorHandler 时返回 data', async () => {
    fetchMock.mockImplementation(async () =>
      jsonResponse({ code: 4001, msg: 'bad input', data: { field: 'name' } })
    )

    await expect(api.request('/biz')).rejects.toMatchObject({
      code: 4001,
      msg: 'bad input',
      data: { field: 'name' },
    })

    await expect(api.request('/biz', { skipErrorHandler: true })).resolves.toEqual({ field: 'name' })
  })

  it('HTTP 错误在 skipErrorHandler 时返回原始响应体', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 500, msg: 'boom', data: null }, 500))

    await expect(api.request('/fail', { skipErrorHandler: true })).resolves.toEqual({
      code: 500,
      msg: 'boom',
      data: null,
    })
  })

  it('401 后刷新 token 并用新 token 重试原请求', async () => {
    window.localStorage.setItem('auth_token', 'old-token')
    window.localStorage.setItem('auth_refresh_token', 'refresh-1')
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ code: 401, msg: 'expired', data: null }, 401))
      .mockResolvedValueOnce(
        jsonResponse({
          code: 0,
          msg: 'ok',
          data: { access_token: 'new-token', refresh_token: 'refresh-2' },
        })
      )
      .mockResolvedValueOnce(jsonResponse({ code: 0, msg: 'ok', data: { ok: true } }))

    await expect(api.request('/protected')).resolves.toEqual({ ok: true })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    const [refreshUrl, refreshInit] = fetchMock.mock.calls[1] as [string, RequestInit]
    expect(refreshUrl).toBe('https://api.example.com/api/auth/refresh')
    expect(refreshInit.body).toBe(JSON.stringify({ refresh_token: 'refresh-1' }))
    expect(headersOf(fetchMock.mock.calls[2])['Authorization']).toBe('Bearer new-token')
    expect(window.localStorage.getItem('auth_token')).toBe('new-token')
    expect(window.localStorage.getItem('auth_refresh_token')).toBe('refresh-2')
  })

  it('并发 401 只触发一次刷新，两个请求共享刷新结果', async () => {
    window.localStorage.setItem('auth_token', 'old-token')
    window.localStorage.setItem('auth_refresh_token', 'refresh-1')
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const authorization = ((init?.headers ?? {}) as Record<string, string>)['Authorization']
      if (url.endsWith('/auth/refresh')) {
        return Promise.resolve(
          jsonResponse({
            code: 0,
            msg: 'ok',
            data: { access_token: 'new-token', refresh_token: 'refresh-2' },
          })
        )
      }
      if (authorization === 'Bearer old-token') {
        return Promise.resolve(jsonResponse({ code: 401, msg: 'expired', data: null }, 401))
      }
      if (url.endsWith('/a')) {
        return Promise.resolve(jsonResponse({ code: 0, msg: 'ok', data: 'a' }))
      }
      if (url.endsWith('/b')) {
        return Promise.resolve(jsonResponse({ code: 0, msg: 'ok', data: 'b' }))
      }
      return Promise.reject(new Error(`unexpected request: ${url}`))
    })

    const pending = Promise.all([api.request<string>('/a'), api.request<string>('/b')])
    await expect(pending).resolves.toEqual(['a', 'b'])

    const refreshCalls = fetchMock.mock.calls.filter((call) =>
      String(call[0]).endsWith('/auth/refresh')
    )
    expect(refreshCalls).toHaveLength(1)
  })

  it('刷新失败时清除令牌、触发过期回调并抛出 401 会话过期', async () => {
    const onExpired = vi.fn()
    api.onAuthExpired(onExpired)
    window.localStorage.setItem('auth_token', 'old-token')
    fetchMock.mockResolvedValue(jsonResponse({ code: 401, msg: 'expired', data: null }, 401))

    await expect(api.request('/protected')).rejects.toMatchObject({
      name: 'ApiError',
      code: 401,
      msg: 'Your session has expired. Please sign in again.',
    })
    expect(onExpired).toHaveBeenCalledTimes(1)
    expect(window.localStorage.getItem('auth_token')).toBeNull()
  })

  it('刷新成功但重试仍 401 时强制过期并抛出 401', async () => {
    const onExpired = vi.fn()
    api.onAuthExpired(onExpired)
    window.localStorage.setItem('auth_token', 'old-token')
    window.localStorage.setItem('auth_refresh_token', 'refresh-1')
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ code: 401, msg: 'expired', data: null }, 401))
      .mockResolvedValueOnce(
        jsonResponse({
          code: 0,
          msg: 'ok',
          data: { access_token: 'new-token', refresh_token: 'refresh-2' },
        })
      )
      .mockResolvedValueOnce(jsonResponse({ code: 401, msg: 'still denied', data: null }, 401))

    await expect(api.request('/protected')).rejects.toMatchObject({
      name: 'ApiError',
      code: 401,
      msg: 'Your session has expired. Please sign in again.',
    })
    expect(onExpired).toHaveBeenCalledTimes(1)
  })

  it('超时抛出 408 ApiError', async () => {
    vi.useFakeTimers()
    fetchMock.mockReturnValue(new Promise(() => {}))

    const pending = api.request('/slow', { timeout: 20 })
    const assertion = expect(pending).rejects.toMatchObject({
      name: 'ApiError',
      code: 408,
      msg: 'Request timed out',
    })
    await vi.advanceTimersByTimeAsync(20)
    await assertion
  })

  it('网络异常归一化为 500 ApiError', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    await expect(api.request('/offline')).rejects.toMatchObject({
      name: 'ApiError',
      code: 500,
      msg: 'Network connection failed. Check your network settings.',
    })
  })
})
