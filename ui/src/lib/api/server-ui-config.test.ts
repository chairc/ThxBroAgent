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

async function loadModule() {
  vi.resetModules()
  return import('./server-ui-config')
}

describe('loadServerUiConfig 服务端配置读取', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete process.env.INTERNAL_API_BASE_URL
    delete process.env.NEXT_PUBLIC_API_BASE_URL
  })

  it('优先使用内网地址并归一化响应字段', async () => {
    process.env.INTERNAL_API_BASE_URL = 'http://api:8000/api/'
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          data: {
            app_name: '  ThxBro Pro  ',
            app_logo: '/logo.png',
            default_locale: 'en-US',
            i18n_enabled: true,
          },
        }),
        { status: 200, headers: { 'content-type': 'application/json' } }
      )
    )

    const { loadServerUiConfig } = await loadModule()
    await expect(loadServerUiConfig()).resolves.toEqual({
      app_name: 'ThxBro Pro',
      app_logo: '/logo.png',
      default_locale: 'en-US',
      i18n_enabled: true,
    })
    expect(fetchMock).toHaveBeenCalledWith(
      'http://api:8000/api/app-config/ui',
      expect.objectContaining({ cache: 'no-store' })
    )
  })

  it('无服务端绝对地址时返回空配置且不发请求', async () => {
    const { loadServerUiConfig } = await loadModule()

    await expect(loadServerUiConfig()).resolves.toEqual({})
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('公网绝对地址可作为回退基础地址', async () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = 'https://app.example.com/api/'
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ data: { i18n_enabled: false } }), { status: 200 })
    )

    const { resolveServerApiBaseUrl } = await loadModule()
    expect(resolveServerApiBaseUrl()).toBe('https://app.example.com/api')
  })

  it('响应失败时返回空对象并缓存，避免重复等待超时', async () => {
    process.env.INTERNAL_API_BASE_URL = 'http://api:8000/api'
    fetchMock.mockResolvedValue(new Response('boom', { status: 500 }))

    const { loadServerUiConfig } = await loadModule()
    await expect(loadServerUiConfig()).resolves.toEqual({})
    await expect(loadServerUiConfig()).resolves.toEqual({})
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('请求抛错时降级为空对象', async () => {
    process.env.INTERNAL_API_BASE_URL = 'http://api:8000/api'
    fetchMock.mockRejectedValue(new Error('timeout'))

    const { loadServerUiConfig } = await loadModule()
    await expect(loadServerUiConfig()).resolves.toEqual({})
  })
})
