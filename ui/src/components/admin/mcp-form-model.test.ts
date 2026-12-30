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
import type { AdminMCPServer, McpToolInfo } from '@/lib/api/types'
import {
  buildMcpCreateParams,
  buildMcpUpdateParams,
  createMcpFormFields,
  filterWhitelistByTools,
  validateMcpBaseFields,
  validateMcpStabilityFields,
  type McpFormFields,
} from './mcp-form-model'

/** 测试用服务工具列表 */
const tools: McpToolInfo[] = [
  { name: 'a', description: '' },
  { name: 'b', description: '' },
]

/** 构造合法的基础表单字段 */
function makeFields(overrides: Partial<McpFormFields> = {}): McpFormFields {
  return {
    serverName: 'demo-mcp',
    url: 'https://example.com/mcp',
    transport: 'streamable_http',
    description: 'desc',
    category: 'system',
    platformName: '',
    enabled: true,
    cacheableTools: ['a'],
    idempotentTools: ['b'],
    invokeTimeout: '',
    maxConcurrency: '',
    ...overrides,
  }
}

/** 构造管理端 MCP 服务记录 */
function makeServer(overrides: Partial<AdminMCPServer> = {}): AdminMCPServer {
  return {
    server_name: 'demo-mcp',
    transport: 'sse',
    enabled: false,
    description: 'desc',
    url: 'https://example.com/sse',
    category: 'platform',
    platform_name: 'OpenAI',
    tools: [],
    cacheable_tools: ['a'],
    idempotent_tools: ['b'],
    invoke_timeout: 30,
    max_concurrency: 4,
    authorized_user_count: 0,
    ...overrides,
  }
}

describe('filterWhitelistByTools', () => {
  it('工具列表不可用时原样返回白名单', () => {
    expect(filterWhitelistByTools(['a', 'x'], null)).toEqual(['a', 'x'])
  })

  it('仅保留服务实际提供的工具', () => {
    expect(filterWhitelistByTools(['a', 'x', 'b'], tools)).toEqual(['a', 'b'])
  })
})

describe('createMcpFormFields', () => {
  it('新增时返回默认值', () => {
    expect(createMcpFormFields(null)).toEqual({
      serverName: '',
      url: '',
      transport: 'streamable_http',
      description: '',
      category: 'system',
      platformName: '',
      enabled: true,
      cacheableTools: [],
      idempotentTools: [],
      invokeTimeout: '',
      maxConcurrency: '',
    })
  })

  it('编辑时回显服务字段并将 null 稳定性字段转为空串', () => {
    expect(createMcpFormFields(makeServer())).toEqual({
      serverName: 'demo-mcp',
      url: 'https://example.com/sse',
      transport: 'sse',
      description: 'desc',
      category: 'platform',
      platformName: 'OpenAI',
      enabled: false,
      cacheableTools: ['a'],
      idempotentTools: ['b'],
      invokeTimeout: '30',
      maxConcurrency: '4',
    })

    const nullLimits = createMcpFormFields(makeServer({ invoke_timeout: null, max_concurrency: null }))
    expect(nullLimits.invokeTimeout).toBe('')
    expect(nullLimits.maxConcurrency).toBe('')
  })

  it('非 sse 传输统一归为 streamable_http 默认值', () => {
    expect(createMcpFormFields(makeServer({ transport: 'stdio' })).transport).toBe(
      'streamable_http',
    )
  })
})

describe('validateMcpBaseFields', () => {
  it('服务名为空或仅空白时返回 nameRequired', () => {
    expect(validateMcpBaseFields(makeFields({ serverName: '' }))).toBe(
      'admin.integrations.mcp.form.nameRequired',
    )
    expect(validateMcpBaseFields(makeFields({ serverName: '   ' }))).toBe(
      'admin.integrations.mcp.form.nameRequired',
    )
  })

  it('服务名含非法字符时返回 nameInvalid', () => {
    expect(validateMcpBaseFields(makeFields({ serverName: '中文名' }))).toBe(
      'admin.integrations.mcp.form.nameInvalid',
    )
    expect(validateMcpBaseFields(makeFields({ serverName: 'bad name' }))).toBe(
      'admin.integrations.mcp.form.nameInvalid',
    )
  })

  it('校验顺序为 nameRequired → nameInvalid → urlRequired → platformNameRequired', () => {
    expect(
      validateMcpBaseFields(
        makeFields({ serverName: '', url: '', category: 'platform', platformName: '' }),
      ),
    ).toBe('admin.integrations.mcp.form.nameRequired')
    expect(
      validateMcpBaseFields(
        makeFields({ serverName: 'bad!', url: '', category: 'platform', platformName: '' }),
      ),
    ).toBe('admin.integrations.mcp.form.nameInvalid')
    expect(
      validateMcpBaseFields(
        makeFields({ url: '  ', category: 'platform', platformName: '' }),
      ),
    ).toBe('admin.integrations.mcp.form.urlRequired')
    expect(
      validateMcpBaseFields(makeFields({ category: 'platform', platformName: '  ' })),
    ).toBe('admin.integrations.mcp.form.platformNameRequired')
  })

  it('合法输入返回 null, 系统类别不要求平台名称', () => {
    expect(validateMcpBaseFields(makeFields())).toBeNull()
    expect(
      validateMcpBaseFields(makeFields({ category: 'platform', platformName: 'OpenAI' })),
    ).toBeNull()
  })
})

