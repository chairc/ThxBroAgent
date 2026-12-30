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
import type { AdminBot, AdminBotAclGrant, AdminBotVersion } from '@/lib/api'
import { EMPTY_RUNTIME_DEFAULTS } from '@/lib/bots/bot-config-form'
import { BotManagement } from './bot-management'

const mocks = vi.hoisted(() => ({
  canRead: true,
  canWrite: true,
  motionEnabled: false,
  listBots: vi.fn(),
  getBot: vi.fn(),
  listVersions: vi.fn(),
  listAcl: vi.fn(),
  getRuntimeDefaults: vi.fn(),
  createVersion: vi.fn(),
  updateVersion: vi.fn(),
  grantAcl: vi.fn(),
  revokeAcl: vi.fn(),
  transferBot: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    can: (code: string) => {
      if (code === 'admin.bot.read') return mocks.canRead
      if (code === 'admin.bot.write') return mocks.canWrite
      return true
    },
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

vi.mock('@/lib/api', () => ({
  botApi: {
    listBots: mocks.listBots,
    getBot: mocks.getBot,
    listVersions: mocks.listVersions,
    listAcl: mocks.listAcl,
    getRuntimeDefaults: mocks.getRuntimeDefaults,
    createVersion: mocks.createVersion,
    updateVersion: mocks.updateVersion,
    grantAcl: mocks.grantAcl,
    revokeAcl: mocks.revokeAcl,
  },
  adminApi: {
    transferBot: mocks.transferBot,
  },
}))

vi.mock('@/hooks/use-refresh', () => ({
  useRefresh: () => ({ refreshing: false, refresh: vi.fn() }),
}))

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))
vi.mock('./transfer-ownership-dialog', () => ({ TransferOwnershipDialog: () => null }))

const BOT: AdminBot = {
  id: 'bot-1',
  slug: 'alpha',
  name: 'Alpha Bot',
  description: 'demo bot',
  avatar_url: null,
  owner_user_id: 'user-1',
  owner_username: 'owner',
  owner_display_name: 'Owner',
  transport: 'a2a',
  a2a_server_id: null,
  visibility: 'private',
  status: 'active',
  active_version_id: 'v-pub',
  capabilities: {},
  metadata: {},
  version_no: 2,
  version_status: 'published',
  created_at: null,
  updated_at: null,
  can_manage: true,
  can_admin_operate: true,
}

const PUBLISHED_VERSION: AdminBotVersion = {
  id: 'v-pub',
  bot_id: 'bot-1',
  version_no: 1,
  status: 'published',
  config: { model: { name: 'gpt-x' }, system_prompt: 'published prompt' },
  card_json: {},
  rollout_percent: 0,
  created_by: 'user-1',
  published_by: null,
  published_at: null,
  created_at: null,
}

const DRAFT_VERSION: AdminBotVersion = {
  ...PUBLISHED_VERSION,
  id: 'v-draft',
  version_no: 2,
  status: 'draft',
  config: { model: { name: 'gpt-x' }, system_prompt: 'draft prompt' },
}

const GRANT: AdminBotAclGrant = {
  subject_type: 'user',
  subject_id: 'u-2',
  permission: 'use',
}

function renderManagement() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <BotManagement />
    </I18nProvider>,
  )
}

beforeEach(() => {
  mocks.canRead = true
  mocks.canWrite = true
  mocks.motionEnabled = false
  mocks.listBots.mockReset().mockResolvedValue({ bots: [BOT], total: 1 })
  mocks.getBot.mockReset().mockResolvedValue(BOT)
  mocks.listVersions.mockReset().mockResolvedValue({
    versions: [PUBLISHED_VERSION, DRAFT_VERSION],
    total: 2,
  })
  mocks.listAcl.mockReset().mockResolvedValue({ grants: [GRANT], total: 1 })
  mocks.getRuntimeDefaults.mockReset().mockResolvedValue(EMPTY_RUNTIME_DEFAULTS)
  mocks.createVersion.mockReset().mockResolvedValue(DRAFT_VERSION)
  mocks.updateVersion.mockReset().mockResolvedValue(DRAFT_VERSION)
  mocks.grantAcl.mockReset().mockResolvedValue({ grants: [GRANT], total: 1 })
  mocks.revokeAcl.mockReset().mockResolvedValue({ grants: [], total: 0 })
  mocks.transferBot.mockReset().mockResolvedValue(BOT)
})

