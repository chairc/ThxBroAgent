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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { ModelCatalogAdmin } from './model-catalog-admin'
import { ModelProvider } from './model-provider'
import { I18nProvider } from '@/i18n/provider'
import type { AdminLLMModel } from '@/lib/api/types'

const auth = vi.hoisted(() => ({ can: vi.fn(() => true) }))

const mocks = vi.hoisted(() => ({
  listAdminModels: vi.fn(),
  getClassificationModel: vi.fn(),
  saveClassificationModel: vi.fn(),
  deleteClassificationModel: vi.fn(),
  getAdminModelUsage: vi.fn(),
  createAdminModel: vi.fn(),
  updateAdminModel: vi.fn(),
  deleteAdminModel: vi.fn(),
  setAdminModelEnabled: vi.fn(),
  setAdminModelDefault: vi.fn(),
  testAdminModel: vi.fn(),
  probeAdminModel: vi.fn(),
}))

vi.mock('@/lib/api', () => ({ modelApi: mocks }))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: auth.can }),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 官方模型基线(逐字段覆盖处用展开) */
const baseModel: AdminLLMModel = {
  id: '',
  scope: 'official',
  owner_user_id: null,
  owner_username: null,
  owner_email: null,
  display_name: '',
  provider: 'openai',
  base_url: 'https://api.example.com/v1',
  model_name: 'base-model',
  api_key_hint: '****1234',
  context_window: 128000,
  max_output_tokens: 4096,
  supports_vision: 'auto',
  supports_tools: true,
  supports_thinking: false,
  is_default: false,
  enabled: true,
  daily_request_limit: 0,
  daily_token_limit: 0,
  health_status: 'healthy',
  health_checked_at: null,
  health_error: null,
  params: {},
  created_at: null,
  updated_at: null,
}

const officialA: AdminLLMModel = {
  ...baseModel,
  id: 'o1',
  display_name: '官方 A',
  model_name: 'a-model',
  is_default: true,
  daily_request_limit: 100,
  daily_token_limit: 10000,
}

const officialB: AdminLLMModel = {
  ...baseModel,
  id: 'o2',
  display_name: '官方 B',
  model_name: 'b-model',
  enabled: false,
  health_status: 'unhealthy',
  health_error: 'connect timeout',
}

const personalModel: AdminLLMModel = {
  ...baseModel,
  id: 'p1',
  scope: 'personal',
  owner_user_id: 'u1',
  owner_email: 'owner@example.com',
  display_name: '个人模型',
  model_name: 'personal-model',
}

/** 已配置的问题分类模型 */
const classificationModel: AdminLLMModel = {
  ...baseModel,
  id: 'f1',
  display_name: '分类模型',
  model_name: 'classifier-model',
  params: {
    derived_role: 'fast',
    thinking_mode: 'disabled',
    reasoning_effort: 'low',
  },
}

/** 今日用量基线(两项官方模型) */
const usageRows = [
  {
    key: 'o1',
    label: '官方 A',
    request_count: 5,
    prompt_tokens: 60,
    completion_tokens: 40,
    total_tokens: 100,
  },
  {
    key: 'o2',
    label: '官方 B',
    request_count: 3,
    prompt_tokens: 30,
    completion_tokens: 20,
    total_tokens: 50,
  },
]

/** 渲染管理端模型目录(中文译文, 便于按文案断言) */
function renderAdmin() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <ModelCatalogAdmin />
    </I18nProvider>,
  )
}

