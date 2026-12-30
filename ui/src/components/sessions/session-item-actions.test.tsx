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

import type { MouseEvent as ReactMouseEvent, ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import type { Project, Session } from '@/lib/api'
import { SessionItemActions } from './session-item-actions'

const mocks = vi.hoisted(() => ({
  /** 省略号菜单展开态(由 usePanelMenu 托管, 测试直接控制) */
  menuOpen: false,
  setMenuOpen: vi.fn(),
}))

vi.mock('@/hooks/use-panel-menu', () => ({
  usePanelMenu: () => ({ open: mocks.menuOpen, setMenuOpen: mocks.setMenuOpen }),
}))

// Radix 下拉在 jsdom 中依赖指针事件，这里用最小受控实现替换，保留禁用与点击语义
vi.mock('@/components/ui/dropdown-menu', () => {
  type WithChildren = { children?: ReactNode }
  type ItemProps = WithChildren & {
    disabled?: boolean
    onClick?: (event: ReactMouseEvent) => void
  }
  return {
    DropdownMenu: ({ children }: WithChildren) => <>{children}</>,
    DropdownMenuTrigger: ({ children }: WithChildren) => <>{children}</>,
    DropdownMenuContent: ({ children }: WithChildren) => <div role="menu">{children}</div>,
    DropdownMenuSeparator: () => <hr />,
    DropdownMenuSub: ({ children }: WithChildren) => <div>{children}</div>,
    DropdownMenuSubTrigger: ({ children }: WithChildren) => <div>{children}</div>,
    DropdownMenuSubContent: ({ children }: WithChildren) => <div>{children}</div>,
    DropdownMenuItem: ({ children, onClick, disabled }: ItemProps) => (
      <button type="button" role="menuitem" onClick={onClick} disabled={disabled}>
        {children}
      </button>
    ),
  }
})

const session: Session = {
  session_id: 's1',
  title: '任务A',
  latest_message: '',
  latest_message_at: '2026-12-29T00:00:00Z',
  status: 'running',
  unread_message_count: 0,
  project_id: null,
}

const projectA: Project = {
  project_id: 'p1',
  name: '项目A',
  description: '',
}

const projectB: Project = {
  project_id: 'p2',
  name: '项目B',
  description: '',
}

/** 渲染在带点击监听的条目容器中，验证菜单项阻止冒泡不触发条目跳转 */
function renderActions(
  overrides: Partial<React.ComponentProps<typeof SessionItemActions>> = {}
) {
  const onItemClick = vi.fn()
  const props: React.ComponentProps<typeof SessionItemActions> = {
    session,
    onDelete: vi.fn(),
    ...overrides,
  }
  const utils = render(
    <div onClick={onItemClick}>
      <SessionItemActions {...props} />
    </div>
  )
  return {...utils, props, onItemClick}
}

describe('SessionItemActions 会话条目操作区', () => {
  beforeEach(() => {
    mocks.menuOpen = false
    mocks.setMenuOpen.mockReset()
  })

  it('未提供移入项目与重命名回调时只展示删除项', () => {
    renderActions()

    expect(screen.getAllByRole('menuitem').map((el) => el.textContent)).toEqual(['删除'])
    expect(screen.queryByText('移入项目')).not.toBeInTheDocument()
    expect(screen.queryByText('重命名')).not.toBeInTheDocument()
    expect(document.querySelectorAll('hr')).toHaveLength(0)
  })

  it('提供移入项目回调但项目列表为空时展示不可用的空态项', () => {
    renderActions({ onMoveToProject: vi.fn() })

    const emptyItem = screen.getByRole('menuitem', { name: '暂无项目' })
    expect(emptyItem).toBeDisabled()
    expect(screen.getByText('移入项目')).toBeInTheDocument()
  })

  it('项目列表按当前归属标记禁用项，点击其他项目移入并阻止冒泡', () => {
    const onMoveToProject = vi.fn()
    const { onItemClick } = renderActions({
      session: {...session, project_id: 'p1'},
      projects: [projectA, projectB],
      onMoveToProject,
    })

    expect(screen.getByRole('menuitem', { name: '项目A' })).toBeDisabled()
    const target = screen.getByRole('menuitem', { name: '项目B' })
    fireEvent.click(target)

    expect(onMoveToProject).toHaveBeenCalledWith('s1', 'p2')
    expect(onItemClick).not.toHaveBeenCalled()
  })

  it('会话已归属项目时展示移出项目项并传入 null', () => {
    const onMoveToProject = vi.fn()
    const { onItemClick } = renderActions({
      session: {...session, project_id: 'p1'},
      projects: [projectA],
      onMoveToProject,
    })

    const moveOut = screen.getByRole('menuitem', { name: '移出项目' })
    fireEvent.click(moveOut)

    expect(onMoveToProject).toHaveBeenCalledWith('s1', null)
    expect(onItemClick).not.toHaveBeenCalled()
    // 移入子菜单与移出项之间、子菜单之后各有一条分隔线
    expect(document.querySelectorAll('hr')).toHaveLength(2)
  })

  it('重命名项仅在提供回调时展示，点击后阻止冒泡并回传会话', () => {
    const onRename = vi.fn()
    const { onItemClick } = renderActions({ onRename })

    fireEvent.click(screen.getByRole('menuitem', { name: '重命名' }))

    expect(onRename).toHaveBeenCalledWith(session)
    expect(onItemClick).not.toHaveBeenCalled()
  })

  it('删除项点击后阻止冒泡并回传会话', () => {
    const onDelete = vi.fn()
    const { onItemClick } = renderActions({ onDelete })

    fireEvent.click(screen.getByRole('menuitem', { name: '删除' }))

    expect(onDelete).toHaveBeenCalledWith(session)
    expect(onItemClick).not.toHaveBeenCalled()
  })

  it('菜单展开时淡出时间文本，未展开时保持悬停淡出样式', () => {
    const { container, rerender } = renderActions()
    const dateSpan = container.querySelector('[data-slot="item-actions"] > span')
    expect(dateSpan?.className).toContain('group-hover/item:opacity-0')
    expect(dateSpan?.className).not.toContain('opacity-0 ')

    mocks.menuOpen = true
    rerender(
      <SessionItemActions session={session} onDelete={vi.fn()} />
    )
    const openedSpan = container.querySelector('[data-slot="item-actions"] > span')
    expect(openedSpan?.className).toMatch(/(^|\s)opacity-0(\s|$)/)
  })

  it('省略号触发按钮阻止冒泡', () => {
    const { container, onItemClick } = renderActions()
    const trigger = container.querySelector('[data-slot="item-actions"] button')

    expect(trigger).not.toBeNull()
    fireEvent.click(trigger as HTMLButtonElement)

    expect(onItemClick).not.toHaveBeenCalled()
  })
})
