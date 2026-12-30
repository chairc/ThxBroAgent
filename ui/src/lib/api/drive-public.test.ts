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
import { ApiError } from './fetch'
import { driveApi } from './drive'

const meta = {
  name: 'report.pdf',
  extension: 'pdf',
  mime_type: 'application/pdf',
  size_bytes: 1234,
  updated_at: '2026-12-29T00:00:00Z',
  has_password: true,
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

describe('driveApi 公开分享外链', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'https://api.example.com/api')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
  })

  it('读取元信息并对 token 与密码做 URL 编码', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 200, msg: 'ok', data: meta }))

    await expect(driveApi.getPublicShare('tok/1', 'p@ss')).resolves.toEqual(meta)

    expect(fetchMock).toHaveBeenCalledWith(
      'https://api.example.com/api/drive/public/tok%2F1?password=p%40ss'
    )
  })

  it('未提供密码时不附加查询串', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 200, msg: 'ok', data: meta }))

    await driveApi.getPublicShare('tok-1')

    expect(fetchMock).toHaveBeenCalledWith(
      'https://api.example.com/api/drive/public/tok-1'
    )
  })

  it('非 200 响应抛出携带服务端文案的 ApiError', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 403, msg: 'bad password', data: null }, 403))

    await expect(driveApi.getPublicShare('tok-1', 'wrong')).rejects.toMatchObject({
      name: 'ApiError',
      code: 403,
      msg: 'bad password',
    })
  })

  it('响应成功但缺少 data 时抛出 ApiError', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 200, msg: 'ok', data: null }))

    await expect(driveApi.getPublicShare('tok-1')).rejects.toBeInstanceOf(ApiError)
  })

  it('网络失败向上抛出供页面展示', async () => {
    fetchMock.mockRejectedValue(new Error('network down'))

    await expect(driveApi.getPublicShare('tok-1')).rejects.toThrow('network down')
  })

  it('下载地址编码 token 并透传密码', () => {
    expect(driveApi.getPublicShareDownloadUrl('tok/1', 'p@ss')).toBe(
      'https://api.example.com/api/drive/public/tok%2F1/download?password=p%40ss'
    )
    expect(driveApi.getPublicShareDownloadUrl('tok-1')).toBe(
      'https://api.example.com/api/drive/public/tok-1/download'
    )
  })
})