describe('BotManagement', () => {
  it('无读取权限时提示无权限且不请求数据', async () => {
    mocks.canRead = false
    mocks.canWrite = false
    renderManagement()

    expect(await screen.findByText('您没有查看 Bot 管理的权限。')).toBeInTheDocument()
    expect(mocks.listBots).not.toHaveBeenCalled()
    expect(mocks.getRuntimeDefaults).not.toHaveBeenCalled()
  })

  it('只读模式选中 Bot 仅加载版本与详情，不请求 ACL 并隐藏写入口', async () => {
    mocks.canWrite = false
    renderManagement()

    expect(await screen.findByText('只读模式：可查看 Bot，无编辑权限。')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Alpha Bot/ }))

    expect(await screen.findByText('demo bot')).toBeInTheDocument()
    expect(mocks.listVersions).toHaveBeenCalledWith('bot-1')
    expect(mocks.getBot).toHaveBeenCalledWith('bot-1')
    expect(mocks.listAcl).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: '新建草稿版本' })).not.toBeInTheDocument()
    expect(screen.queryByText('ACL 授权')).not.toBeInTheDocument()
  })

  it('配置管理者选中 Bot 按版本、详情、ACL 顺序加载并支持授权与撤销', async () => {
    renderManagement()

    fireEvent.click(await screen.findByRole('button', { name: /Alpha Bot/ }))
    expect(await screen.findByText('版本管理')).toBeInTheDocument()
    expect(await screen.findByText('ACL 授权')).toBeInTheDocument()

    const order = [
      mocks.listVersions.mock.invocationCallOrder[0],
      mocks.getBot.mock.invocationCallOrder[0],
      mocks.listAcl.mock.invocationCallOrder[0],
    ]
    expect(order).toEqual([...order].sort((a, b) => a - b))

    fireEvent.change(screen.getByPlaceholderText('用户 ID'), { target: { value: ' u-9 ' } })
    fireEvent.click(screen.getByRole('button', { name: '新增授权' }))
    await waitFor(() => {
      expect(mocks.grantAcl).toHaveBeenCalledWith('bot-1', {
        subject_type: 'user',
        subject_id: 'u-9',
        permission: 'use',
      })
    })
    await waitFor(() => expect(mocks.listAcl).toHaveBeenCalledTimes(2))

    fireEvent.click(screen.getByRole('button', { name: '撤销' }))
    await waitFor(() => {
      expect(mocks.revokeAcl).toHaveBeenCalledWith('bot-1', GRANT)
    })
    await waitFor(() => expect(mocks.listAcl).toHaveBeenCalledTimes(3))
  })

  it('非配置管理者可停用归档但隐藏版本与 ACL 写入口', async () => {
    mocks.getBot.mockResolvedValue({ ...BOT, can_manage: false, can_admin_operate: true })
    renderManagement()

    fireEvent.click(await screen.findByRole('button', { name: /Alpha Bot/ }))
    expect(await screen.findByText('demo bot')).toBeInTheDocument()
    expect(mocks.listAcl).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: '启用' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '停用' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '归档' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '新建草稿版本' })).not.toBeInTheDocument()
    expect(screen.queryByText('ACL 授权')).not.toBeInTheDocument()
  })

  it('新建草稿版本与保存草稿均转发到接口并刷新版本列表', async () => {
    renderManagement()

    fireEvent.click(await screen.findByRole('button', { name: /Alpha Bot/ }))
    expect(await screen.findByText('版本管理')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '新建草稿版本' }))
    await waitFor(() => expect(mocks.createVersion).toHaveBeenCalledWith('bot-1', {}))
    await waitFor(() => expect(mocks.listVersions).toHaveBeenCalledTimes(2))

    fireEvent.click(screen.getByRole('button', { name: '编辑草稿' }))
    expect(await screen.findByText('预算与审批策略')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '保存草稿' }))
    await waitFor(() => {
      expect(mocks.updateVersion).toHaveBeenCalledWith('bot-1', 'v-draft', {
        model: { name: 'gpt-x' },
        system_prompt: 'draft prompt',
      })
    })
    await waitFor(() => expect(mocks.listVersions).toHaveBeenCalledTimes(3))
  })
})
