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

import { describe, expect, it } from 'vitest'
import {
  buildA2aAuthPayload,
  buildA2aCreateParams,
  buildA2aUpdateParams,
  validateA2aBaseFields,
  type A2aFormFields,
  type A2aTranslate,
} from './a2a-form-model'

/** 测试用翻译函数: 带参数时把参数拼进结果, 便于断言插值内容 */
const t: A2aTranslate = (key, params) =>
  params ? `${key}:${JSON.stringify(params)}` : key

/** 构造合法的基础表单字段 */
function makeFields(overrides: Partial<A2aFormFields> = {}): A2aFormFields {
  return {
    baseUrl: 'https://example.com/a2a',
    category: 'system',
    platformName: '',
    enabled: true,
    authScheme: 'none',
    authTokenHeader: '',
    authToken: '',
    apiKey: '',
    staticHeaders: '',
    authDirty: false,
    ...overrides,
  }
}

describe('validateA2aBaseFields', () => {
  it('Base URL 为空或仅空白时返回 urlRequired', () => {
    expect(validateA2aBaseFields(makeFields({ baseUrl: '' }))).toBe(
      'admin.integrations.a2a.form.urlRequired',
    )
    expect(validateA2aBaseFields(makeFields({ baseUrl: '   ' }))).toBe(
      'admin.integrations.a2a.form.urlRequired',
    )
  })

  it('Base URL 与平台名称同时缺失时优先返回 urlRequired', () => {
    expect(
      validateA2aBaseFields(
        makeFields({ baseUrl: '', category: 'platform', platformName: '' }),
      ),
    ).toBe('admin.integrations.a2a.form.urlRequired')
  })

  it('平台类别缺少平台名称时返回 platformNameRequired', () => {
    expect(
      validateA2aBaseFields(makeFields({ category: 'platform', platformName: '  ' })),
    ).toBe('admin.integrations.a2a.form.platformNameRequired')
  })

  it('系统类别不要求平台名称, 合法输入返回 null', () => {
    expect(validateA2aBaseFields(makeFields())).toBeNull()
    expect(
      validateA2aBaseFields(makeFields({ category: 'platform', platformName: 'OpenAI' })),
    ).toBeNull()
  })
})

