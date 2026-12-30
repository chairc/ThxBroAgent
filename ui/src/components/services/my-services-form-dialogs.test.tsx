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

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { UserA2AServer, UserMCPServer } from '@/lib/api/types'
import { A2aServiceDialog, McpServiceDialog } from './my-services-form-dialogs'

const mocks = vi.hoisted(() => ({
  createMcp: vi.fn(),
  updateMcp: vi.fn(),
  createA2a: vi.fn(),
  updateA2a: vi.fn(),
  toastSuccess: vi.fn(),
  toastError: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('sonner', () => ({
  toast: { success: mocks.toastSuccess, error: mocks.toastError },
}))

vi.mock('@/lib/api', () => ({
  userServiceApi: {
    createMCPServer: mocks.createMcp,
    updateMCPServer: mocks.updateMcp,
    createA2AServer: mocks.createA2a,
    updateA2AServer: mocks.updateA2a,
  },
}))

const baseMcp: UserMCPServer = {
  server_name: 'demo-mcp',
  transport: 'sse',
  enabled: true,
  description: 'demo desc',
  url: 'https://example.com/mcp',
  auth_scheme: 'static_headers',
  auth_configured: true,
  headers_masked: { Authorization: 'Bearer ****', 'X-Test': '1' },
  invoke_timeout: null,
  max_concurrency: null,
}

const baseA2a: UserA2AServer = {
  id: 'a2a-1',
  base_url: 'https://example.com',
  name: 'demo-a2a',
  enabled: true,
  auth_scheme: 'bearer_token',
  auth_configured: true,
  auth_config_masked: { token: 'tok-***' },
}

/** 在中文 locale 下渲染弹窗 */
function wrap(node: React.ReactNode) {
  return render(<I18nProvider initialLocale="zh-CN">{node}</I18nProvider>)
}

describe('McpServiceDialog', () => {
  beforeEach(() => {
    mocks.createMcp.mockReset().mockResolvedValue({})
    mocks.updateMcp.mockReset().mockResolvedValue({})
    mocks.toastSuccess.mockReset()
    mocks.toastError.mockReset()
  })

  it('新建时保存需名称与 URL 齐备,提交裁剪后的字段并刷新', async () => {
    const onClose = vi.fn()
    const onSaved = vi.fn().mockResolvedValue(undefined)
    wrap(<McpServiceDialog editing={null} canWrite onClose={onClose} onSaved={onSaved} />)

    expect(screen.getByText('新增MCP服务')).toBeInTheDocument()
    const saveButton = screen.getByRole('button', { name: '保存' })
    expect(saveButton).toBeDisabled()

    fireEvent.change(screen.getByLabelText('服务名'), { target: { value: ' my-mcp ' } })
    fireEvent.change(screen.getByLabelText('服务URL'), {
      target: { value: ' https://example.com/mcp ' },
    })
    expect(saveButton).not.toBeDisabled()
    fireEvent.click(saveButton)

    await waitFor(() =>
      expect(mocks.createMcp).toHaveBeenCalledWith({
        server_name: 'my-mcp',
        url: 'https://example.com/mcp',
        description: '',
        transport: 'streamable_http',
        auth_scheme: 'none',
        headers: undefined,
      })
    )
    expect(mocks.toastSuccess).toHaveBeenCalledWith('MCP服务已创建')
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onSaved).toHaveBeenCalledTimes(1)
  })

  it('编辑时回填服务名、脱敏请求头并按 static_headers 提交', async () => {
    const onClose = vi.fn()
    const onSaved = vi.fn().mockResolvedValue(undefined)
    wrap(<McpServiceDialog editing={baseMcp} canWrite onClose={onClose} onSaved={onSaved} />)

    expect(screen.getByText('编辑MCP服务')).toBeInTheDocument()
    const nameInput = screen.getByLabelText('服务名')
    expect(nameInput).toHaveValue('demo-mcp')
    expect(nameInput).toBeDisabled()
    expect(screen.getByLabelText('请求头(每行 Key: Value)')).toHaveValue(
      'Authorization: Bearer ****\nX-Test: 1',
    )

    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() =>
      expect(mocks.updateMcp).toHaveBeenCalledWith('demo-mcp', {
        url: 'https://example.com/mcp',
        description: 'demo desc',
        transport: 'sse',
        auth_scheme: 'static_headers',
        headers: { Authorization: 'Bearer ****', 'X-Test': '1' },
      })
    )
    expect(mocks.toastSuccess).toHaveBeenCalledWith('MCP服务已更新')
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onSaved).toHaveBeenCalledTimes(1)
  })

  it('保存失败提示错误信息且不关闭弹窗', async () => {
    mocks.createMcp.mockRejectedValue(new Error('boom'))
    const onClose = vi.fn()
    const onSaved = vi.fn().mockResolvedValue(undefined)
    wrap(<McpServiceDialog editing={null} canWrite onClose={onClose} onSaved={onSaved} />)

    fireEvent.change(screen.getByLabelText('服务名'), { target: { value: 'my-mcp' } })
    fireEvent.change(screen.getByLabelText('服务URL'), {
      target: { value: 'https://example.com/mcp' },
    })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.toastError).toHaveBeenCalledWith('boom'))
    expect(onClose).not.toHaveBeenCalled()
    expect(onSaved).not.toHaveBeenCalled()
    await waitFor(() =>
      expect(screen.getByRole('button', { name: '保存' })).not.toBeDisabled()
    )
  })

  it('无写权限时不发起保存请求', async () => {
    const onClose = vi.fn()
    wrap(
      <McpServiceDialog
        editing={baseMcp}
        canWrite={false}
        onClose={onClose}
        onSaved={vi.fn()}
      />
    )

    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    await Promise.resolve()
    expect(mocks.updateMcp).not.toHaveBeenCalled()
    expect(onClose).not.toHaveBeenCalled()
  })

  it('取消按钮触发关闭回调', () => {
    const onClose = vi.fn()
    wrap(<McpServiceDialog editing={null} canWrite onClose={onClose} onSaved={vi.fn()} />)

    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})