describe('ModelCatalogAdmin', () => {
  beforeEach(() => {
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.listAdminModels.mockResolvedValue({ models: [officialA, officialB, personalModel] })
    mocks.getClassificationModel.mockResolvedValue({ model: null })
    mocks.saveClassificationModel.mockResolvedValue(classificationModel)
    mocks.deleteClassificationModel.mockResolvedValue(undefined)
    mocks.getAdminModelUsage.mockResolvedValue({
      rows: usageRows,
      from_date: '2026-12-09',
      to_date: '2026-12-09',
      group_by: 'model',
    })
    mocks.createAdminModel.mockResolvedValue(officialA)
    mocks.deleteAdminModel.mockResolvedValue(undefined)
    mocks.setAdminModelEnabled.mockResolvedValue(undefined)
    mocks.setAdminModelDefault.mockResolvedValue(undefined)
    mocks.probeAdminModel.mockResolvedValue({ success: true, message: 'ok', latency_ms: 12 })
    mocks.testAdminModel.mockResolvedValue({ success: true, message: 'ok', latency_ms: 42 })
  })

  it('缺少 admin.model.read 时提示无权限且不请求模型目录', async () => {
    auth.can.mockImplementation(
      (code: string) => code === 'page.admin.model' || code === 'admin.settings.read',
    )
    renderAdmin()

    expect(await screen.findByText('您没有查看模型目录的权限。')).toBeInTheDocument()
    expect(mocks.listAdminModels).not.toHaveBeenCalled()
  })

  it('仅有 admin.model.read 时只读展示且隐藏写入口', async () => {
    auth.can.mockImplementation((code: string) => code === 'admin.model.read')
    renderAdmin()

    expect(await screen.findByText('只读模式：可查看模型配置，无编辑权限。')).toBeInTheDocument()
    expect(mocks.listAdminModels).toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: '新增官方模型' })).toBeNull()
  })

  it('展示统计条、配额与健康状态', async () => {
    renderAdmin()

    expect(await screen.findByText('官方 A')).toBeInTheDocument()

    const statCard = (label: string) => screen.getByText(label).parentElement as HTMLElement
    expect(within(statCard('官方模型数')).getByText('2')).toBeInTheDocument()
    expect(within(statCard('今日请求')).getByText('8')).toBeInTheDocument()
    expect(within(statCard('今日 Token')).getByText('150')).toBeInTheDocument()
    expect(within(statCard('异常模型数')).getByText('1')).toBeInTheDocument()

    expect(screen.getByText('配额 100 次 / 10,000 Token')).toBeInTheDocument()
    expect(screen.getByText('不限')).toBeInTheDocument()
    expect(screen.getByText('默认')).toBeInTheDocument()
    expect(screen.getByText('已停用')).toBeInTheDocument()
    expect(screen.getByText('异常')).toBeInTheDocument()
  })

  it('切换到个人模型视图展示只读表格', async () => {
    renderAdmin()
    fireEvent.click(await screen.findByRole('button', { name: '问答个人模型' }))

    expect(await screen.findByText('owner@example.com')).toBeInTheDocument()
    const table = screen.getByRole('table')
    expect(within(table).getByText('个人模型')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '强制停用' })).toBeInTheDocument()
  })

  it('新建官方模型时校验必填项', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '新增官方模型' }))
    expect(screen.getByText('接入')).toBeInTheDocument()
    expect(screen.getByText('能力')).toBeInTheDocument()
    expect(screen.getByText('参数')).toBeInTheDocument()
    expect(screen.getByText('配额')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect(screen.getByText('请填写显示名称')).toBeInTheDocument()
    expect(mocks.createAdminModel).not.toHaveBeenCalled()
  })

  it('新建官方模型时切换接入协议为 Gemini 并填充预设地址', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '新增官方模型' }))
    fireEvent.click(screen.getByLabelText('接入协议'))
    fireEvent.click(screen.getByText('gemini'))

    expect(screen.getByLabelText('接入协议')).toHaveTextContent('gemini')
    expect(screen.getByLabelText('Base URL')).toHaveValue(
      'https://generativelanguage.googleapis.com/v1beta',
    )
  })

  it('编辑抽屉回填已有配置', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))

    expect(screen.getByLabelText('模型名')).toHaveValue('a-model')
    expect(screen.getByLabelText('每日请求上限')).toHaveValue('100')
    expect(screen.getByLabelText('积分消耗倍率')).toHaveValue('1')
  })

  it('编辑模型可保存积分消耗倍率', async () => {
    mocks.updateAdminModel.mockResolvedValue(officialA)
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))
    fireEvent.change(screen.getByLabelText('积分消耗倍率'), { target: { value: '2.5' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateAdminModel).toHaveBeenCalled())
    const [modelId, payload] = mocks.updateAdminModel.mock.calls[0]
    expect(modelId).toBe('o1')
    expect(payload.params.credit_multiplier).toBe(2.5)
  })

  it('编辑模型可保存 0 倍率作为免费模型', async () => {
    mocks.updateAdminModel.mockResolvedValue(officialA)
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))
    fireEvent.change(screen.getByLabelText('积分消耗倍率'), { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateAdminModel).toHaveBeenCalled())
    expect(mocks.updateAdminModel.mock.calls[0][1].params.credit_multiplier).toBe(0)
  })

  it('编辑抽屉回填并保存模型级缓存 token 权重', async () => {
    mocks.listAdminModels.mockResolvedValue({
      models: [
        { ...officialA, params: { cached_token_weight: 0.25 } },
        officialB,
        personalModel,
      ],
    })
    mocks.updateAdminModel.mockResolvedValue(officialA)
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))
    const weightInput = screen.getByLabelText('缓存 token 权重')
    expect(weightInput).toHaveValue('0.25')

    fireEvent.change(weightInput, { target: { value: '0.3' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateAdminModel).toHaveBeenCalled())
    expect(mocks.updateAdminModel.mock.calls[0][1].params.cached_token_weight).toBe(0.3)
  })

  it('缓存 token 权重留空时不写入 params', async () => {
    mocks.updateAdminModel.mockResolvedValue(officialA)
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))
    expect(screen.getByLabelText('缓存 token 权重')).toHaveValue('')
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateAdminModel).toHaveBeenCalled())
    expect(mocks.updateAdminModel.mock.calls[0][1].params).not.toHaveProperty(
      'cached_token_weight',
    )
  })

  it('缓存 token 权重越界时阻止保存', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))
    fireEvent.change(screen.getByLabelText('缓存 token 权重'), { target: { value: '1.5' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    expect(screen.getByText('缓存 token 权重必须在 0 到 1 之间')).toBeInTheDocument()
    expect(mocks.updateAdminModel).not.toHaveBeenCalled()
  })

  it('编辑已有模型时密钥留空可复用已保存密钥测试连接', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '编辑「官方 A」' }))
    fireEvent.click(screen.getByRole('button', { name: '测试连接' }))

    expect((await screen.findAllByText('连接成功，耗时 42 毫秒')).length).toBeGreaterThan(0)
    expect(mocks.testAdminModel).toHaveBeenCalledWith(
      expect.objectContaining({ model_id: 'o1', base_url: 'https://api.example.com/v1' }),
    )
    expect(mocks.testAdminModel.mock.calls[0][0]).not.toHaveProperty('api_key')
  })

  it('用量视图按模型聚合并可导出 CSV', async () => {
    const createObjectURL = vi.fn(() => 'blob:mock')
    const revokeObjectURL = vi.fn()
    URL.createObjectURL = createObjectURL
    URL.revokeObjectURL = revokeObjectURL
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    renderAdmin()
    fireEvent.click(await screen.findByRole('button', { name: '用量统计' }))

    expect(await screen.findByText('分组')).toBeInTheDocument()
    expect(screen.getAllByText('官方 A').length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: '导出 CSV' }))
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1))
    expect(clickSpy).toHaveBeenCalled()

    clickSpy.mockRestore()
  })

  it('删除官方模型需二次确认', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '删除「官方 A」' }))
    expect(screen.getByText('确认删除「官方 A」？删除后无法恢复。')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '删除' }))
    await waitFor(() => expect(mocks.deleteAdminModel).toHaveBeenCalledWith('o1'))
  })

  it('分类模型未配置时提示回退主模型派生', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '问题分类模型' }))

    expect(await screen.findByText('还没有配置问题分类模型')).toBeInTheDocument()
    expect(screen.getByText(/关闭思考（disabled）/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '配置分类模型' })).toBeInTheDocument()
  })

  it('保存分类模型走专用接口并固定关闭思考', async () => {
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '问题分类模型' }))
    fireEvent.click(await screen.findByRole('button', { name: '配置分类模型' }))
    fireEvent.change(screen.getByLabelText('显示名称'), { target: { value: '分类模型' } })
    fireEvent.change(screen.getByLabelText('Base URL'), {
      target: { value: 'https://api.example.com/v1' },
    })
    fireEvent.change(screen.getByLabelText('模型名'), {
      target: { value: 'classifier-model' },
    })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.saveClassificationModel).toHaveBeenCalled())
    const payload = mocks.saveClassificationModel.mock.calls[0][0]
    expect(payload.params.thinking_mode).toBe('disabled')
    expect(payload.params.reasoning_effort).toBe('low')
    expect(mocks.createAdminModel).not.toHaveBeenCalled()
  })

  it('已配置分类模型时展示卡片并可重置', async () => {
    mocks.getClassificationModel.mockResolvedValue({ model: classificationModel })
    renderAdmin()

    fireEvent.click(await screen.findByRole('button', { name: '问题分类模型' }))
    expect(await screen.findByText('分类模型')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '重置分类模型' }))
    expect(screen.getByText(/删除后将回退为主模型派生/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '重置' }))

    await waitFor(() => expect(mocks.deleteClassificationModel).toHaveBeenCalled())
  })
})

describe('ModelProvider', () => {
  beforeEach(() => {
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.listAdminModels.mockResolvedValue({ models: [] })
    mocks.getClassificationModel.mockResolvedValue({ model: null })
    mocks.getAdminModelUsage.mockResolvedValue({
      rows: [],
      from_date: '2026-12-09',
      to_date: '2026-12-09',
      group_by: 'model',
    })
  })

  it('入口直接渲染模型目录列表视图', async () => {
    render(
      <I18nProvider initialLocale="zh-CN">
        <ModelProvider />
      </I18nProvider>,
    )

    expect(await screen.findByText('官方模型数')).toBeInTheDocument()
    expect(mocks.listAdminModels).toHaveBeenCalled()
  })
})