describe('validateMcpStabilityFields', () => {
  it('空串归为 null(平台默认)', () => {
    expect(validateMcpStabilityFields('', '')).toEqual({
      ok: true,
      invokeTimeout: null,
      maxConcurrency: null,
    })
    expect(validateMcpStabilityFields('  ', '  ')).toEqual({
      ok: true,
      invokeTimeout: null,
      maxConcurrency: null,
    })
  })

  it('边界值合法', () => {
    expect(validateMcpStabilityFields('1', '1')).toEqual({
      ok: true,
      invokeTimeout: 1,
      maxConcurrency: 1,
    })
    expect(validateMcpStabilityFields('3600', '64')).toEqual({
      ok: true,
      invokeTimeout: 3600,
      maxConcurrency: 64,
    })
  })

  it('超时非法时返回 timeoutInvalid 且优先于并发校验', () => {
    for (const raw of ['0', '3601', '1.5', 'abc']) {
      expect(validateMcpStabilityFields(raw, '999')).toEqual({
        ok: false,
        error: 'admin.integrations.mcp.form.timeoutInvalid',
      })
    }
  })

  it('并发非法时返回 concurrencyInvalid', () => {
    for (const raw of ['0', '65', '2.5', 'abc']) {
      expect(validateMcpStabilityFields('30', raw)).toEqual({
        ok: false,
        error: 'admin.integrations.mcp.form.concurrencyInvalid',
      })
    }
  })
})

describe('buildMcpUpdateParams', () => {
  const stability = { invokeTimeout: 30, maxConcurrency: 4 }

  it('过滤白名单并按平台类别附带平台名', () => {
    expect(
      buildMcpUpdateParams(
        makeFields({
          url: ' https://example.com/sse ',
          description: ' raw ',
          transport: 'sse',
          category: 'platform',
          platformName: ' OpenAI ',
          enabled: false,
          cacheableTools: ['a', 'x'],
          idempotentTools: ['x', 'b'],
        }),
        stability,
        tools,
      ),
    ).toEqual({
      url: ' https://example.com/sse ',
      transport: 'sse',
      description: ' raw ',
      category: 'platform',
      platform_name: ' OpenAI ',
      enabled: false,
      cacheable_tools: ['a'],
      idempotent_tools: ['b'],
      invoke_timeout: 30,
      max_concurrency: 4,
    })
  })

  it('系统类别不带平台名且不含 server_name', () => {
    const params = buildMcpUpdateParams(
      makeFields({ category: 'system', platformName: 'ignored', invokeTimeout: '', maxConcurrency: '' }),
      { invokeTimeout: null, maxConcurrency: null },
      tools,
    )
    expect(params.platform_name).toBeUndefined()
    expect('server_name' in params).toBe(false)
    expect(params.invoke_timeout).toBeNull()
    expect(params.max_concurrency).toBeNull()
  })

  it('工具列表不可用时保留原始白名单', () => {
    const params = buildMcpUpdateParams(
      makeFields({ cacheableTools: ['a', 'x'], idempotentTools: ['b', 'y'] }),
      stability,
      null,
    )
    expect(params.cacheable_tools).toEqual(['a', 'x'])
    expect(params.idempotent_tools).toEqual(['b', 'y'])
  })
})

describe('buildMcpCreateParams', () => {
  const stability = { invokeTimeout: null, maxConcurrency: 8 }

  it('携带原始 server_name 与平台名', () => {
    expect(
      buildMcpCreateParams(
        makeFields({
          serverName: ' new-mcp ',
          category: 'platform',
          platformName: 'OpenAI',
          enabled: false,
          cacheableTools: ['x', 'a'],
          idempotentTools: ['b', 'y'],
        }),
        stability,
        tools,
      ),
    ).toEqual({
      server_name: ' new-mcp ',
      url: 'https://example.com/mcp',
      transport: 'streamable_http',
      description: 'desc',
      category: 'platform',
      platform_name: 'OpenAI',
      enabled: false,
      cacheable_tools: ['a'],
      idempotent_tools: ['b'],
      invoke_timeout: null,
      max_concurrency: 8,
    })
  })

  it('系统类别不带平台名', () => {
    const params = buildMcpCreateParams(
      makeFields({ platformName: 'ignored' }),
      stability,
      tools,
    )
    expect(params.category).toBe('system')
    expect(params.platform_name).toBeUndefined()
  })
})
