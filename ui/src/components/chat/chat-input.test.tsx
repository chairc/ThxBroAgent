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
import { ChatInput } from './chat-input'
import type { SkillItem } from '@/lib/api/skill-center'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  listKnowledgeBases: vi.fn(),
  listSkills: vi.fn(),
  updateKnowledge: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({
    session_draft: false,
    queued_execution: false,
    quick_start: false,
    session_input_trigger: false,
    parallel_dispatch: false,
    model_chat_selector: false,
  }),
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

vi.mock('@/lib/api/knowledge', () => ({
  knowledgeApi: {
    listKnowledgeBases: mocks.listKnowledgeBases,
  },
}))

vi.mock('@/lib/api/skill-center', () => ({
  skillCenterApi: {
    listSkills: mocks.listSkills,
  },
}))

vi.mock('@/lib/api/session', () => ({
  sessionApi: {
    getLocalNode: vi.fn().mockResolvedValue({ online: false }),
    updateKnowledge: mocks.updateKnowledge,
    requestLocalNodeDir: vi.fn(),
  },
}))

vi.mock('@/lib/api/file', () => ({
  fileApi: { uploadFile: vi.fn() },
}))

// Radix 下拉在 jsdom 中依赖指针事件，这里用受控的最小实现替换，保留开关/禁用语义
vi.mock('@/components/ui/dropdown-menu', async () => {
  const React = await import('react')
  type MenuContextValue = { open: boolean; setOpen: (open: boolean) => void }
  const MenuContext = React.createContext<MenuContextValue>({
    open: false,
    setOpen: () => {},
  })
  type WithChildren = { children?: React.ReactNode }
  type TriggerProps = WithChildren & { asChild?: boolean }
  type ItemProps = WithChildren & {
    disabled?: boolean
    onClick?: () => void
    onCheckedChange?: (checked: boolean) => void
    checked?: boolean
    onSelect?: (event: { preventDefault: () => void }) => void
  }
  return {
    DropdownMenu: ({
      open,
      onOpenChange,
      children,
    }: WithChildren & { open?: boolean; onOpenChange?: (open: boolean) => void }) =>
      React.createElement(
        MenuContext.Provider,
        {
          value: {
            open: Boolean(open),
            setOpen: (next: boolean) => onOpenChange?.(next),
          },
        },
        children,
      ),
    DropdownMenuTrigger: ({ children }: TriggerProps) => {
      const { setOpen } = React.useContext(MenuContext)
      const child = React.Children.only(children) as React.ReactElement<{
        onClick?: (event: React.MouseEvent) => void
      }>
      return React.cloneElement(child, {
        onClick: (event: React.MouseEvent) => {
          child.props.onClick?.(event)
          setOpen(true)
        },
      })
    },
    DropdownMenuContent: ({ children }: WithChildren) => {
      const { open } = React.useContext(MenuContext)
      return open ? React.createElement('div', { role: 'menu' }, children) : null
    },
    DropdownMenuLabel: ({ children }: WithChildren) =>
      React.createElement('div', null, children),
    DropdownMenuSeparator: () => React.createElement('hr'),
    DropdownMenuItem: ({ children, onClick, disabled }: ItemProps) =>
      React.createElement(
        'button',
        { type: 'button', role: 'menuitem', onClick, disabled },
        children,
      ),
    DropdownMenuCheckboxItem: ({ children, onCheckedChange, checked, disabled }: ItemProps) =>
      React.createElement(
        'button',
        {
          type: 'button',
          role: 'menuitemcheckbox',
          'aria-checked': Boolean(checked),
          onClick: () => onCheckedChange?.(!checked),
          disabled,
        },
        children,
      ),
  }
})

const KNOWLEDGE_BASE = { kb_id: 'kb1', name: '知识库A', icon: '📘', enabled: true }

const SKILL: SkillItem = {
  skill_id: 'sk1',
  name: 'demo-skill',
  description: '演示技能',
  category: 'general',
  tags: [],
  keywords: [],
  file_extensions: [],
  scope: 'personal',
  owner_user_id: 'u1',
  source_type: 'user_created',
  status: 'published',
  visibility: 'private',
  review_status: 'approved',
  enabled: true,
  current_version_no: 1,
  current_version_id: 'v1',
  source_session_id: '',
  source_message_id: '',
  stats: { uses: 0, tool_success_rate: 0, session_done_rate: 0, installs: 0, favorites: 0 },
  state: { installed: true, enabled: true, favorite: false },
  created_at: null,
  updated_at: null,
}

/** 渲染输入区（带会话上下文，便于验证知识库挂载） */
function renderInput() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <ChatInput sessionId="s1" kbIds={[]} />
    </I18nProvider>,
  )
}

