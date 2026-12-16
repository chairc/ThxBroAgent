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
import { PanelCustomModel } from './panel-custom-model'
import { I18nProvider } from '@/i18n/provider'
import { readFavoriteModelIds } from '@/lib/chat/model-selection'
import type { ChatModelCatalog, PersonalLLMModel } from '@/lib/api/types'

const mocks = vi.hoisted(() => ({
  listMyModels: vi.fn(),
  listChatModels: vi.fn(),
  createMyModel: vi.fn(),
  updateMyModel: vi.fn(),
  deleteMyModel: vi.fn(),
  setMyModelDefault: vi.fn(),
  setMyModelEnabled: vi.fn(),
  testMyModel: vi.fn(),
}))

vi.mock('@/lib/api', () => ({ modelApi: mocks }))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 已有个人模型基线 */
const existingModel: PersonalLLMModel = {
  id: 'm1',
  display_name: '我的模型',
  provider: 'openai',
  base_url: 'https://api.example.com/v1',
  model_name: 'my-model',
  api_key_hint: '****abcd',
  context_window: 128000,
  max_output_tokens: 4096,
  supports_vision: 'auto',
  supports_tools: true,
  supports_thinking: false,
  is_default: true,
  enabled: true,
  health_status: 'healthy',
  health_checked_at: null,
  health_error: null,
  params: { temperature: 0.3 },
  created_at: null,
  updated_at: null,
}

/** 官方模型目录基线(两项官方, 无个人) */
function catalogWithOfficial(count: number): ChatModelCatalog {
  return {
    official: Array.from({ length: count }, (_, index) => ({
      id: `o${index + 1}`,
      scope: 'official',
      display_name: `官方 ${index + 1}`,
      provider: 'openai',
      model_name: `official-${index + 1}`,
      supports_vision: true,
      supports_tools: true,
      health_status: 'healthy',
      is_default: index === 0,
      quota: null,
    })),
    personal: [],
    default_model_id: count > 0 ? 'o1' : null,
  }
}

/** 渲染自定义模型面板(i18n 使用中文译文, 便于按文案断言) */
function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <PanelCustomModel />
    </I18nProvider>,
  )
}

/** 在编辑抽屉内按标签填写输入框 */
function fillField(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

describe('PanelCustomModel', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset())
    window.localStorage.clear()
    mocks.listMyModels.mockResolvedValue({ models: [] })
    mocks.listChatModels.mockResolvedValue(catalogWithOfficial(2))
    mocks.createMyModel.mockResolvedValue(existingModel)
    mocks.deleteMyModel.mockResolvedValue(undefined)
    mocks.testMyModel.mockResolvedValue({
      success: true,
      message: 'ok',
      latency_ms: 42,
    })
  })

  it('无个人模型时展示空状态与官方模型数量提示', async () => {
    renderPanel()

    expect(await screen.findByText('还没有自定义模型')).toBeInTheDocument()
    expect(screen.getByText('对话中已有 2 个官方模型可用。')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '查看官方模型' })).toBeInTheDocument()
  })

  it('查看官方模型就地展开只读列表', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '查看官方模型' }))

    expect(screen.getByText('官方 1')).toBeInTheDocument()
    expect(screen.getByText('官方 2')).toBeInTheDocument()
    expect(screen.getAllByText('免费')).toHaveLength(2)
  })

  it('新建时校验必填项与密钥', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '新增模型' }))
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect(screen.getByText('请填写显示名称')).toBeInTheDocument()

    fillField('显示名称', '测试模型')
    fillField('Base URL', 'https://api.example.com/v1')
    fillField('模型名', 'test-model')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    expect(screen.getByText('请填写 API 密钥')).toBeInTheDocument()
    expect(mocks.createMyModel).not.toHaveBeenCalled()
  })

  it('填写完整后保存并刷新列表', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '新增模型' }))
    fillField('显示名称', '测试模型')
    fillField('Base URL', 'https://api.example.com/v1')
    fillField('模型名', 'test-model')
    fillField('API 密钥', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => {
      expect(mocks.createMyModel).toHaveBeenCalledWith(
        expect.objectContaining({
          display_name: '测试模型',
          provider: 'openai',
          base_url: 'https://api.example.com/v1',
          model_name: 'test-model',
          api_key: 'sk-test',
          supports_vision: 'auto',
          supports_tools: true,
          supports_thinking: true,
          enabled: true,
        }),
      )
    })
    await waitFor(() => expect(mocks.listMyModels).toHaveBeenCalledTimes(2))
  })

  it('切换接入协议后自动填充预设地址并按所选协议保存', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '新增模型' }))
    fireEvent.click(screen.getByLabelText('接入协议'))
    fireEvent.click(screen.getByText('anthropic'))

    expect(screen.getByLabelText('接入协议')).toHaveTextContent('anthropic')
    expect(screen.getByLabelText('Base URL')).toHaveValue('https://api.anthropic.com/v1')

    fillField('显示名称', 'Claude')
    fillField('模型名', 'claude-sonnet-4')
    fillField('API 密钥', 'sk-ant')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => {
      expect(mocks.createMyModel).toHaveBeenCalledWith(
        expect.objectContaining({
          provider: 'anthropic',
          base_url: 'https://api.anthropic.com/v1',
        }),
      )
    })
  })

  it('测试连接展示成功结果', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '新增模型' }))
    fillField('Base URL', 'https://api.example.com/v1')
    fillField('模型名', 'test-model')
    fillField('API 密钥', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: '测试连接' }))

    expect(await screen.findByText('连接成功，耗时 42 毫秒')).toBeInTheDocument()
    expect(mocks.testMyModel).toHaveBeenCalledWith(
      expect.objectContaining({ base_url: 'https://api.example.com/v1', api_key: 'sk-test' }),
    )
  })

  it('编辑已有模型时密钥留空可复用已保存密钥测试连接', async () => {
    mocks.listMyModels.mockResolvedValue({ models: [existingModel] })
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「我的模型」' }))
    fireEvent.click(screen.getByRole('button', { name: '测试连接' }))

    expect((await screen.findAllByText('连接成功，耗时 42 毫秒')).length).toBeGreaterThan(0)
    expect(mocks.testMyModel).toHaveBeenCalledWith(
      expect.objectContaining({ model_id: 'm1', base_url: 'https://api.example.com/v1' }),
    )
    expect(mocks.testMyModel.mock.calls[0][0]).not.toHaveProperty('api_key')
  })

  it('能力区直接展示思考强度', async () => {
    mocks.listMyModels.mockResolvedValue({ models: [existingModel] })
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「我的模型」' }))

    // 无需展开「高级」即可看到并回填当前强度
    expect(screen.getByLabelText('思考强度')).toHaveTextContent('高')
  })

  it('星标切换收藏并写入本机', async () => {
    mocks.listMyModels.mockResolvedValue({ models: [existingModel] })
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '收藏「我的模型」' }))

    expect(screen.getByRole('button', { name: '取消收藏「我的模型」' })).toBeInTheDocument()
    expect(readFavoriteModelIds()).toEqual(['m1'])
  })

  it('删除需二次确认后调用删除接口', async () => {
    mocks.listMyModels.mockResolvedValue({ models: [existingModel] })
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '删除「我的模型」' }))
    expect(screen.getByText('确认删除「我的模型」？删除后无法恢复。')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '删除' }))

    await waitFor(() => expect(mocks.deleteMyModel).toHaveBeenCalledWith('m1'))
  })
})