describe('A2aServiceDialog', () => {
  beforeEach(() => {
    mocks.createA2a.mockReset().mockResolvedValue({})
    mocks.updateA2a.mockReset().mockResolvedValue({})
    mocks.toastSuccess.mockReset()
    mocks.toastError.mockReset()
  })

  it('新建默认 bearer_token 并以凭证构造 auth_config', async () => {
    const onClose = vi.fn()
    const onSaved = vi.fn().mockResolvedValue(undefined)
    wrap(<A2aServiceDialog editing={null} canWrite onClose={onClose} onSaved={onSaved} />)

    expect(screen.getByText('新增A2A服务')).toBeInTheDocument()
    const saveButton = screen.getByRole('button', { name: '保存' })
    expect(saveButton).toBeDisabled()

    fireEvent.change(screen.getByLabelText('服务URL'), {
      target: { value: ' https://example.com/a2a ' },
    })
    fireEvent.change(screen.getByLabelText('凭证'), { target: { value: 'secret-token' } })
    expect(saveButton).not.toBeDisabled()
    fireEvent.click(saveButton)

    await waitFor(() =>
      expect(mocks.createA2a).toHaveBeenCalledWith({
        base_url: 'https://example.com/a2a',
        auth_scheme: 'bearer_token',
        auth_token_header: undefined,
        auth_config: { token: 'secret-token' },
      })
    )
    expect(mocks.toastSuccess).toHaveBeenCalledWith('A2A服务已创建')
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(onSaved).toHaveBeenCalledTimes(1)
  })

  it('编辑 static_headers 时回填请求头文本并按请求头提交', async () => {
    const server: UserA2AServer = {
      ...baseA2a,
      auth_scheme: 'static_headers',
      auth_config_masked: {
        'headers.Authorization': 'Bearer ****',
        'headers.X-Test': '1',
      },
    }
    const onClose = vi.fn()
    wrap(<A2aServiceDialog editing={server} canWrite onClose={onClose} onSaved={vi.fn()} />)

    expect(screen.getByText('编辑A2A服务')).toBeInTheDocument()
    expect(screen.getByLabelText('请求头(每行 Key: Value)')).toHaveValue(
      'Authorization: Bearer ****\nX-Test: 1',
    )
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() =>
      expect(mocks.updateA2a).toHaveBeenCalledWith('a2a-1', {
        base_url: 'https://example.com',
        auth_scheme: 'static_headers',
        auth_token_header: undefined,
        auth_config: {
          headers: { Authorization: 'Bearer ****', 'X-Test': '1' },
        },
      })
    )
    expect(mocks.toastSuccess).toHaveBeenCalledWith('A2A服务已更新')
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('编辑 api_key 时回填令牌头与脱敏凭证', async () => {
    const server: UserA2AServer = {
      ...baseA2a,
      auth_scheme: 'api_key',
      auth_token_header: 'X-API-Key',
      auth_config_masked: { api_key: 'key-***' },
    }
    wrap(<A2aServiceDialog editing={server} canWrite onClose={vi.fn()} onSaved={vi.fn()} />)

    expect(screen.getByLabelText('令牌头名(默认 X-API-Key)')).toHaveValue('X-API-Key')
    expect(screen.getByLabelText('凭证')).toHaveValue('key-***')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() =>
      expect(mocks.updateA2a).toHaveBeenCalledWith('a2a-1', {
        base_url: 'https://example.com',
        auth_scheme: 'api_key',
        auth_token_header: 'X-API-Key',
        auth_config: { api_key: 'key-***' },
      })
    )
  })

  it('编辑 bearer_token 时回填脱敏凭证并可清空令牌头', async () => {
    wrap(<A2aServiceDialog editing={baseA2a} canWrite onClose={vi.fn()} onSaved={vi.fn()} />)

    expect(screen.getByLabelText('凭证')).toHaveValue('tok-***')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() =>
      expect(mocks.updateA2a).toHaveBeenCalledWith('a2a-1', {
        base_url: 'https://example.com',
        auth_scheme: 'bearer_token',
        auth_token_header: undefined,
        auth_config: { token: 'tok-***' },
      })
    )
  })

  it('保存失败回退使用创建失败文案', async () => {
    mocks.createA2a.mockRejectedValue(new Error('network down'))
    const onClose = vi.fn()
    wrap(<A2aServiceDialog editing={null} canWrite onClose={onClose} onSaved={vi.fn()} />)

    fireEvent.change(screen.getByLabelText('服务URL'), {
      target: { value: 'https://example.com' },
    })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.toastError).toHaveBeenCalledWith('network down'))
    expect(onClose).not.toHaveBeenCalled()
  })
})