describe('buildA2aAuthPayload', () => {
  it('未改动鉴权时不校验凭证且不生成凭证字段', () => {
    const result = buildA2aAuthPayload(
      makeFields({
        authScheme: 'bearer_token',
        authToken: '',
        authTokenHeader: '  X-Api-Key  ',
      }),
      false,
      t,
    )
    expect(result).toEqual({
      ok: true,
      payload: {
        auth_scheme: 'bearer_token',
        auth_token_header: 'X-Api-Key',
        auth_config: {},
      },
    })
  })

  it('auth_token_header 为空白时归为 undefined', () => {
    const result = buildA2aAuthPayload(makeFields({ authTokenHeader: '   ' }), true, t)
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.payload.auth_token_header).toBeUndefined()
    }
  })

  it('none 策略生成空 auth_config', () => {
    expect(buildA2aAuthPayload(makeFields(), true, t)).toEqual({
      ok: true,
      payload: {
        auth_scheme: 'none',
        auth_token_header: undefined,
        auth_config: {},
      },
    })
  })

  it('bearer_token 策略校验必填并去除 token 首尾空白', () => {
    expect(
      buildA2aAuthPayload(makeFields({ authScheme: 'bearer_token', authToken: '  ' }), true, t),
    ).toEqual({
      ok: false,
      error: { key: 'admin.integrations.a2a.form.bearerTokenRequired' },
    })

    expect(
      buildA2aAuthPayload(
        makeFields({ authScheme: 'bearer_token', authToken: '  secret-token  ' }),
        true,
        t,
      ),
    ).toEqual({
      ok: true,
      payload: {
        auth_scheme: 'bearer_token',
        auth_token_header: undefined,
        auth_config: { token: 'secret-token' },
      },
    })
  })

  it('api_key 策略校验必填并去除密钥首尾空白', () => {
    expect(
      buildA2aAuthPayload(makeFields({ authScheme: 'api_key', apiKey: '' }), true, t),
    ).toEqual({
      ok: false,
      error: { key: 'admin.integrations.a2a.form.apiKeyRequired' },
    })

    expect(
      buildA2aAuthPayload(
        makeFields({
          authScheme: 'api_key',
          apiKey: '  sk-123  ',
          authTokenHeader: 'X-Api-Key',
        }),
        true,
        t,
      ),
    ).toEqual({
      ok: true,
      payload: {
        auth_scheme: 'api_key',
        auth_token_header: 'X-Api-Key',
        auth_config: { api_key: 'sk-123' },
      },
    })
  })

  it('static_headers 空文本或空对象返回 headersEmpty', () => {
    const emptyText = buildA2aAuthPayload(
      makeFields({ authScheme: 'static_headers', staticHeaders: '' }),
      true,
      t,
    )
    expect(emptyText).toEqual({
      ok: false,
      error: { key: 'admin.integrations.a2a.form.headersEmpty' },
    })

    const emptyObject = buildA2aAuthPayload(
      makeFields({ authScheme: 'static_headers', staticHeaders: '{}' }),
      true,
      t,
    )
    expect(emptyObject).toEqual({
      ok: false,
      error: { key: 'admin.integrations.a2a.form.headersEmpty' },
    })
  })

  it('static_headers 非对象值按 headersNotObject 文案上报格式错误', () => {
    for (const raw of ['[]', '"text"', 'null', '123']) {
      expect(
        buildA2aAuthPayload(
          makeFields({ authScheme: 'static_headers', staticHeaders: raw }),
          true,
          t,
        ),
      ).toEqual({
        ok: false,
        error: {
          key: 'admin.integrations.a2a.form.headersInvalidJson',
          params: { message: 'admin.integrations.a2a.form.headersNotObject' },
        },
      })
    }
  })

  it('static_headers 非法 JSON 返回解析错误消息', () => {
    const result = buildA2aAuthPayload(
      makeFields({ authScheme: 'static_headers', staticHeaders: '{bad' }),
      true,
      t,
    )
    expect(result.ok).toBe(false)
    if (!result.ok) {
      expect(result.error.key).toBe('admin.integrations.a2a.form.headersInvalidJson')
      expect(typeof result.error.params?.message).toBe('string')
      expect(result.error.params?.message).not.toBe('')
    }
  })

  it('static_headers 合法对象写入 auth_config.headers', () => {
    expect(
      buildA2aAuthPayload(
        makeFields({
          authScheme: 'static_headers',
          staticHeaders: '{"Authorization":"Bearer xxx"}',
        }),
        true,
        t,
      ),
    ).toEqual({
      ok: true,
      payload: {
        auth_scheme: 'static_headers',
        auth_token_header: undefined,
        auth_config: { headers: { Authorization: 'Bearer xxx' } },
      },
    })
  })
})

describe('buildA2aUpdateParams', () => {
  const authPayload = {
    auth_scheme: 'bearer_token' as const,
    auth_token_header: 'X-Token',
    auth_config: { token: 'secret' },
  }

  it('改动鉴权时携带鉴权字段, 保留原始 base_url 与未裁剪平台名', () => {
    expect(
      buildA2aUpdateParams(
        makeFields({
          baseUrl: ' https://example.com/a2a ',
          category: 'platform',
          platformName: ' OpenAI ',
          enabled: false,
        }),
        authPayload,
        true,
      ),
    ).toEqual({
      base_url: ' https://example.com/a2a ',
      category: 'platform',
      platform_name: ' OpenAI ',
      enabled: false,
      ...authPayload,
    })
  })

  it('未改动鉴权时省略鉴权字段, 系统类别不带平台名', () => {
    const params = buildA2aUpdateParams(makeFields({ enabled: false }), authPayload, false)
    expect(params).toEqual({
      base_url: 'https://example.com/a2a',
      category: 'system',
      platform_name: undefined,
      enabled: false,
    })
    expect('auth_scheme' in params).toBe(false)
    expect('auth_token_header' in params).toBe(false)
    expect('auth_config' in params).toBe(false)
  })
})

describe('buildA2aCreateParams', () => {
  it('始终携带鉴权载荷, 平台类别附带平台名', () => {
    const authPayload = {
      auth_scheme: 'none' as const,
      auth_token_header: undefined,
      auth_config: {},
    }
    expect(
      buildA2aCreateParams(
        makeFields({ category: 'platform', platformName: 'OpenAI', enabled: false }),
        authPayload,
      ),
    ).toEqual({
      base_url: 'https://example.com/a2a',
      category: 'platform',
      platform_name: 'OpenAI',
      enabled: false,
      ...authPayload,
    })
  })

  it('系统类别不带平台名', () => {
    const params = buildA2aCreateParams(makeFields({ platformName: 'ignored' }), {
      auth_scheme: 'none',
      auth_token_header: undefined,
      auth_config: {},
    })
    expect(params.category).toBe('system')
    expect(params.platform_name).toBeUndefined()
  })
})
