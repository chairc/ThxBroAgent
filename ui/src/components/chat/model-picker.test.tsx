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
import { ModelPicker } from './model-picker'
import { I18nProvider } from '@/i18n/provider'
import {
  MODEL_CATALOG_CHANGED_EVENT,
  writeFavoriteModelIds,
} from '@/lib/chat/model-selection'
import type { ChatModelCatalog } from '@/lib/api/types'

const mocks = vi.hoisted(() => ({
  listChatModels: vi.fn(),
}))

vi.mock('@/lib/api', () => ({ modelApi: mocks }))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 模型目录基线: 健康官方 / 巡检失败 / 配额耗尽 / 个人模型 */
const catalog: ChatModelCatalog = {
  official: [
    {
      id: 'o1',
      scope: 'official',
      display_name: '官方 A',
      provider: 'openai',
      model_name: 'official-a',
      supports_vision: true,
      supports_tools: true,
      health_status: 'healthy',
      is_default: true,
      credit_multiplier: 0,
      quota: {
        daily_request_limit: 100,
        daily_token_limit: 10000,
        used_requests: 3,
        used_tokens: 300,
      },
    },
    {
      id: 'o2',
      scope: 'official',
      display_name: '官方 B',
      provider: 'openai',
      model_name: 'official-b',
      supports_vision: false,
      supports_tools: true,
      health_status: 'unhealthy',
      is_default: false,
      credit_multiplier: 0,
      quota: null,
    },
    {
      id: 'o3',
      scope: 'official',
      display_name: '官方 C',
      provider: 'openai',
      model_name: 'official-c',
      supports_vision: false,
      supports_tools: true,
      health_status: 'healthy',
      is_default: false,
      credit_multiplier: 1.5,
      quota: {
        daily_request_limit: 10,
        daily_token_limit: 0,
        used_requests: 10,
        used_tokens: 5,
      },
    },
  ],
  personal: [
    {
      id: 'p1',
      scope: 'personal',
      display_name: '个人模型',
      provider: 'anthropic',
      model_name: 'personal-a',
      supports_vision: true,
      supports_tools: true,
      health_status: 'healthy',
      is_default: false,
      credit_multiplier: 1,
    },
  ],
  default_model_id: 'o1',
}

/** 渲染选择器(i18n 使用中文译文) */
function renderPicker(
  props: Partial<{ value: string | null; onChange: (id: string | null) => void; onConfigure: () => void }> = {},
) {
  const onChange = props.onChange ?? vi.fn()
  const onConfigure = props.onConfigure ?? vi.fn()
  render(
    <I18nProvider initialLocale="zh-CN">
      <ModelPicker value={props.value ?? null} onChange={onChange} onConfigure={onConfigure} />
    </I18nProvider>,
  )
  return { onChange, onConfigure }
}

describe('ModelPicker', () => {
  beforeEach(() => {
    mocks.listChatModels.mockReset()
    mocks.listChatModels.mockResolvedValue(catalog)
    window.localStorage.clear()
  })

  it('未选择时展示默认模型, 面板按官方/我的模型分组并按倍率标注免费与收费', async () => {
    renderPicker()

    const trigger = await screen.findByRole('button', { name: '选择模型' })
    expect(trigger).toHaveTextContent('官方 A')

    fireEvent.click(trigger)
    expect(screen.getByRole('listbox', { name: '选择模型' })).toBeInTheDocument()
    expect(screen.getByText('官方模型')).toBeInTheDocument()
    expect(screen.getByText('我的模型')).toBeInTheDocument()
    expect(screen.getAllByText('免费')).toHaveLength(2)
    expect(screen.getByText('倍率x1.5')).toBeInTheDocument()
    expect(screen.getByText('倍率x1')).toBeInTheDocument()
    expect(screen.getByText('默认')).toBeInTheDocument()
  })

  it('选择个人模型后回调对应ID并关闭面板', async () => {
    const { onChange } = renderPicker()

    fireEvent.click(await screen.findByRole('button', { name: '选择模型' }))
    fireEvent.click(screen.getByRole('option', { name: /个人模型/ }))

    expect(onChange).toHaveBeenCalledWith('p1')
    await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull())
  })

  it('异常与配额耗尽的模型置灰不可选', async () => {
    renderPicker()

    fireEvent.click(await screen.findByRole('button', { name: '选择模型' }))

    expect(screen.getByRole('option', { name: /官方 B/ })).toBeDisabled()
    expect(screen.getByRole('option', { name: /官方 C/ })).toBeDisabled()
    expect(screen.getByText('不可用')).toBeInTheDocument()
    expect(screen.getByText('配额已用尽')).toBeInTheDocument()
  })

  it('无可用模型时按钮变为未配置模型并跳转设置', async () => {
    mocks.listChatModels.mockResolvedValue({
      official: [],
      personal: [],
      default_model_id: null,
    })
    const { onConfigure } = renderPicker()

    const trigger = await screen.findByRole('button', { name: '选择模型' })
    expect(trigger).toHaveTextContent('未配置模型')
    fireEvent.click(trigger)

    expect(onConfigure).toHaveBeenCalledTimes(1)
  })

  it('加载失败可重试并恢复列表', async () => {
    mocks.listChatModels.mockRejectedValueOnce(new Error('boom'))
    renderPicker()

    const trigger = await screen.findByRole('button', { name: '选择模型' })
    expect(trigger).toHaveTextContent('模型不可用')

    fireEvent.click(trigger)
    expect(screen.getByText('模型列表加载失败')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '重试' }))

    expect(await screen.findByText('官方模型')).toBeInTheDocument()
    expect(mocks.listChatModels).toHaveBeenCalledTimes(2)
  })

  it('收藏的模型置顶展示在收藏分组且不重复', async () => {
    writeFavoriteModelIds(['p1'])
    renderPicker()

    fireEvent.click(await screen.findByRole('button', { name: '选择模型' }))

    expect(screen.getByText('收藏')).toBeInTheDocument()
    expect(screen.getAllByText('个人模型')).toHaveLength(1)
    expect(screen.queryByText('我的模型')).not.toBeInTheDocument()
  })

  it('模型目录变更事件触发静默刷新, 停用模型立即消失', async () => {
    renderPicker()
    await screen.findByRole('button', { name: '选择模型' })
    expect(mocks.listChatModels).toHaveBeenCalledTimes(1)

    mocks.listChatModels.mockResolvedValue({
      ...catalog,
      official: catalog.official.filter((model) => model.id !== 'o2'),
    })
    fireEvent(window, new Event(MODEL_CATALOG_CHANGED_EVENT))

    await waitFor(() => expect(mocks.listChatModels).toHaveBeenCalledTimes(2))
    fireEvent.click(screen.getByRole('button', { name: '选择模型' }))
    expect(await screen.findByRole('option', { name: /官方 A/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /官方 B/ })).not.toBeInTheDocument()
  })
})