describe('ChatInput 知识库与技能权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
    mocks.listKnowledgeBases.mockReset()
    mocks.listSkills.mockReset()
    mocks.updateKnowledge.mockReset()
    mocks.listKnowledgeBases.mockResolvedValue({ knowledge_bases: [KNOWLEDGE_BASE] })
    mocks.listSkills.mockResolvedValue({ skills: [SKILL], total: 1, page: 1, page_size: 10 })
    mocks.updateKnowledge.mockResolvedValue({})
  })

  it('无读码时不展示入口且不请求知识库与技能列表', () => {
    mocks.can.mockReturnValue(false)
    renderInput()

    expect(screen.queryByTitle('选择本会话可检索的知识库')).toBeNull()
    fireEvent.click(screen.getByTitle('更多操作'))
    expect(screen.queryByRole('menuitem', { name: /技能/ })).toBeNull()
    const textarea = screen.getByPlaceholderText('分配一个任务或提问任何问题...')
    expect(textarea.getAttribute('placeholder')).not.toContain('选择技能')
    fireEvent.change(textarea, { target: { value: '/' } })

    expect(mocks.listSkills).not.toHaveBeenCalled()
    expect(mocks.listKnowledgeBases).not.toHaveBeenCalled()
  })

  it('仅有知识库读码时只读展示且隐藏恢复入口', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.library.knowledge.read')
    renderInput()

    fireEvent.click(screen.getByTitle('选择本会话可检索的知识库'))

    await waitFor(() => expect(mocks.listKnowledgeBases).toHaveBeenCalledTimes(1))
    const checkbox = await screen.findByRole('menuitemcheckbox', { name: /知识库A/ })
    expect(checkbox).toBeDisabled()
    expect(screen.queryByRole('menuitem', { name: '恢复全部启用知识库' })).toBeNull()
  })

  it('仅有技能读码时技能列表只读且不可选择', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.skill.read')
    renderInput()

    expect(
      screen.getByPlaceholderText('分配一个任务或提问任何问题...'),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByTitle('更多操作'))
    fireEvent.click(await screen.findByRole('menuitem', { name: /技能/ }))

    await waitFor(() => expect(mocks.listSkills).toHaveBeenCalledTimes(1))
    const option = await screen.findByRole('button', { name: /demo-skill/ })
    expect(option).toBeDisabled()
    fireEvent.click(option)
    expect(screen.queryByTitle('移除本轮技能')).toBeNull()
  })

  it('知识库读写码齐备时可切换挂载并展示恢复入口', async () => {
    mocks.can.mockReturnValue(true)
    renderInput()

    fireEvent.click(screen.getByTitle('选择本会话可检索的知识库'))

    await waitFor(() => expect(mocks.listKnowledgeBases).toHaveBeenCalledTimes(1))
    expect(screen.getByRole('menuitem', { name: '恢复全部启用知识库' })).toBeInTheDocument()
    const checkbox = await screen.findByRole('menuitemcheckbox', { name: /知识库A/ })
    expect(checkbox).not.toBeDisabled()
    fireEvent.click(checkbox)

    await waitFor(() => expect(mocks.updateKnowledge).toHaveBeenCalledWith('s1', ['kb1']))
  })

  it('技能读写码齐备时可通过加号菜单选择技能并在发送时携带', async () => {
    mocks.can.mockReturnValue(true)
    const onSend = vi.fn().mockResolvedValue(undefined)
    render(
      <I18nProvider initialLocale="zh-CN">
        <ChatInput sessionId="s1" onSend={onSend} />
      </I18nProvider>,
    )

    fireEvent.click(screen.getByTitle('更多操作'))
    fireEvent.click(await screen.findByRole('menuitem', { name: /技能/ }))
    const option = await screen.findByRole('button', { name: /demo-skill/ })
    expect(option).not.toBeDisabled()
    fireEvent.click(option)

    expect(screen.getByTitle('移除本轮技能')).not.toBeDisabled()
    expect(
      screen.getByPlaceholderText('分配一个任务或提问任何问题...（输入 / 选择技能）'),
    ).toBeInTheDocument()
    const textarea = screen.getByPlaceholderText('分配一个任务或提问任何问题...（输入 / 选择技能）')
    fireEvent.change(textarea, { target: { value: '帮我处理一下' } })
    const sendButton = screen.getAllByRole('button').find(
      (button) => button.querySelector('svg.lucide-arrow-up') !== null,
    )
    expect(sendButton).toBeDefined()
    fireEvent.click(sendButton as HTMLElement)

    await waitFor(() =>
      expect(onSend).toHaveBeenCalledWith('帮我处理一下', [], undefined, ['sk1']),
    )
  })
})
